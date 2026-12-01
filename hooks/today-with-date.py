#!/usr/bin/env python3
"""Owner rule of 27 Nov 2026 ("JEŻELI GDZIEKOLWIEK PISZESZ DZIŚ TO PISZESZ DZIŚ - (DZISIEJSZA DATA. MIESIĄC, ROK,
GODZINA MINUTA) ZRÓB Z TEGO HOOKA ALBO SKILLA").

UserPromptSubmit: on every prompt, inject the rule with the current local date and time, so any "dziś" the
agent writes reads "dziś – DD.MM.RRRR, GG:MM". Never blocks: every error is silent, exit code 0.
Subagent sessions (/subagents/ in transcript_path) are skipped.
Self-check: python3 today-with-date.py --demo
"""
import json
import sys
from datetime import datetime


def context_for(payload, now):
    if "/subagents/" in str(payload.get("transcript_path", "")):
        return None
    stamp = now.strftime("%d.%m.%Y, %H:%M")
    return (f"Reguła ownera 2026-11-27 (hook today-with-date): każde słowo „dziś” w tekście agenta (czat, raport, plik, "
            f"wydruk, etykieta w programie) MUSI mieć datę i godzinę: „dziś – {stamp}”. Teraz jest {stamp}. "
            "Godzinę bierz z `date`, gdy tekst powstaje później niż ten prompt.")


def demo():
    ctx = context_for({"prompt": "x"}, datetime(2026, 11, 27, 14, 19))
    assert "dziś – 27.11.2026, 14:19" in ctx, ctx
    assert context_for({"transcript_path": "/a/subagents/b.jsonl"}, datetime.now()) is None
    print("OK   today-with-date")


if __name__ == "__main__":
    if sys.argv[1:] == ["--demo"]:
        demo()
        sys.exit(0)
    try:
        ctx = context_for(json.load(sys.stdin), datetime.now())
        if ctx:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}))
    except Exception:
        pass
    sys.exit(0)
