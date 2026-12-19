"""A visible browser with a saved profile, for job sites you log in to yourself.

Safety design:
- You log in by hand. This code never asks for, stores or types a password; it only opens pages.
- The browser keeps its own cookies in data/browser_profile/ (gitignored), like any browser,
  so you stay logged in on later runs. Delete that folder to log out everywhere.
- CAPTCHAs and "are you human" checks are never bypassed: wait_for_human() pauses for you.

Run it with: python -m jobkit.browser            (all sites)
             python -m jobkit.browser linkedin   (one site)
"""

import re
import sys

from jobkit.config import DATA_DIR

PROFILE_DIR = DATA_DIR / "browser_profile"

# Where you log in. SEEK blocks direct links to its login page, so you click "Sign in" there.
SITES = {
    "seek": ("https://www.seek.com.au/", "click 'Sign in' at the top right"),
    "indeed": ("https://secure.indeed.com/auth", "sign in on this page"),
    "linkedin": ("https://www.linkedin.com/login", "sign in on this page"),
}

# Signs that a site wants a human check. Only what a person sees (URL, title, visible text)
# is checked: normal pages carry hidden CAPTCHA scripts in their HTML too.
BLOCKED_URL = (r"captcha", r"challenges\.cloudflare\.com", r"/checkpoint/", r"/challenge")
BLOCKED_TITLE = (r"captcha", r"just a moment", r"attention required", r"security check",
                 r"^blocked\b")
BLOCKED_TEXT = (r"verify (that )?you('re| are) (a )?human", r"unusual (activity|traffic)",
                r"complete the security check", r"are you a robot")


def looks_blocked(url: str, title: str, text: str) -> bool:
    """True if the page looks like a CAPTCHA, a bot check or a block page."""
    checks = ((BLOCKED_URL, url), (BLOCKED_TITLE, title), (BLOCKED_TEXT, text))
    return any(re.search(sign, value, re.IGNORECASE) for signs, value in checks for sign in signs)


def open_browser(playwright):
    """Start the visible browser with the saved profile. Close it with .close()."""
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    return playwright.chromium.launch_persistent_context(
        PROFILE_DIR, headless=False, viewport=None,  # viewport=None: use the real window size
    )


def wait_for_human(page, ask=input) -> bool:
    """If the page wants a human check, pause until you've dealt with it in the window.

    Returns True if the page is fine (now or after your help), False if you chose to stop.
    """
    while looks_blocked(page.url, page.title(), page.inner_text("body")):
        answer = ask(
            "\nThe site is asking for a human check (CAPTCHA or similar).\n"
            "Solve it in the browser window yourself, then press Enter. Type q to stop: "
        )
        if answer.strip().lower() == "q":
            return False
    return True


def login(context, site_names, ask=input) -> list[str]:
    """Open each site's login page and wait while you log in. Returns the sites you finished."""
    done = []
    for name in site_names:
        url, how = SITES[name]
        page = context.new_page()
        page.goto(url)
        answer = ask(
            f"\n{name.upper()}: in the browser window, {how}.\n"
            "Press Enter when you're logged in, or type s to skip: "
        )
        if answer.strip().lower() != "s":
            done.append(name)
        page.close()
    return done


if __name__ == "__main__":
    names = [n.lower() for n in sys.argv[1:]] or list(SITES)
    unknown = [n for n in names if n not in SITES]
    if unknown:
        raise SystemExit(f"Unknown site: {', '.join(unknown)}. Choose from: {', '.join(SITES)}")

    from playwright.sync_api import sync_playwright  # imported here: only this command needs it

    print("Opening a browser window. Log in yourself; jobkit never sees your password.")
    try:
        with sync_playwright() as playwright:
            browser = open_browser(playwright)
            done = login(browser, names)
            browser.close()  # closing saves the session to data/browser_profile/
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.")
    print(f"\nSession saved for: {', '.join(done) or 'none'}. Later runs reuse it.")
