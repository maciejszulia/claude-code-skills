#!/usr/bin/env python3
"""Doradca Claude Code i flot (owner 03.09.2026: „stwórz hooka, żeby mi sugerować jak używać claude-code i jak ustawiać
floty; sugeruj ustawienia flot, gdy trzeba pracować z subagentami").

UserPromptSubmit: zawsze krótka reguła doradcy; gdy prompt dotyczy flot/subagentów, karta floty z żywymi limitami
z ~/.claude/rate_limits.json. PreToolUse (Agent|Workflow): checklista przed spawnem, bez blokowania.
Nigdy nie blokuje: każdy błąd = cicho, kod 0. Sesje subagentów (/subagents/ w transcript_path) pomijane."""
import datetime
import json
import os
import re
import sys

FLOTA = re.compile(
    r"\b(sub-?agent\w*|agent(?:ów|ow|ami|ach|y|a|em|om)?|flot\w*|fleet\w*|zesp[oó][lł]\w*|team\w*|worker\w*"
    r"|omx|workflow\w*|ultracode|r[oó]wnoleg\w*|person[ay]|agency)\b",
    re.I,
)

REGULA = (
    "Doradca Claude Code: jeśli do tego zadania pasuje inny tryb pracy w Claude Code (subagenci/flota, Workflow, "
    "zmiana effort, plan mode, /loop, skill, hook, worktree), zaproponuj go ownerowi w jednej linii na końcu "
    "odpowiedzi, z komendą. Gdy nic nie pasuje, nie pisz nic."
)

KARTA = (
    "Owner chce propozycji ustawień floty PRZED startem subagentów. Pokaż mu tabelę: rola | persona "
    "(~/.claude/agents/*.md) | typ agenta (reader-opus5-1m, worker-opus48, worker-opus5-1m, persona) | model+effort "
    "| liczba. Pod tabelą: koszt w tokenach (N × ~135 k Opus 5 max, ~100 k czytelnik Opus 4.8, boot ~25 k na agenta), "
    "ETA, która pula (Claude / Codex), {limity}.\n"
    "Reguły: Agent tool ≤ 5 agentów (optimum 2, 0 gdy wystarczy kilka wywołań narzędzi); > 5 tylko Workflow i tylko "
    "na wyraźne polecenie ownera. Plan/zlecenia: Fable 5.1 high (max gdy flota > 4 albo owner każe). Review/obalacz: "
    "Opus 5. Kod: Codex/OMX albo Opus 4.8 high w segmentach 120–300 linii. Czytanie całego repo: reader-opus5-1m. "
    "Po starcie sprawdź model/effort w agent-*.jsonl i podaj je w raporcie. Pełny playbook: skill claude-team."
)

CHECK = (
    "Przed spawnem (hook doradca): model i effort podane jawnie? Owner dostał tabelę floty + koszt w tokenach + ETA "
    "(albo sam wydał polecenie)? ≤ 5 agentów przez Agent tool? Brief ma 6 punktów ze skillu claude-team (zakres, "
    "ścieżki, komendy, kształt wyniku, zakazy, scratchpad)? Po starcie: grep model/effort w transkryptach subagentów."
)


def limity():
    try:
        d = json.load(open(os.path.expanduser("~/.claude/rate_limits.json")))
        out = []
        for k, n in (("five_hour", "5 h"), ("seven_day", "7 d")):
            v = d.get(k) or {}
            r = v.get("resets_at")
            reset = datetime.datetime.fromtimestamp(r).strftime("%d.%m %H:%M") if r else "?"
            out.append(f"{n} {v.get('used_percentage', '?')} % (reset {reset})")
        return "limity Claude teraz: " + ", ".join(out)
    except Exception:
        return "limity Claude: brak ~/.claude/rate_limits.json"


def main():
    try:
        d = json.load(sys.stdin)
    except Exception:
        return
    if "/subagents/" in str(d.get("transcript_path", "")):
        return
    ev = d.get("hook_event_name") or ("UserPromptSubmit" if "prompt" in d else "PreToolUse" if "tool_name" in d else "")
    if ev == "UserPromptSubmit":
        ctx = REGULA
        if FLOTA.search(str(d.get("prompt", ""))):
            ctx += "\n" + KARTA.format(limity=limity())
    elif ev == "PreToolUse" and d.get("tool_name") in ("Agent", "Workflow"):
        ctx = CHECK
    else:
        return
    # ensure_ascii domyślnie: polskie znaki jako \uXXXX, żeby stdout bez locale UTF-8 nie wywalił hooka
    print(json.dumps({"suppressOutput": True, "hookSpecificOutput": {"hookEventName": ev, "additionalContext": ctx}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
