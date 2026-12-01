#!/usr/bin/env python3
# PreToolUse(Bash) danger-pattern guard (audit F1, 2026-08-21).
# Mode: ~/.claude/hooks/claude-guard.mode = log | enforce (default log; tydzień log-only,
# potem flip). CLAUDE_GUARD_MODE env nadpisuje (do canary testów).
# Każde trafienie ląduje w ~/.claude/hooks/claude-guard.log jako linia JSON.
# ponytail: wzorce działają na surowym stringu komendy, bez parsowania shella —
# grep/rg/echo/printf o wzorzec (bez łańcucha komend) wyjęte spod kontroli, reszta
# fałszywych trafień wychodzi w tygodniu log-only. Upgrade path: parsować targety rm
# zamiast substringowych stref bezpiecznych, gdy log pokaże że gryzie.
import json
import os
import re
import sys
import time

try:
    event = json.load(sys.stdin)
except (json.JSONDecodeError, OSError):
    sys.exit(0)
if event.get("tool_name") != "Bash":
    sys.exit(0)
cmd = event.get("tool_input", {}).get("command", "")
if not cmd:
    sys.exit(0)

if re.match(r"\s*(grep|rg|echo|printf)\b", cmd) and not re.search(r"[;&|>]", cmd):
    sys.exit(0)

def strip_literals(c):
    # heredoc bodies: <<'TAG' ... TAG  /  <<TAG ... TAG
    c = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?\n.*?\n\1(?=\s|$)", "<<HEREDOC", c, flags=re.S)
    # long quoted literals (messages to agents, commit bodies) — paths and flags are short
    c = re.sub(r"\"[^\"\n]{60,}\"", '""', c)
    c = re.sub(r"'[^'\n]{60,}'", "''", c)
    return c

cmd = strip_literals(cmd)

SAFE_RM_ZONES = re.compile(
    r"/tmp/|/var/tmp/|worktrees/review-|node_modules|scratchpad|-bench|\.omx/|\.claude/jobs/"
)
# List the live checkouts that agents must not edit directly.
PROTECTED_PATHS = re.compile(
    r"/home/USER/live-app(?!\.worktrees/review-)"
)


def non_review_worktree(c):
    return any(not name.startswith("review-") for name in re.findall(r"\.worktrees/([^\s/'\"]+)", c))


def rm_rf(c):
    for m in re.finditer(r"\brm\s+((?:-[A-Za-z-]+\s+)+)", c):
        flags = m.group(1)
        if (re.search(r"r", flags, re.I) and "f" in flags) or "--force" in flags:
            if PROTECTED_PATHS.search(c) or non_review_worktree(c) or not SAFE_RM_ZONES.search(c):
                return True
    return False


RULES = [
    ("rm-rf-poza-strefa", rm_rf),
    ("force-push",
     lambda c: re.search(r"git\s+push\b[^|;&]*(--force(-with-lease)?\b|\s-f\b)", c)),
    ("git-reset-hard", lambda c: re.search(r"git\s+reset\s+--hard", c)),
    ("git-worktree-remove-cudzy",
     lambda c: re.search(r"git\s+(-C\s+\S+\s+)?worktree\s+(remove|prune)\b", c)
     and (non_review_worktree(c) or "review-" not in c)),
    ("git-branch-D-cudza",
     lambda c: any(not b.startswith("review/") for b in
                   re.findall(r"git\s+(?:-C\s+\S+\s+)?branch\s+(?:-D|-fd|-df|--delete\s+--force|--force\s+--delete)\s+(\S+)", c))),
    ("git-stash-goly",
     lambda c: re.search(r"git\s+(?:-C\s+\S+\s+)?stash\s*(?:$|[;&|)])", c)
     or re.search(r"git\s+(?:-C\s+\S+\s+)?stash\s+(pop|drop|clear)\b", c)),
    ("git-checkout-kropka",
     lambda c: re.search(r"git\s+(?:-C\s+\S+\s+)?(checkout|restore)\s+(--\s+)?\.(?=\s|$)", c)
     and "review-" not in c),
    ("git-clean-fdx",
     lambda c: any(re.search(r"f", f, re.I) and re.search(r"[dxX]", f)
                   for f in re.findall(r"git\s+clean\s+((?:-[A-Za-z]+\s*)+)", c))),
    ("mkfs", lambda c: re.search(r"\bmkfs(\.|\s)", c)),
    ("dd-na-urzadzenie", lambda c: re.search(r"\bdd\b[^|;&]*\bof=/dev/", c)),
    ("zapis-do-blockdev", lambda c: re.search(r">\s*/dev/(sd|nvme|mmcblk|loop)", c)),
    ("curl-pipe-sh", lambda c: re.search(r"\b(curl|wget)\b[^|;&]*\|\s*(ba|z|da)?sh\b", c)),
]

hits = [name for name, rule in RULES if rule(cmd)]
if not hits:
    sys.exit(0)

HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
mode = os.environ.get("CLAUDE_GUARD_MODE")
if not mode:
    try:
        with open(os.path.join(HOOKS_DIR, "claude-guard.mode")) as fh:
            mode = fh.read().strip()
    except OSError:
        mode = "log"
if mode not in ("log", "enforce"):
    mode = "log"

try:
    with open(os.path.join(HOOKS_DIR, "claude-guard.log"), "a") as fh:
        fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                             "mode": mode, "rules": hits, "cmd": cmd[:300]},
                            ensure_ascii=False) + "\n")
except OSError:
    pass

if mode == "enforce":
    print("claude-guard: zablokowane ({}) — jeśli to celowe, owner uruchamia sam"
          " przez '!'".format(", ".join(hits)), file=sys.stderr)
    sys.exit(2)
sys.exit(0)
