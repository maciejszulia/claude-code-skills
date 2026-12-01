---
name: session-report
description: Napisz raport z sesji jako strone HTML z klikalnymi linkami do kazdego zrodla, otworz go w Chromium i podaj ownerowi sciezke. Use when the owner says "raport", "co zrobiles", "pokaz raport", "raport w chromium", or at the end of a session that changed files.
---

# Raport sesji z linkami

Cel: owner czyta raport i jednym klikiem otwiera kazde zrodlo. Raport bez linkow jest slepy: owner widzi liczbe i nie moze sprawdzic, skad pochodzi.

## Zasada nadrzedna

Kazda sciezka pliku i kazdy adres w raporcie MUSI byc linkiem. Sciezka lokalna idzie jako `file://` + sciezka bezwzgledna. Adres zdalny idzie jako pelny URL.

## Kroki

Wykonaj kazdy krok w tej kolejnosci:

1. Zbierz dane. Uruchom `date '+%Y-%m-%d %H:%M'`. Zapisz wynik jako godzine raportu.
2. Ustal model i effort: `echo "$ANTHROPIC_MODEL"` i `echo "$CLAUDE_EFFORT"`. Nie zgaduj.
3. Zbierz commity: `git log --oneline --since='<data i godzina startu sesji>'` w kazdym repo, ktore zmieniles.
4. Zbierz pliki: `git diff --stat <commit-startu>..HEAD` i lista nowych plikow poza repo (`~/sciagi`, `~/.claude`, `~/.local/share/silverbullet`).
5. Policz liczby skryptem, nie w pamieci. Kazda liczba w raporcie MUSI miec zrodlo: plik z linia, wynik polecenia albo commit.
6. Napisz strone HTML w `~/sciagi/html/raport-sesji-RRRR-MM-DD.html`. Uzyj stylu z istniejacego raportu: `~/sciagi/html/raport-sesji-2026-11-28.html`.
7. Kazda sekcja MUSI konczyc sie tabela zrodel z linkami `file://` do plikow, ktore podaja liczby.
8. Otworz raport: `(setsid chromium --app="file://<sciezka>" --new-window >/dev/null 2>&1 &)`.
9. Podaj ownerowi sciezke do pliku i liczbe sekcji.

## Struktura raportu

Raport MUSI zawierac te sekcje, w tej kolejnosci:

1. **Statystyki na gorze.** 4 kafle: commity, pliki, glowne liczby, bledy.
2. **Co zmienione.** Tabela: zmiana, skad polecenie, stan.
3. **Commity.** Tabela: hash, co zmienia.
4. **Dane.** Tabele z liczbami i wskazaniem pliku zrodlowego.
5. **Wnioski.** Co z danych wynika, z liczba i przyrostem.
6. **Narzedzia.** Tabela: plik, co robi, wynik testu.
7. **Problemy.** KAZDY problem, bez filtra. Takze wlasne bledy, takze problemy nierozwiazane.
8. **Czego nie zrobiono.** Lista z powodem.
9. **Linki.** Tabela: co, link.

## Zakazy

- NIE WOLNO podac liczby bez zrodla. Liczba bez zrodla jest zmysleniem.
- NIE WOLNO pomijac problemow. Sekcja „Problemy" zawiera kazdy problem, takze wlasny blad i takze problem, ktorego nie rozwiazales.
- NIE WOLNO pisac „wszystko dziala", gdy czesc krokuf sie nie udala. Napisz wprost, co nie dziala.
- NIE WOLNO uzywac emoji.

## Podpis

Ostatnia sekcja raportu MUSI zawierac podpis w postaci: `<model>, effort <poziom>, RRRR-MM-DD GG:MM`. Zasada: reguła ownera z 2026-11-28.

## Sprawdzian

Uruchom `python3 -I scripts/test_session_report.py`. Skrypt sprawdza, czy strona ma co najmniej 8 sekcji, czy kazda tabela zrodel ma link, i czy podpis istnieje.
