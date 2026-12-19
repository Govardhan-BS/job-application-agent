"""Load and check the master profile (data/profile.yaml)."""

from pathlib import Path

import yaml

from jobkit.config import DATA_DIR

PROFILE_PATH = DATA_DIR / "profile.yaml"
EXAMPLE_PATH = DATA_DIR / "profile.example.yaml"

# Later steps rely on these, so a missing one should fail here, not halfway through a CV.
REQUIRED_TEXT = ("name", "email")
REQUIRED_SECTIONS = ("experience", "projects")  # lists of entries, each with bullets


def load_profile(path: Path = PROFILE_PATH) -> dict:
    """Read the profile YAML and return it as a dict, or raise ValueError saying what to fix."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"No profile at {path}. Copy {EXAMPLE_PATH.name} to profile.yaml in data/ and fill it in."
        )
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))  # safe_load: never runs code
    if not isinstance(profile, dict):
        raise ValueError(f"{path.name} should be a set of 'key: value' lines.")

    problems = [f"'{key}' is missing" for key in REQUIRED_TEXT if not profile.get(key)]

    skills = profile.get("skills")
    if not isinstance(skills, dict) or not skills:
        problems.append("'skills' should be groups of lists, e.g. languages: [Python, SQL]")
    else:
        problems += [f"skills.{group} should be a list" for group, items in skills.items()
                     if not isinstance(items, list)]

    for section in REQUIRED_SECTIONS:
        entries = profile.get(section)
        if not isinstance(entries, list) or not entries:
            problems.append(f"'{section}' needs at least one entry")
            continue
        for number, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict) or not isinstance(entry.get("bullets"), list):
                problems.append(f"{section} entry {number} needs a 'bullets' list")

    if problems:
        raise ValueError(f"Problems in {path.name}:\n  - " + "\n  - ".join(problems))
    return profile


# Check your profile: python -m jobkit.profile
if __name__ == "__main__":
    path = PROFILE_PATH if PROFILE_PATH.is_file() else EXAMPLE_PATH
    profile = load_profile(path)
    skill_count = sum(len(items) for items in profile["skills"].values())
    print(f"Loaded {path.name}: {profile['name']}")
    print(f"  skills: {skill_count}, experience: {len(profile['experience'])}, "
          f"projects: {len(profile['projects'])}")
