#!/usr/bin/env python3
"""SessionEnd hook: removes the scratchpads of Claude Code sessions that ended at least 24 hours ago.

Owner order of 2026-11-25 ("zrób hook tmp-cleanup"), after /tmp (tmpfs, 8 GB) filled up twice: Claude Code
leaves /tmp/claude-<uid>/<project>/<session>/scratchpad in place when a session ends, and only a reboot clears it.

A scratchpad is removed when all of these hold:
  - no live process is registered for its session in ~/.claude/sessions/<pid>.json (*.key files are never read);
  - neither the session transcript nor any entry of the scratchpad changed in the last TTL_HOURS hours;
  - no running process uses the scratchpad (working directory, executable, open or mapped file, command-line
    argument or environment value, such as a browser's --user-data-dir).
Kept inside a removed scratchpad, and named in the log:
  - a git worktree of a repository that lives outside the scratchpad;
  - a repository (clone, bare repository, submodule) that holds commits which no remote-tracking ref contains;
    a stash counts, and so does every commit of a bare repository.
Not kept: uncommitted changes in a clone. A scratchpad is temporary by contract; commit what must survive.
If the session registry cannot be read, nothing is removed. The hook returns at once: the cleanup runs in a
detached process. It never blocks a session.
Log: ~/.local/state/tmp-cleanup/cleanup.log, one JSON line per scratchpad that was removed or had an error.

Usage: tmp-cleanup.py < event.json      hook mode: start the cleanup in the background
       tmp-cleanup.py --dry-run         print the decision for every scratchpad, remove nothing
       tmp-cleanup.py --run             clean up now, in the foreground
       tmp-cleanup.py --selftest
"""
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

TTL_HOURS = 24
# ponytail: only the default temp root. With CLAUDE_CODE_TMPDIR set, point BASE at the new root after checking its layout.
BASE = f'/tmp/claude-{os.getuid()}'
REGISTRY = os.path.expanduser('~/.claude/sessions')
PROJECTS = os.path.expanduser('~/.claude/projects')
STATE = os.path.expanduser('~/.local/state/tmp-cleanup')
UUID = re.compile(r'^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$')


def alive(pid):
    return os.path.exists(f'/proc/{pid}')


def live_sessions(registry, is_alive=alive):
    """Ids of the sessions with a live process, or None when the registry cannot be trusted."""
    if not os.path.isdir(registry):
        return None
    live = set()
    for path in glob.glob(os.path.join(glob.escape(registry), '*.json')):
        try:
            with open(path, encoding='utf-8') as fh:
                entry = json.load(fh)
            pid, sid = entry.get('pid'), entry.get('sessionId')
        except (OSError, ValueError, AttributeError):
            return None
        if pid and is_alive(pid):
            if not sid:
                return None
            live.add(sid)
    return live


def busy_paths(base):
    """Paths below base that a running process uses: working directory, executable, open and mapped files,
    command-line arguments and environment values."""
    marker, found = base + os.sep, set()

    def links(pattern):
        for link in glob.glob(pattern):
            try:
                found.add(os.readlink(link))
            except OSError:
                pass

    def mentions(path, separator):
        try:
            with open(path, 'rb') as fh:
                records = fh.read().decode('utf-8', 'replace').split(separator)
        except OSError:
            return
        for record in records:
            at = record.find(marker)
            while at >= 0:
                found.add(record[at:])
                at = record.find(marker, at + 1)

    for pid in filter(str.isdigit, os.listdir('/proc')):
        links(f'/proc/{pid}/cwd')
        links(f'/proc/{pid}/exe')
        links(f'/proc/{pid}/fd/*')
        mentions(f'/proc/{pid}/cmdline', '\0')              # e.g. a browser started with --user-data-dir=<scratchpad>/profile
        mentions(f'/proc/{pid}/environ', '\0')              # e.g. TMPDIR=<scratchpad>/tmp
        mentions(f'/proc/{pid}/maps', '\n')                 # e.g. a library loaded from a build in the scratchpad
    return {path for path in found if path.startswith(marker)}


