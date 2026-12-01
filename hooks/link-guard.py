#!/usr/bin/env python3
"""Stop hook: an answer that says something was saved must carry a link (owner rule of 2026-11-16).

Reads the Stop event JSON on stdin. If the last assistant message contains a "saved" word
(zapisane, zapisałem, zapisano, dopisałem ...) and no link, the hook blocks the stop once and asks
for the link. A link is a path with a line number (`~/notes/rules.md:12`) or a URL.
A "saved" word that only describes ("nie zapisałem", "czy jest zapisane", "zapisana tak, żeby") does not count.

A link must also be one the owner can click (owner rule of 2026-12-01). The hook blocks the stop once when a file
link (`/path/file.md:12`, `~/file.md:12`) points at a file that does not exist, and it appends every URL and every
absolute path of the answer to ~/.cache/claude-links. tools/open-link reads that index to open a path that the
terminal has wrapped over two rows.

Usage: link-guard.py < event.json
       link-guard.py --selftest
"""
import json
import os
import re
import sys
import tempfile

# A finished save: zapisałem, zapisał, zapisaliśmy, zapisano, the nominative participle (zapisany, zapisana, zapisane)
# and the genitive next to a numeral ("15 wiadomości jest zapisanych", "zapisanych zostało 15"). Other cases describe.
# The saving verbs. "Wpisać" stays out: on 10 days of answers it added 6 right blocks and 13 wrong ones,
# because "wpisałem" mostly means typing into a form.
VERB = r"(?:za|do)pisa"
SAVED = re.compile(rf"\b{VERB}(?:ł\w*|li\w*|n[aeoy])\b"
                   rf"|\b(?:jest|było|zostało)\s+{VERB}nych\b|\b{VERB}nych\s+(?:jest|było|zostało)\b", re.IGNORECASE)
# The same words when they claim nothing: a negation, a question, the quoted word itself, the manner of writing.
# Each alternative reaches only as far as the word it excuses: "nie" across auxiliary words, "czy" up to the next
# conjunction and 80 characters, so "sprawdziłem, czy test przechodzi i zapisałem wynik" stays a claim.
# ponytail: a word list, measured on 10 days of answers; "zapisane w Lean" or "zapisane CV" still ask for a link.
# Parse the sentence (a tagger such as Morfeusz) if the false blocks start to cost more than one extra turn.
DESCRIBES = re.compile(
    rf"\bnie\s+(?:(?:jest|są|był\w*|został\w*|jeszcze|już)\s+){{0,2}}{VERB}"
    rf"|(?<!\btak\s)\bczy\b(?:(?!\b(?:i|oraz|a|ale|więc|potem)\b)[^,;.!?\n]){{0,80}}\b{VERB}"
    rf"|[„\"`]{VERB}\w+[”“\"`]"
    rf"|\b{VERB}n\w+\s+(?:tak,?\s+(?:żeby|aby|by)|inaczej|poprawnie|błędnie|źle)\b"
    rf"|\b(?:poprawnie|błędnie|źle|inaczej)\s+{VERB}n"
    rf"|\bdopisa(?:ł|li)\w*by\w*",  # conditional mood, e.g. dopisałbym
    re.IGNORECASE)
LINK = re.compile(r"https?://\S+|[~/][\w./~-]*\w:\d+")
REASON = ("Reguła ownera 2026-11-16 (~/.claude/CLAUDE.md, sekcja „linki do reguł i do zapisów”): odpowiedź ze słowem "
          "„zapisane” albo „dopisałem” MUSI podać link do miejsca zapisu: `ścieżka:linia` albo adres URL. "
          "Dopisz link i zakończ odpowiedź.")
# A path counts only from its first character: the tail of a relative path ("src/app.py:3" -> "/app.py:3") and
# a path cut with an ellipsis ("/home/…/rules.md:27") are no match.
START = r"(?<![\w./~…*+@:-])"
FILE_LINK = re.compile(START + r"(~?/[\w./~+@-]*\w):\d+")
ANY_PATH = re.compile(START + r"~?/[\w./~+@-]*\w(?::\d+)?")
URL = re.compile(r"https?://[^\s)>\]`\"”]+")
FENCE = re.compile(r"```.*?```", re.DOTALL)
MISSING = ("Reguła ownera 2026-12-01 (~/.claude/CLAUDE.md, sekcja „klikalne linki do plików”): link {link} wskazuje "
           "plik, który nie istnieje na tej maszynie. Podaj pełną ścieżkę istniejącego pliku z linią. Jeżeli plik leży "
           "na innej maszynie albo jest przykładem, to napisz to obok linku i zakończ odpowiedź.")
INDEX = os.path.expanduser("~/.cache/claude-links")  # read by tools/open-link
KEEP = 500  # lines; the opener searches from the newest


def missing_link(text):
    """The first file link whose file is absent, or None. A fenced block holds examples; a URL port is no line."""
    # ponytail: a path on another machine or an example in running text costs one extra turn; add an allow-list
    # (a marker next to the link) if such blocks start to repeat.
    for m in FILE_LINK.finditer(URL.sub(" ", FENCE.sub(" ", text))):
        if not os.path.exists(os.path.expanduser(m.group(1))):
            return m.group(0)
    return None


