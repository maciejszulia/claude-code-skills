---
name: drift-check
description: After a long session, or when receiving a branch from OMX/Codex, narrate in plain words each step the change actually performs, in the order it happens, and bold every place where the current diff, branch or merge request has drifted from the owner's most recently stated intent. Use when the owner says "/drift-check", "sprawdź odchylenia", "sprawdź dryf", "co tu właściwie robimy", "opowiedz po kolei", "czy to jeszcze jest to, co chciałem", or before handing a branch to the owner for merge. Also every morning, and when the owner says "drift check wszystkich sesji" or "sprawdź otwarte sesje": the open-sessions mode checks every live Claude Code session on the machine.
---

# Drift check

Source: tip from an Anthropic engineer (Claude Code newsletter, 2026-09-19). The goal is to find where the owner's mental model and the actual change differ, without the owner re-reading the thread.

1. **Find the intent.** Take the owner's most recent statement of what the change must do: the latest owner message about it in this conversation, else the order file (`docs/orders/…`) the branch was built from. Quote it in one line. If the intent is ambiguous or you cannot find it, say so and stop instead of guessing.
2. **Read what actually exists.** The real diff, not your memory of it: `git diff <base>...HEAD` for a branch (base = the branch it will merge into), `git diff` plus `git diff --staged` for uncommitted work. Read the changed code paths end to end.
3. **Narrate.** In Polish, no jargon (IT terms stay in English), one short paragraph or numbered step per stage, **in the order things happen at run time** (request → validation → write → notification…), not in file order. Each step names the file:line it lives in.
4. **Bold the drift inline.** Wrap in `**…**` every sentence where the change does something the intent did not ask for, skips something it asked for, or does it differently (other scope, other default, other data touched). Do not bold matches.
5. **Zacznij raport od 2 list** według sekcji „Dwie listy na początku raportu”.
6. **Zamknij raport tabelą odchyleń i przeprowadź Q&A** według sekcji „Tabela odchyleń i Q&A”.

Rules: Polish wording (owner, 2026-11-24): write „odchylenie” / „odchylenia”, never „dryf”. Report only what you checked in the diff; mark anything inferred as unverified. The owner will paste your answer back as a quote and reply to the parts that stand out, so keep every step addressable (numbered). In a pair the other hemisphere reviews the report before the owner sees it (step 7 of the open-sessions mode).

## Dwie listy na początku raportu

Owner 2026-12-29, 05:18, dosłownie: „DriftCheck to jest to, o co prosiłem i co zrobiłeś, oraz to, co prosiłem i czego nie zrobiłeś.” Sekcja obowiązuje w każdym trybie skillu. Każdy raport MUSI zaczynać się od 2 list:

1. **Prosiłeś i zrobiłem.** 1 punkt opisuje 1 prośbę ownera i podaje dowód: link, commit, plik albo zrzut.
2. **Prosiłeś i nie zrobiłem.** 1 punkt opisuje 1 prośbę ownera, powód i ruch, który zamyka sprawę. Prośba wykonana częściowo stoi na tej liście, z nazwą brakującej części.

Zbierz prośby z każdej wiadomości ownera w sprawdzanej sesji, także z głosówek, a nie tylko z najnowszej wiadomości. Prośbę, której stanu agent nie sprawdził, zapisz na drugiej liście z dopiskiem „niesprawdzone”.

Na Telegramie raport jest zwykłym tekstem: 2 listy, potem numerowane odchylenia z rekomendacją, bez tabeli i bez ścieżek do plików. Zamiast `AskUserQuestion` agent pisze, które numery wykona po 1 słowie „tak”. Ruch klasy C ma osobne słowo zgody.

## Tabela odchyleń i Q&A

Owner 2026-11-30, 22:01: „jak robie driftcheck to chcialbym miec zawsze tabele z odchyleniami i rekomendacjami a potem qa jak to rozwiazac, zmien”. Sekcja obowiązuje w każdym trybie skillu. Q&A oznacza pytania do ownera narzędziem `AskUserQuestion`: 1 pytanie na 1 odchylenie. Owner 2026-12-01, 13:11: „masz qa zmodyfikowac aby dawalo tyle pytan ile jest numerow”. Q&A MUSI mieć tyle pytań, ile wierszy z numerem ma tabela.

Wykonaj każdy krok w tej kolejności:

1. **Tabela.** Zamknij raport tabelą z kolumnami: Nr, Odchylenie, Dowód, Rekomendacja, Klasa, Termin. 1 wiersz opisuje 1 pogrubione odchylenie z raportu.
   - Nr ma postać O1, O2, O3.
   - Dowód to file:line, commit lub cytat z godziną.
   - Rekomendacja nazywa 1 działanie: zostaw, cofnij albo zmień (z opisem zmiany).
   - Klasa to A, B albo C. Termin to data i godzina z `date`.
   - W trybie „otwarte sesje” 1 tabela obejmuje każdą sesję. Kolumna Sesja stoi po kolumnie Nr.
   - Jeżeli agent nie znalazł odchyleń, to tabela ma 1 wiersz ze zdaniem „Odchyleń nie znalazłem” oraz z intencją i diffem, które agent porównał. Wtedy pomiń kroki 2 i 3.
