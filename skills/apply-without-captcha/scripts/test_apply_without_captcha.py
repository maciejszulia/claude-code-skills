#!/usr/bin/env python3
"""Self-check for the apply-without-captcha skill.

Run: python3 -I scripts/test_apply_without_captcha.py
Exit 0 means all assertions hold.
"""
import re
import sys

# Protection markers seen on real application forms (lower case).
PROTECTED = [
    r"cloudflare", r"turnstile", r"recaptcha", r"hcaptcha",
    r"captcha", r"challenge-platform", r"cf-chl", r"cf-turnstile",
]
# Sign-up / login walls, a separate kind of protection.
ACCOUNT_WALL = [r"sign in to apply", r"zaloguj się", r"utwórz konto", r"create an account", r"register to apply"]


def classify(page_text):
    """Return ('protected', reason) | ('account', reason) | ('free', None)."""
    low = (page_text or "").lower()
    for pat in PROTECTED:
        if re.search(pat, low):
            return "protected", pat
    for pat in ACCOUNT_WALL:
        if re.search(pat, low):
            return "account", pat
    return "free", None


def route(page_text):
    """Where the offer goes: 'send' for the agent, 'owner' for the owner's sheet.

    Fail closed: an empty or unknown page goes to the owner, never to an automatic send.
    """
    if not (page_text or "").strip():
        return "owner"
    kind, _ = classify(page_text)
    return "send" if kind == "free" else "owner"


def test():
    cases = [
        ("<div class='cf-turnstile'></div>", "protected", "owner"),
        ("Please complete the reCAPTCHA", "protected", "owner"),
        ("Cloudflare is checking your browser", "protected", "owner"),
        ("Sign in to apply for this job", "account", "owner"),
        ("Zaloguj się, aby aplikować", "account", "owner"),
        ("Greenhouse application form with name and CV upload", "free", "send"),
        ("Teamtailor: submit your application", "free", "send"),
        ("Traffit public form", "free", "send"),
    ]
    for text, want_kind, want_route in cases:
        got_kind, _ = classify(text)
        got_route = route(text)
        assert got_kind == want_kind, f"{text!r}: kind {got_kind} != {want_kind}"
        assert got_route == want_route, f"{text!r}: route {got_route} != {want_route}"
    # Fail closed: a page with no text must go to the owner, never to an automatic send.
    assert route("") == "owner", "empty page must fail closed to the owner"
    assert route("   ") == "owner", "blank page must fail closed to the owner"
    print("self-test OK: 7 cases")


if __name__ == "__main__":
    test()
    sys.exit(0)
