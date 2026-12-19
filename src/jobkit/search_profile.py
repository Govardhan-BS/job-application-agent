"""Ask what jobs to search for, and save the answers to data/search_profile.yaml.

Run it with: python -m jobkit.search_profile
Your last answers become the defaults, so pressing Enter keeps them.
"""

from pathlib import Path

import yaml

from jobkit.config import DATA_DIR

SEARCH_PROFILE_PATH = DATA_DIR / "search_profile.yaml"

JOB_TYPES = ("Internship", "Part-time", "Full-time")
FIELDS = ("Software Engineering", "AI/ML", "Web/Full-stack", "3D/Graphics (Three.js, Blender)",
          "Cloud/DevOps", "Data", "Cybersecurity", "Other")
POSTED_WITHIN = {"24h": "Last 24 hours", "7d": "Last 7 days", "30d": "Last 30 days"}

DEFAULTS = {
    "job_types": [],
    "fields": [],
    "location": "Melbourne VIC",
    "remote_ok": True,
    "include_keywords": [],
    "exclude_keywords": [],
    "posted_within": "7d",
    "max_jobs_per_site": 25,
}


def load_search_profile(path: Path = SEARCH_PROFILE_PATH) -> dict:
    """Saved answers merged over DEFAULTS. Values of the wrong type (bad hand edits) are ignored."""
    saved = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None
    if not isinstance(saved, dict):
        saved = {}
    valid = {k: v for k, v in saved.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])}
    return {**DEFAULTS, **valid}


def save_search_profile(profile: dict, path: Path = SEARCH_PROFILE_PATH) -> None:
    header = "# Job search preferences. Re-run: python -m jobkit.search_profile\n"
    path.write_text(header + yaml.safe_dump(profile, sort_keys=False), encoding="utf-8")


def parse_numbers(answer: str, options: tuple) -> list[str] | None:
    """'1, 3' -> [options[0], options[2]]. None if anything is not a valid number."""
    picks = []
    for part in answer.replace(" ", "").split(","):
        if not part.isdigit() or not 1 <= int(part) <= len(options):
            return None
        if options[int(part) - 1] not in picks:
            picks.append(options[int(part) - 1])
    return picks


def split_words(answer: str) -> list[str]:
    """'python, react ,' -> ['python', 'react']"""
    return [word.strip() for word in answer.split(",") if word.strip()]


def ask_multi(question: str, options: tuple, default: list, ask=input) -> list[str]:
    print(f"\n{question} (numbers, e.g. 1,3)")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    hint = f" [Enter = {', '.join(default)}]" if default else ""
    while True:
        answer = ask(f"Choose{hint}: ").strip()
        if not answer and default:
            return default
        picks = parse_numbers(answer, options)
        if picks:
            return picks
        print(f"  Please type numbers from 1 to {len(options)}, separated by commas.")


def ask_text(question: str, default: str, ask=input) -> str:
    return ask(f"\n{question} [Enter = {default}]: ").strip() or default


def ask_yes_no(question: str, default: bool, ask=input) -> bool:
    while True:
        answer = ask(f"\n{question} (y/n) [Enter = {'y' if default else 'n'}]: ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes", "n", "no"):
            return answer.startswith("y")
        print("  Please type y or n.")


def ask_words(question: str, default: list, ask=input) -> list[str]:
    hint = f"Enter = {', '.join(default)}; - = none" if default else "Enter = none"
    answer = ask(f"\n{question}, comma-separated [{hint}]: ").strip()
    if answer == "-":
        return []
    return split_words(answer) if answer else default


def run_setup(path: Path = SEARCH_PROFILE_PATH, ask=input) -> dict:
    """Ask every question, save the answers to path and return them."""
    old = load_search_profile(path)
    profile = dict(old)

    profile["job_types"] = ask_multi("1. Job type", JOB_TYPES, old["job_types"], ask)

    # Fields typed in earlier under "Other" aren't in FIELDS, so they can't be pre-selected:
    # keep them as the Enter default instead.
    fields = ask_multi("2. Field", FIELDS, old["fields"], ask)
    if "Other" in fields:
        own = []
        while not own:
            own = split_words(ask("Type your own field(s), comma-separated: "))
        fields = [f for f in fields if f != "Other"] + own
    profile["fields"] = fields

    profile["location"] = ask_text("3. Location", old["location"], ask)
    profile["remote_ok"] = ask_yes_no("   Remote jobs OK?", old["remote_ok"], ask)

    profile["include_keywords"] = ask_words("4. Keywords to include", old["include_keywords"], ask)
    profile["exclude_keywords"] = ask_words("   Keywords to exclude", old["exclude_keywords"], ask)
    periods = tuple(POSTED_WITHIN)
    current = POSTED_WITHIN[old["posted_within"]] if old["posted_within"] in POSTED_WITHIN else None
    picked = ask_multi("   Posted within (pick one)", tuple(POSTED_WITHIN.values()),
                       [current] if current else [], ask)
    profile["posted_within"] = periods[tuple(POSTED_WITHIN.values()).index(picked[0])]

    while True:  # a cap keeps each run polite to the job sites
        answer = ask_text("5. Max jobs per site per run (1-50)", str(old["max_jobs_per_site"]), ask)
        if answer.isdigit() and 1 <= int(answer) <= 50:
            profile["max_jobs_per_site"] = int(answer)
            break
        print("  Please type a number from 1 to 50.")

    save_search_profile(profile, path)
    return profile


if __name__ == "__main__":
    try:
        result = run_setup()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nCancelled. Nothing was saved.")
    print(f"\nSaved to {SEARCH_PROFILE_PATH}:")
    print(yaml.safe_dump(result, sort_keys=False))
