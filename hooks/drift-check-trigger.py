#!/usr/bin/env python3
"""Owner rule of 24 Nov 2026 ("jak ci mówię Zadaj to info to odpalasz skilla Drift check zapisz sobie Hooka").

UserPromptSubmit: when the owner's prompt contains "zadaj to info" or "zapisz to info" (also without "to"),
inject a reminder to run the drift-check skill for the current work and show the result to the owner.
Never blocks: every error is silent, exit code 0. Subagent sessions (/subagents/ in transcript_path) are skipped.
Self-check: python3 drift-check-trigger.py --demo
"""
import json
import re
import sys

TRIGGER = re.compile(r"\b(zadaj|zapisz)\s+(to\s+)?info\b", re.I)

CONTEXT = (
    "Hook drift-check (reguła ownera 2026-11-24): owner napisał frazę „zadaj/zapisz to info”. Najpierw zapisz nowe "
    "informacje ownera (pamięć, AGENTS.md, link do zapisu), potem uruchom skill drift-check (/drift-check) dla bieżącej "
    "pracy i wykonaj każdy krok skillu: kroki po kolei, pogrubione odchylenia, tabela odchyleń z rekomendacjami "
    "i Q&A z ownerem (AskUserQuestion), jak rozwiązać każde odchylenie (reguła ownera 2026-11-30)."
)


def context_for(payload):
    if "/subagents/" in str(payload.get("transcript_path", "")):
        return None
    if TRIGGER.search(str(payload.get("prompt", ""))):
        return CONTEXT
    return None


def demo():
    assert context_for({"prompt": "Spotkanie było we wtorek. Zadaj to info"}) == CONTEXT
    assert context_for({"prompt": "zapisz info o stawce"}) == CONTEXT
    assert context_for({"prompt": "ZAPISZ TO INFO"}) == CONTEXT
    assert context_for({"prompt": "wyślij CV do firm"}) is None
    assert context_for({"prompt": "zadaj to info", "transcript_path": "/x/subagents/agent-1.jsonl"}) is None
    print("demo OK")


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return
    ctx = context_for(payload)
    if ctx:
        # ensure_ascii by default: Polish characters as \uXXXX, so a stdout without a UTF-8 locale cannot break the hook
        print(json.dumps({"suppressOutput": True,
                          "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}))


if __name__ == "__main__":
    if sys.argv[1:] == ["--demo"]:
        demo()
        sys.exit(0)
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