def scan(pad, cutoff):
    """One walk without following symlinks: (fresh, bytes, .git files, repositories as (root, git directory)).
    Stops at the first entry that is newer than cutoff."""
    size, gitfiles, repos, stack = 0, [], [], [pad]
    top = os.lstat(pad)
    device = top.st_dev
    if max(top.st_mtime, top.st_ctime) > cutoff:
        return True, 0, [], []
    while stack:
        current, names = stack.pop(), set()
        with os.scandir(current) as entries:
            for entry in entries:
                st = entry.stat(follow_symlinks=False)
                if max(st.st_mtime, st.st_ctime) > cutoff:
                    return True, size, gitfiles, repos
                size += st.st_blocks * 512
                names.add(entry.name)
                is_dir = entry.is_dir(follow_symlinks=False)
                if entry.name == '.git' and not is_dir:
                    gitfiles.append(entry.path)
                if is_dir and st.st_dev == device:
                    stack.append(entry.path)
        if {'HEAD', 'objects', 'refs'} <= names:           # a git directory: of a clone, of a submodule, or bare
            repos.append((os.path.dirname(current) if os.path.basename(current) == '.git' else current, current))
    return False, size, gitfiles, repos


def unpushed(gitdir):
    """True when the repository holds commits that no remote-tracking ref contains; True on any git error (keep it)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}    # an inherited GIT_DIR would redirect git
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1')
    try:
        # rev-list reads refs and objects only: no hooks, no filters, no fsmonitor, so it is safe in a foreign clone
        out = subprocess.run(['git', f'--git-dir={gitdir}', 'rev-list', '--count', '--all', '--not', '--remotes'],
                             capture_output=True, text=True, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return out.returncode != 0 or out.stdout.strip() != '0'


def protected(pad, gitfiles, repos):
    """Directories to keep: worktrees of repositories outside the scratchpad, and repositories with unpushed commits."""
    keep = set()
    for path in gitfiles:                                   # a ".git" file marks a linked worktree or a submodule
        home = os.path.dirname(path)
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                line = fh.readline().strip()
        except OSError:
            keep.add(home)
            continue
        if not line.startswith('gitdir:'):
            continue
        target = os.path.realpath(os.path.join(home, line[len('gitdir:'):].strip()))
        if not (target + os.sep).startswith(pad + os.sep):
            keep.add(home)                                  # its repository lives outside the scratchpad
        elif unpushed(target):                              # a submodule or a worktree of a clone in the scratchpad
            keep.add(home)
            owner, found, _ = (target + os.sep).partition(os.sep + '.git' + os.sep)
            if found:
                keep.add(owner)                             # the objects live in the owner's .git directory
    for root, gitdir in repos:
        if unpushed(gitdir):
            keep.add(root)
    return keep


def remove(path, base):
    """rm -rf of one path below <base>/<project>/<session>/scratchpad; returns an error text or ''."""
    parts = os.path.relpath(path, base).split(os.sep)
    if len(parts) < 3 or '..' in parts or not UUID.match(parts[1]) or parts[2] != 'scratchpad':
        return f'refused: {path} is not inside a session scratchpad'
    if os.path.islink(path):
        os.unlink(path)
        return ''
    for attempt in (1, 2):
        done = subprocess.run(['rm', '-rf', '--one-file-system', '--', path], capture_output=True, text=True)
        if done.returncode == 0:
            return ''
        if attempt == 1:                                    # read-only directories such as a Go module cache
            subprocess.run(['find', path, '-xdev', '-type', 'd', '-exec', 'chmod', 'u+rwx', '{}', '+'],
                           capture_output=True)
    return done.stderr.strip()[:300] or f'rm exit {done.returncode}'


def prune(path, keep, base, errors):
    """Removes path, except the kept directories and the directories that lead to them."""
    if path in keep:
        return
    if not any(k.startswith(path + os.sep) for k in keep):
        error = remove(path, base)
        if error:
            errors.append(error)
        return
    with os.scandir(path) as entries:
        children = [(e.path, e.is_dir(follow_symlinks=False)) for e in entries]
    for child, is_dir in children:
        if is_dir:
            prune(child, keep, base, errors)
        else:
            error = remove(child, base)
            if error:
                errors.append(error)


def cleanup(base=BASE, registry=REGISTRY, projects=PROJECTS, now=None, ttl=TTL_HOURS * 3600, dry=False,
            is_alive=alive, busy=None):
    """Decides and acts for every scratchpad below base; returns one row per scratchpad."""
    now = time.time() if now is None else now
    live = live_sessions(registry, is_alive)
    if live is None:
        return [{'action': 'abort', 'why': 'the session registry cannot be read; nothing was removed'}]
    base = os.path.realpath(base)
    busy = busy_paths(base) if busy is None else busy
    rows = []
    for pad in sorted(glob.glob(os.path.join(glob.escape(base), '*', '*', 'scratchpad'))):
        sid = os.path.basename(os.path.dirname(pad))
        if not UUID.match(sid) or os.path.realpath(pad) != pad or not os.path.isdir(pad):
            continue                                        # not a session, or a symlink somewhere on the way
        row = {'session': sid, 'path': pad, 'bytes': 0, 'kept': [], 'errors': []}
        rows.append(row)
        transcripts = glob.glob(os.path.join(glob.escape(projects), '*', f'{sid}.jsonl'))
        try:
            if sid in live:
                row['action'] = 'live'
            elif any(used.startswith(pad) for used in busy):
                row['action'] = 'busy'
            elif any(max(os.path.getmtime(t), os.path.getctime(t)) > now - ttl for t in transcripts):
                row['action'] = 'fresh'
            else:
                fresh, row['bytes'], gitfiles, repos = scan(pad, now - ttl)
                if fresh:
                    row['action'] = 'fresh'
                elif not os.listdir(pad):
                    row['action'] = 'empty'
                else:
                    keep = protected(pad, gitfiles, repos)
                    row['kept'] = sorted(keep)
                    row['action'] = 'remove' if dry else 'removed'
                    if not dry:
                        prune(pad, keep, base, row['errors'])
        except OSError as exc:                              # the tree changed under the walk: leave it for the next run
            row['action'] = 'error'
            row['errors'].append(str(exc)[:300])
    return rows


def run():
    """Foreground cleanup under a lock; appends the log."""
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, 'lock'), 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return                                          # another cleanup is running
        os.nice(10)
        rows = cleanup()
        with open(os.path.join(STATE, 'cleanup.log'), 'a', encoding='utf-8') as log:
            for row in rows:
                if row['action'] in ('removed', 'error', 'abort'):
                    log.write(json.dumps(dict(row, ts=time.strftime('%Y-%m-%dT%H:%M:%S%z')), ensure_ascii=False) + '\n')


def dry_run():
    total = 0
    for row in cleanup(dry=True):
        if row['action'] == 'abort':
            print(row['why'])
            return
        if row['action'] == 'remove':
            total += row['bytes']
        print(f"{row['action']:7} {row['bytes'] / 1e6:9.1f} MB  {row['path']}")
        for kept in row['kept']:
            print(f"        keeps {kept}")
        for error in row['errors']:
            print(f"        error {error}")
    print(f'would remove at most {total / 1e6:.1f} MB (kept directories are counted in)')


def selftest():
    env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@example.invalid', GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')

    def git(cwd, *args):
        subprocess.run(['git', '-C', cwd, '-c', 'protocol.file.allow=always', *args], check=True,
                       capture_output=True, env=env)

    def commit(path, name):
        open(os.path.join(path, name), 'w').close()
        git(path, 'add', name)
        git(path, 'commit', '-q', '-m', name)

    def repo(path):
        os.makedirs(path)
        git(path, 'init', '-q', '-b', 'main')
        commit(path, 'f')

    def sid(n):
        return f'00000000-0000-4000-8000-{n:012d}'

    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        base, reg, proj = (os.path.join(tmp, n) for n in ('claude-0', 'sessions', 'projects'))
        now = time.time() + 3 * 86400                       # every file made below is 3 days old on this clock
        pads = {}
        for n in range(1, 7):
            pads[n] = os.path.join(base, '-home-x', sid(n), 'scratchpad')
            os.makedirs(os.path.join(pads[n], 'junk'))
            open(os.path.join(pads[n], 'junk', 'a.txt'), 'w').close()
        os.makedirs(reg)
        os.makedirs(os.path.join(proj, '-home-x'))
        with open(os.path.join(reg, '11.json'), 'w') as fh:              # session 2 is live
            json.dump({'pid': 11, 'sessionId': sid(2)}, fh)
        with open(os.path.join(reg, '12.json'), 'w') as fh:              # session 1 is registered but dead
            json.dump({'pid': 12, 'sessionId': sid(1)}, fh)
        with open(os.path.join(reg, '11.abc.key'), 'w') as fh:           # a key file is never parsed
            fh.write('not-json')
        os.utime(os.path.join(pads[3], 'junk', 'a.txt'), (now - 3600, now - 3600))    # session 3: a fresh file
        transcript = os.path.join(proj, '-home-x', f'{sid(5)}.jsonl')    # session 5: a fresh transcript
        open(transcript, 'w').close()
        os.utime(transcript, (now - 3600, now - 3600))
        # session 1 also holds a read-only directory and a symlink to a directory outside the scratchpad
        victim = os.path.join(tmp, 'victim')
        os.makedirs(victim)
        open(os.path.join(victim, 'keep.txt'), 'w').close()
        os.makedirs(os.path.join(pads[1], 'ro'))
        open(os.path.join(pads[1], 'ro', 'x'), 'w').close()
        os.chmod(os.path.join(pads[1], 'ro'), 0o555)
        os.symlink(victim, os.path.join(pads[1], 'link-out'))
        # session 4: junk, a worktree of an outside repository, a clone with a local commit, a clean clone, an empty
        # repository, a bare repository that alone holds a commit, a clone that pushed there, a submodule with a commit
        outside, origin, hub = os.path.join(tmp, 'outside'), os.path.join(tmp, 'origin'), os.path.join(tmp, 'hub.git')
        p4 = pads[4]
        repo(outside)
        repo(origin)
        git(outside, 'worktree', 'add', '-q', '-b', 'wt', os.path.join(p4, 'wt'))
        os.makedirs(os.path.join(p4, 'sub'))
        git(tmp, 'clone', '-q', origin, os.path.join(p4, 'sub', 'clone-local'))
        git(tmp, 'clone', '-q', origin, os.path.join(p4, 'sub', 'clone-clean'))
        commit(os.path.join(p4, 'sub', 'clone-local'), 'g')
        os.makedirs(os.path.join(p4, 'empty-repo'))
        git(os.path.join(p4, 'empty-repo'), 'init', '-q', '-b', 'main')
        git(tmp, 'clone', '-q', '--bare', origin, os.path.join(p4, 'backup.git'))
        git(tmp, 'clone', '-q', os.path.join(p4, 'backup.git'), os.path.join(p4, 'c2'))
        commit(os.path.join(p4, 'c2'), 'only-in-backup')
        git(os.path.join(p4, 'c2'), 'push', '-q', 'origin', 'main')
        git(tmp, 'clone', '-q', '--bare', origin, hub)
        git(tmp, 'clone', '-q', hub, os.path.join(p4, 'super'))
        git(os.path.join(p4, 'super'), 'submodule', 'add', '-q', origin, 'mod')
        git(os.path.join(p4, 'super'), 'commit', '-q', '-m', 'add submodule')
        git(os.path.join(p4, 'super'), 'push', '-q', 'origin', 'main')       # the superproject itself is pushed
        commit(os.path.join(p4, 'super', 'mod'), 'h')                         # the submodule holds a local commit
        # session 7: the scratchpad is a symlink to a directory that must survive
        pads[7] = os.path.join(base, '-home-x', sid(7), 'scratchpad')
        os.makedirs(os.path.dirname(pads[7]))
        os.symlink(victim, pads[7])
        stray = os.path.join(base, '-home-x', 'not-a-session', 'scratchpad')            # not a session id
        os.makedirs(stray)
        busy = {os.path.join(pads[6], 'junk')}                                          # session 6: a process works there
        # busy_paths sees a working directory, an open file, a command-line argument and an environment value
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)', f'--user-data-dir={pads[3]}/p'],
                                 cwd=pads[6], env=dict(os.environ, SELFTEST_DIR=f'{pads[5]}/e'))
        try:
            with open(os.path.join(pads[2], 'junk', 'a.txt')) as fh:
                used = busy_paths(base)
        finally:
            child.kill()
            child.wait()
        assert {pads[6], f'{pads[3]}/p', f'{pads[5]}/e', fh.name} <= used, used
        # scan: a fresh ctime counts although the mtime is old
        aged = os.path.join(tmp, 'aged')
        os.makedirs(aged)
        open(os.path.join(aged, 'a'), 'w').close()
        os.utime(os.path.join(aged, 'a'), (time.time() - 864000,) * 2)
        os.utime(aged, (time.time() - 864000,) * 2)
        assert scan(aged, time.time() - 3600)[0] is True and scan(aged, time.time() + 3600)[0] is False

        def go(**kw):
            return {r.get('session', '-'): r for r in cleanup(base, reg, proj, now=now, busy=busy,
                                                              is_alive=lambda pid: pid == 11, **kw)}

        for broken in ('{', json.dumps({'pid': 11})):                                   # unreadable entry; live pid, no id
            with open(os.path.join(reg, 'bad.json'), 'w') as fh:
                fh.write(broken)
            assert go()['-']['action'] == 'abort' and os.path.isdir(pads[1]), broken
        os.unlink(os.path.join(reg, 'bad.json'))
        assert go(dry=True)[sid(1)]['action'] == 'remove' and os.path.isdir(pads[1])    # a dry run removes nothing
        rows = go()
        assert {s: r['action'] for s, r in rows.items()} == {
            sid(1): 'removed', sid(2): 'live', sid(3): 'fresh', sid(4): 'removed', sid(5): 'fresh', sid(6): 'busy'}, rows
        assert not os.path.exists(pads[1]) and not rows[sid(1)]['errors'], rows[sid(1)]
        assert all(os.path.isfile(os.path.join(pads[n], 'junk', 'a.txt')) for n in (2, 3, 5, 6))
        left = sorted(os.listdir(p4)), sorted(os.listdir(os.path.join(p4, 'sub')))
        assert left == (['backup.git', 'sub', 'super', 'wt'], ['clone-local']), left
        wanted = {os.path.join(p4, name) for name in ('wt', 'sub/clone-local', 'backup.git', 'super', 'super/mod')}
        assert wanted <= set(rows[sid(4)]['kept']) and not rows[sid(4)]['errors'], rows[sid(4)]
        assert os.path.isfile(os.path.join(p4, 'wt', 'f')) and os.path.isfile(os.path.join(outside, 'f'))
        for gitdir, name in ((os.path.join(p4, 'backup.git'), 'only-in-backup'),
                             (os.path.join(p4, 'super', '.git', 'modules', 'mod'), 'h')):
            log = subprocess.run(['git', f'--git-dir={gitdir}', 'log', '--all', '--format=%s'], capture_output=True,
                                 text=True, env=env).stdout.split()
            assert name in log, (gitdir, log)                                           # the only copy of the commit survives
        assert os.path.islink(pads[7]) and os.path.isfile(os.path.join(victim, 'keep.txt'))
        assert os.path.isdir(stray)
        assert remove(os.path.join(tmp, 'victim'), base).startswith('refused')          # outside a scratchpad
        assert remove(os.path.join(base, '-home-x', sid(2)), base).startswith('refused')    # the session directory itself
        assert os.path.isdir(os.path.join(base, '-home-x', sid(2)))
    return 'ok'


def main():
    if sys.argv[1:] == ['--selftest']:
        print(selftest())
    elif sys.argv[1:] == ['--dry-run']:
        dry_run()
    elif sys.argv[1:] == ['--run']:
        run()
    else:                                                   # an unknown argument must never start a cleanup
        sys.exit('Usage:' + __doc__.split('Usage:')[1].rstrip())


def hook():
    """Hook mode: detach the cleanup, so the session exits at once."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), '--run'], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        main()
    else:
        try:
            hook()
        except Exception:
            pass
        sys.exit(0)
