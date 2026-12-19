"""Compare a job's skills with your profile: a match score (0-100) and the skills you're missing."""

from jobkit.job_ad import find_skills


def profile_skills(profile: dict) -> set[str]:
    """Every skill your profile shows, lowercased: listed skills, project tech, and skills
    named in your bullet points (e.g. "Wrote a Python script")."""
    listed = [s for group in profile["skills"].values() for s in group]
    listed += [t for p in profile.get("projects", []) for t in p.get("tech", [])]
    bullets = [b for section in ("experience", "projects")
               for entry in profile.get(section, []) for b in entry.get("bullets", [])]
    # find_skills turns spellings like "Postgres" into the names job ads are matched with.
    canonical = find_skills("\n".join(map(str, listed + bullets)))
    return {s.lower() for s in canonical} | {str(s).lower() for s in listed}


def match(job_skills: list[str], profile: dict) -> tuple[int | None, list[str]]:
    """(score, missing skills). Score is the % of the job's skills you have.

    None when the ad names no skills we recognise: there's nothing to score, and 0 would
    wrongly read as "a bad match".
    """
    if not job_skills:
        return None, []
    have = profile_skills(profile)
    missing = [skill for skill in job_skills if skill.lower() not in have]
    return round(100 * (len(job_skills) - len(missing)) / len(job_skills)), missing
