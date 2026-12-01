#!/usr/bin/env python3
"""Claude Code PostToolUse hook: keep a `## Provenance` footer on SilverBullet pages.

Fires after Write/Edit. If the written file is a Markdown page inside the SilverBullet space,
append (or refresh) one provenance line for this session per page:
timestamp | agent | model+effort | session | start-end | tokens | action | trigger | evidence
Owner rule 2026-08-18 (provenance-standard.md). Stdlib only; fails silently (never blocks a write).
"""
import json, os, re, sys, datetime

SPACE = "/home/ms/.local/share/silverbullet/space/"
SETTINGS = os.path.expanduser("~/.claude/settings.json")

def read_transcript(path):
    """Return (model, effort, start_iso, tokens_in, tokens_out, cache) from a JSONL transcript."""
    model, start, t_in, t_out, cache = None, None, 0, 0, 0
    if not path or not os.path.exists(path):
        return model, None, start, t_in, t_out, cache
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            ts = d.get("timestamp")
            if ts and not start:
                start = ts
            msg = d.get("message") or {}
            if d.get("type") == "assistant" or msg.get("role") == "assistant":
                model = msg.get("model") or model
                u = msg.get("usage") or {}
                t_in += int(u.get("input_tokens") or 0)
                t_out += int(u.get("output_tokens") or 0)
                cache += int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
    return model, None, start, t_in, t_out, cache

def effort_from_settings():
    try:
        return json.load(open(SETTINGS)).get("effortLevel") or "n/a"
    except Exception:
        return "n/a"

def fmt(n):
    return f"{n/1e6:.1f}M" if n >= 1e6 else (f"{n/1e3:.0f}k" if n >= 1e3 else str(n))

def local_iso(dt=None):
    dt = dt or datetime.datetime.now().astimezone()
    s = dt.strftime("%Y-%m-%dT%H:%M%z")
    return s[:-2] + ":" + s[-2:]

def hhmm_from_iso(ts):
    try:
        dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%H:%M")
    except Exception:
        return "n/a"

SESSIONS_PAGE = SPACE + "sessions.md"

def session_ledger(payload):
    """SessionStart/SessionEnd: append one START/END line to the sessions ledger page."""
    ev = payload.get("hook_event_name")
    sid = payload.get("session_id") or "n/a"
    cwd = payload.get("cwd") or "n/a"
    model, _, start_ts, t_in, t_out, cache = read_transcript(payload.get("transcript_path"))
    if not model:
        try:
            model = json.load(open(SETTINGS)).get("model") or "n/a"
            model += " (settings default)"
        except Exception:
            model = "n/a"
    now = local_iso()
    if ev == "SessionStart":
        line = (f"- {now} | START | Claude Code | {model}, effort {effort_from_settings()} | session {sid} | "
                f"cwd `{cwd}` | source {payload.get('source') or 'n/a'}")
    else:
        dur = "n/a"
        if start_ts:
            try:
                st = datetime.datetime.fromisoformat(start_ts.replace("Z", "+00:00"))
                dur = f"{int((datetime.datetime.now(datetime.timezone.utc) - st).total_seconds() // 60)} min"
            except Exception:
                pass
        line = (f"- {now} | END | Claude Code | {model} | session {sid} | start {hhmm_from_iso(start_ts) if start_ts else 'n/a'} "
                f"duration {dur} | tokens in {fmt(t_in)} / out {fmt(t_out)} / cache {fmt(cache)} (transcript sum) | reason {payload.get('reason') or 'n/a'}")
    if not os.path.exists(SESSIONS_PAGE):
        head = ("---\ntitle: \"Rejestr sesji agentów (auto-hook)\"\ntags: [sessions, provenance, auto]\n---\n\n"
                "# Rejestr sesji agentów\n\nJedna linia na start i koniec sesji Claude Code (hook SessionStart/SessionEnd, "
                "`~/.claude/hooks/sb-provenance.py`). Format wg [[provenance-standard]].\n\n## Sesje\n")
        with open(SESSIONS_PAGE, "w") as fh:
            fh.write(head)
    with open(SESSIONS_PAGE, "a") as fh:
        fh.write(line + "\n")
    return 0

def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if payload.get("hook_event_name") in ("SessionStart", "SessionEnd"):
        return session_ledger(payload)
    if payload.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return 0
    path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not path.startswith(SPACE) or not path.endswith(".md") or not os.path.exists(path):
        return 0
    sid = payload.get("session_id") or "n/a"
    model, _, start_ts, t_in, t_out, cache = read_transcript(payload.get("transcript_path"))
    model = model or "n/a"
    effort = effort_from_settings()
    now = local_iso()
    end_hhmm = datetime.datetime.now().strftime("%H:%M")
    start_hhmm = hhmm_from_iso(start_ts) if start_ts else "n/a"
    tool = payload.get("tool_name")

    text = open(path, "r", errors="replace").read()
    marker = f"session {sid}"
    lines = text.split("\n")
    # find existing auto line for this session on this page
    idx = None
    for i, l in enumerate(lines):
        if l.startswith("- ") and marker in l and "| auto-hook |" in l:
            idx = i
            break
    edits = 1
    if idx is not None:
        m = re.search(r"action: (\d+) writes?", lines[idx])
        if m:
            edits = int(m.group(1)) + 1
    line = (f"- {now} | Claude Code (auto-hook) | {model}, effort {effort} | session {sid} | "
            f"start {start_hhmm} end {end_hhmm} | tokens in {fmt(t_in)} / out {fmt(t_out)} / cache {fmt(cache)} (transcript sum) | "
            f"auto-hook | action: {edits} write{'s' if edits != 1 else ''} via {tool} | trigger: n/a | evidence: space git log")
    if idx is not None:
        lines[idx] = line
        new_text = "\n".join(lines)
    else:
        base = text if text.endswith("\n") else text + "\n"
        if "## Provenance" in base:
            new_text = base + line + "\n"
        else:
            new_text = base + "\n## Provenance\n" + line + "\n"
    if new_text != text:
        with open(path, "w") as fh:
            fh.write(new_text)
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
