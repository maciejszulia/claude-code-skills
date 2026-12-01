#!/usr/bin/env bash
# Blocks Claude Code Bash/Read/Grep/Glob access to known secret paths until owner approval.
# Restored 2026-08-21 from ms-ai-workflow e584e9c (audit F1); added: .passwords (incident 18.08),
# ~/.ssh/id_*, *.pem.
# ponytail: sufit — łapiemy tylko jawne wskazanie sekretu w tool_input. Grep po wzorcu
# (np. "API_KEY" w całym repo) nadal może wypisać treść .env; hooki nie umieją redagować
# wyniku. Upgrade path: sekrety poza drzewo repo albo PostToolUse-filtr, gdy zacznie boleć.
python3 -c '
import fnmatch
import json
import re
import sys

try:
    event = json.load(sys.stdin)
except (json.JSONDecodeError, OSError):
    sys.exit(0)

if event.get("tool_name") not in {"Bash", "Read", "Grep", "Glob"}:
    sys.exit(0)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)

text = "\n".join(strings(event.get("tool_input", {})))
text = re.sub(r"[\042\047\\]", "", text)  # quotes and backslashes do not change the path the shell opens
secret_path = re.search(r"(?:~|\$\{?HOME\}?|/home/[^/]+)?(?:^|[/\s=])\.secrets(?:/|(?=[\s;&|)]|$))", text)
# .env.example / .sample / .template / .dist to szablony bez sekretow — przepuszczamy.
# 2026-09-01 (Z-2026.08.30-10): usunięta gałąź ogólna `cokolwiek.env` — każda nazwa kończąca
# się na .env (np. w komunikacie commita albo wzorcu seda) blokowała całą komendę. Zostaje
# forma kropkowa .env/.env.* oraz jawna lista znanych plików sekretów spoza tej formy.
env_file = re.search(r"(?i)(?:^|[/\\\s\047\042=*])(?:\.env(?!\.(?:example|sample|template|dist)\b)(?:\.[A-Za-z0-9_.-]+)?|(?:example|example-da)\.env)(?![A-Za-z0-9_.-])", text)
auth_file = re.search(r"(?i)(?:^|[/\\\s\047\042=])auth\.json(?![A-Za-z0-9_.-])", text)
passwords_file = re.search(r"(?:~|\$\{?HOME\}?|/home/[^/]+)?(?:^|[/\s=])\.passwords(?![A-Za-z0-9_.-])", text)
ssh_key = re.search(r"\.ssh/id_\w+(?![\w.])", text)  # .pub przepuszczamy, klucz prywatny nie
pem_file = re.search(r"(?i)[A-Za-z0-9_.*?-]+\.pem(?![A-Za-z0-9_.-])", text)
other_file = re.search(r"(?:^|[/\s=])token\.txt(?![A-Za-z0-9_.-])|/proc/[^/\s]+/environ\b|\.config/gh/hosts\.yml\b", text)
# A glob that starts with 2 literal characters and matches a secret name (~/.pass*, .e[n]v, id_*).
# ponytail: .* and .[p]asswords pass (too many false positives); upgrade path: expand the glob against the disk.
NAMES = (".passwords", ".secrets", ".env", "auth.json", "token.txt", "id_rsa", "id_ecdsa", "id_ed25519")
globbed = any(fnmatch.fnmatchcase(n, part) for part in re.split(r"[\s/;&|<>()=]+", text)
              if re.search(r"[*?[]", part) and not re.search(r"[*?[]", part[:2]) for n in NAMES)

if secret_path or env_file or auth_file or passwords_file or ssh_key or pem_file or other_file or globbed:
    print("sekret — wymagana zgoda właściciela", file=sys.stderr)
    sys.exit(2)
'