def remember(text, index=INDEX):
    """Append the URLs and the absolute paths of the answer to the index; each link once, the newest last."""
    new = list(dict.fromkeys([u.rstrip(".,;:") for u in URL.findall(text)] + ANY_PATH.findall(URL.sub(" ", text))))
    if not new:
        return
    try:
        old = open(index, encoding="utf-8").read().split("\n") if os.path.exists(index) else []
        lines = [line for line in old if line and line not in new] + new
        os.makedirs(os.path.dirname(index), exist_ok=True)
        tmp = f"{index}.{os.getpid()}"
        # the answers of every session pass through here: the index is readable by the owner only
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write("\n".join(lines[-KEEP:]) + "\n")
        os.replace(tmp, index)
    except OSError:
        pass  # the index is a convenience; a full disk never blocks a session


def verdict(event):
    """None lets the answer through; a string is the reason for a block."""
    if event.get("stop_hook_active"):
        return None  # one reminder per stop, never a loop
    text = event.get("last_assistant_message") or ""
    saved = list(SAVED.finditer(text))
    described = [m.span() for m in DESCRIBES.finditer(text)] if saved else []
    claims = any(not any(a <= m.start() < b for a, b in described) for m in saved)
    # ponytail: a link anywhere in the answer passes; pair each "saved" word with its own link if that proves too weak
    if claims and not LINK.search(text):
        return REASON
    link = missing_link(text)
    return MISSING.format(link=link) if link else None


def selftest():
    say = lambda text, **more: verdict({"last_assistant_message": text, **more})
    here = os.path.abspath(__file__)  # a file that exists wherever the self-test runs
    assert say("Regułę zapisałem w pamięci.") == REASON
    assert say("Opus zapisał regułę w repo.") == REASON
    assert say(f"Zapisane: `{here}:126`.") is None
    # a file link must point at a file that exists
    assert say("Reguła: `/no/such/dir/rules.md:12`.") == MISSING.format(link="/no/such/dir/rules.md:12")
    assert say("Reguła: ~/no-such-file-for-link-guard.md:3") == MISSING.format(link="~/no-such-file-for-link-guard.md:3")
    assert say("Zapisane: `/no/such/dir/rules.md:12`.") == MISSING.format(link="/no/such/dir/rules.md:12")
    assert say("/no/such/dir/rules.md:12", stop_hook_active=True) is None
    assert say("Zmiana w `src/app.py:3`.") is None                        # a relative path is not checked
    assert say("Strona: http://127.0.0.1:3002/papercuts@L394.") is None    # a port is not a line number
    assert say("Przykład:\n```\n/no/such/file.md:1\n```") is None          # a fenced block holds examples
    assert say("Skrót: /home/…/rules.md:27.") is None                      # a path cut with an ellipsis
    # the index holds URLs and absolute paths, each once, the newest last
    with tempfile.TemporaryDirectory() as d:
        index = os.path.join(d, "cache", "links")
        remember("Brak linków.", index)
        assert not os.path.exists(index)
        remember(f"Zobacz `{here}:1` i https://example.com/a.", index)
        remember(f"Znowu {here}:1 oraz ~/x.md:2, bez src/app.py:3.", index)
        assert open(index, encoding="utf-8").read().split() == ["https://example.com/a", f"{here}:1", "~/x.md:2"]
        assert os.stat(index).st_mode & 0o777 == 0o600
    assert say("Commit: https://example.com/c/abc, zapisane.") is None
    assert say("Partia 1 rusza.") is None
    assert say("Zapisanie pliku trwa 2 s.") is None          # the noun is not a claim about a finished save
    assert say("zapisane", stop_hook_active=True) is None    # the second stop always passes
    assert verdict({}) is None
    # the participle as a claim still needs a link
    assert say("Stan jest zapisany w SB.") == REASON
    assert say("15 wiadomości jest zapisanych.") == REASON
    assert say("Tego nie było w pamięci, więc zapisałem regułę.") == REASON  # a negation elsewhere excuses nothing
    # the same words when they only describe
    assert say("Proces to dawna indukcja zapisana tak, żeby inni mogli z niej dedukować.") is None
    assert say("Reguła nie jest jeszcze zapisana w pamięci.") is None
    assert say("Sprawdzam, czy problem jest już zapisany w papercuts.") is None
    assert say("Hook reaguje na słowo „zapisane”.") is None
    assert say("Obszedłem to skryptem zapisanym w pliku.") is None
    assert say("Sprawdzam, czy Opus zapisał wynik.") is None
    assert say("Hook reaguje na słowo „zapisane“.") is None                  # the German-style closing quote
    # a claim next to "nie", "czy" or a conjunction is still a claim
    assert say("Nie tylko zapisałem regułę, ale też dodałem test.") == REASON
    assert say("Sprawdziłem, czy test przechodzi i zapisałem wynik w SB.") == REASON
    assert say("Tak czy inaczej zapisałem notatkę.") == REASON
    assert say("Zapisanych zostało 15 wiadomości.") == REASON
    assert say("Reguła jest zapisana w formacie YAML w pamięci.") == REASON  # a format can come with a place
    assert say("Dopisałem regułę do pamięci.") == REASON
    assert say("Dopisanych zostało 5 wierszy.") == REASON
    assert say("W rejestrze jest dopisanych 5 wierszy.") == REASON
    assert say("Testu nie dopisałem.") is None
    assert say("Sprawdzam, czy wiersz jest dopisany.") is None
    assert say("Hook nie rozpoznaje słowa „dopisałem”.") is None
    assert say("Linia jest dopisana tak, żeby test przeszedł.") is None
    assert say("Daty są poprawnie dopisane.") is None
    assert say("Poprawka: dopisałbym 1 zdanie.") is None
    assert say("Wpisałem wynik do rejestru.") is None  # "wpisać" stays out
    print("ok")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return  # malformed input never blocks a session
    remember(event.get("last_assistant_message") or "")
    reason = verdict(event)
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


if __name__ == "__main__":
    main()