2. **Q&A.** Po pokazaniu raportu ownerowi zapytaj ownera o każde odchylenie z tabeli. Liczba pytań MUSI być równa liczbie wierszy tabeli: 12 wierszy to 12 pytań.
   - Nagłówek pytania to Nr. Tekst pytania ma na początku Nr, numer pytania i liczbę pytań, np. „O5 (pytanie 5 z 12)”. Pytanie powtarza odchylenie w 1 zdaniu i podaje klasę oraz termin. Jeżeli okno pytania zasłania raport, to owner widzi tylko pytanie.
   - Pierwsza opcja to rekomendacja z dopiskiem „(rekomendacja)”. Dodaj od 1 do 3 włącznie innych opcji z listy: zostaw, cofnij, zmień inaczej, później.
   - Opis opcji podaje działanie, które agent wykona po wyborze opcji, oraz koszt.
   - 1 wywołanie narzędzia zawiera co najwyżej 4 pytania. Gdy owner odpowie na wywołanie, zadaj co najwyżej 4 następne pytania w następnym wywołaniu. Agentowi NIE WOLNO połączyć 2 odchyleń w 1 pytaniu.
   - Przed krokiem 3 policz zadane pytania. Jeżeli liczba zadanych pytań jest mniejsza niż liczba wierszy tabeli, to zadaj brakujące pytania. Agent zaczyna krok 3 po odpowiedzi ownera na końcowe pytanie.
   - W klasie C wybór opcji jest jawnym „tak” ownera tylko dla działania z opisu opcji.
3. **Rozwiązanie.** Wykonaj działanie z opisu opcji, którą wybrał owner.
   - Zapisz w work_state jako pozycję `todo` każde odchylenie z odpowiedzią „później” albo bez odpowiedzi. Pola: `task`, `class`, `recommendation`, `deadline`. Po terminie obowiązuje reguła 3 klas decyzji z `~/.claude/CLAUDE.md`.
   - W trybie „otwarte sesje” dopisz decyzję ownera do każdego wiersza tabeli w raporcie w SB.
   - Pokaż ownerowi tabelę wyniku z kolumnami: Nr, decyzja ownera, stan, dowód. Krok kończy się, gdy każdy wiersz ma wykonane działanie albo pozycję `todo` w work_state.

Do chwili odpowiedzi ownera agent zostawia sprawdzaną pracę bez zmian. Tylko lider prowadzi Q&A, bo tylko lider pisze do ownera. Agent, który nie jest liderem, wysyła tabelę liderowi. Jeżeli sesja lidera nie ma narzędzia `AskUserQuestion`, to lider zapisuje pytania pod tabelą jako numerowaną listę „Q&A” z tymi samymi opcjami.

## Tryb: otwarte sesje

Owner 2026-11-15: „zrób drift check wszystkich moich sesji które mam teraz otwarte”. Tryb sprawdza każdą sesję Claude Code, której proces żyje na tej maszynie. Lider uruchamia tryb każdego ranka (VSM, system S3*).

Wykonaj każdy krok w tej kolejności:

1. Wypisz sesje: `python3 scripts/open_sessions.py` oraz narzędzie `ListAgents`. Pole `entrypoint` równe `cli` albo `claude-desktop` oznacza sesję ownera. Pole `entrypoint` równe `sdk-ts` albo `sdk-cli` oznacza sesję uruchomioną przez narzędzie.
2. Dla każdej sesji ownera uruchom `python3 scripts/session_digest.py <transkrypt> <początek dnia ISO>`. Wynik: polecenia ownera, agenci, commity, zapisane pliki, 2 końcowe odpowiedzi.
3. Sprawdź każdą deklarację z digestu w źródle: `git log`, `git status`, work_state, pliki. Cytat z godziną znajdź komendą `python3 scripts/grep_transcript.py <transkrypt> <wzorzec> [od] [do] [data]`.
4. Dla każdej sesji opisz polecenie ownera, numerowane kroki stanu i pogrubione odchylenia. Sesję bez odchyleń oznacz zdaniem „Odchyleń nie znalazłem”.
5. Zamknij raport tabelą odchyleń według sekcji „Tabela odchyleń i Q&A”, krok 1.
6. Zapisz raport w SB: `briefings/RRRR-MM-DD-drift-check-open-sessions.md`.
7. Wyślij raport do oceny, zanim pokażesz raport ownerowi: raport lidera ocenia lewa półkula, a raport lewej półkuli ocenia lider. Jeżeli druga półkula nie działa, to raport podaje zdanie „bez oceny drugiej półkuli” oraz powód.
8. Pokaż raport ownerowi. Potem przeprowadź Q&A według sekcji „Tabela odchyleń i Q&A”, kroki 2 i 3.

NIE WOLNO czytać plików `*.key` z rejestru `~/.claude/sessions/`: pliki zawierają sekrety. Sesja w chmurze i sesja Remote Control offline leżą poza trybem, bo ta maszyna nie ma transkryptów tych sesji.
