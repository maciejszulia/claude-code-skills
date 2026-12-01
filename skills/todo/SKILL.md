---
name: todo
description: Find what is still not done, propose a plan and ask the owner about every point before any work starts. Use when the owner says "/todo", "todo", "co nie zrobione", "co zostało", "co się nie udało", "wpisz do todo", at the start of a working day, and after a session that a limit or a pause stopped.
---

# todo

Cel: owner widzi 1 listę rzeczy niezrobionych i decyduje o każdym punkcie osobno. Agent zaczyna pracę dopiero po decyzji ownera.

Zlecenie ownera z 2026-11-30, 02:24: „skill todo najpierw sprawdza co nie zostalo zrobione a potem proponuje plan pyta sie mnie (QA) czy kazdy punkt wykonac.”

## Kroki

Wykonaj każdy krok w tej kolejności:

1. **Zbierz.** Sprawdź każde źródło; pamięć rozmowy nie jest źródłem.
   - `work_state_read`: każda otwarta pozycja każdej listy.
   - Bieżąca rozmowa: każde polecenie ownera, które nie ma dowodu wykonania.
   - SilverBullet: strony `handoffs/*open-items*.md` i `handoffs/*.md` z 7 końcowych dni oraz `czeka-na-ownera.md`.
   - Stan faktyczny: `gh pr list` w repozytoriach, których dotyczyła praca; `git status` każdego worktree z listy zadań; procesy w tle; narzędzie `ListAgents`.

   Wynik: lista punktów. Każdy punkt ma dowód, że jest niezrobiony: komendę z wynikiem albo `plik:linia`. Punkt bez dowodu dostaje znacznik „niesprawdzone”.
2. **Odsiej.** Punkt, który ma dowód wykonania, dostaje w work_state status `done` i wychodzi z listy.
3. **Zapisz.** 1 punkt to 1 pozycja w work_state (`work_state_write`). Pola: `task`, `status` = `todo`, `why` (powód: przerwane limitem, błąd, czeka na ownera albo niezaczęte), `next` (pierwszy krok), `cost` (tokeny albo minuty), `class` (A, B albo C).
4. **Zaproponuj plan.** Kolejność punktów: najpierw punkt, który odblokowuje inne; potem punkt, który czeka najdłużej; potem punkt o najmniejszym koszcie. Każdy punkt planu zajmuje 1 linię: co, pierwszy krok, koszt, ryzyko. Plan ma co najwyżej 12 punktów; pozostałe punkty połącz w grupy.
5. **Zapytaj o każdy punkt.** Reguła ownera 2026-12-01: Q&A ma tyle pytań, ile numerów ma plan. 1 numer planu to 1 pytanie jednokrotnego wyboru narzędziem AskUserQuestion.
   - Agentowi NIE WOLNO połączyć 2 punktów w 1 pytaniu.
   - Nagłówek pytania to numer punktu. Tekst pytania ma na początku numer pytania i liczbę pytań, np. „pytanie 5 z 12”.
   - Pytanie ma 3 opcje: „Wykonaj”, „Później”, „Usuń”. Pytanie o punkt, który wymaga wyboru drogi, ma od 2 do 3 włącznie opcji z drogami oraz opcję „Później”.
   - Opis opcji podaje koszt i moment startu. Jeżeli punkt wymaga subagenta, to opis podaje model i liczbę agentów.
   - Pierwsze pytanie podaje stan okna 5 h i okna 7 d z pliku `~/.claude/rate_limits.json`.
   - 1 wywołanie narzędzia zawiera co najwyżej 4 pytania. Gdy owner odpowie na wywołanie, zadaj co najwyżej 4 następne pytania w następnym wywołaniu.
   - Przed krokiem 6 policz zadane pytania. Liczba pytań MUSI być równa liczbie numerów planu.
   - Dla punktu klasy C wybór opcji „Wykonaj” albo drogi jest jawnym „tak” ownera tylko dla czynności, którą opisuje opcja.
6. **Zapisz decyzje.** Punkt z odpowiedzią „Wykonaj” albo z wybraną drogą dostaje status `doing`. Punkt z odpowiedzią „Później” zostaje `todo`. Punkt z odpowiedzią „Usuń” dostaje `dropped`. Dopisz pole `decided` z datą i godziną z `date`.
7. **Wykonaj.** Wykonuj tylko punkty ze statusem `doing`, w kolejności planu. Po każdym punkcie zapisz dowód i status `done`.
8. **Zaraportuj.** Tabela: punkt, decyzja ownera, stan, dowód. Podaj nazwę listy w work_state i link do każdego zapisanego pliku.

## Granice

- Krok 1–6 tylko czyta i zapisuje listę. Praca nad punktem zaczyna się w kroku 7.
- Punkt bez odpowiedzi ownera zostaje `todo`.
- Obowiązują reguły ownera o flocie, o budżecie planu (`/home/ms/AGENTS.md`, sekcja „Budżet”) i o klasach decyzji.
- Tekst dla ownera pisz w Polszczyźnie Kontrolowanej.
