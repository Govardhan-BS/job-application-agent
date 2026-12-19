from jobkit.matcher import match, profile_skills
from jobkit.profile import EXAMPLE_PATH, load_profile

PROFILE = {
    "skills": {"languages": ["Python", "Postgres"], "tools": ["git"]},
    "projects": [{"tech": ["Flask"], "bullets": ["Deployed with Docker."]}],
    "experience": [{"bullets": ["Wrote SQL reports."]}],
}


def test_profile_skills_come_from_lists_tech_and_bullets():
    have = profile_skills(PROFILE)
    assert {"python", "postgresql", "git", "flask", "docker", "sql"} <= have


def test_score_and_missing_skills():
    score, missing = match(["Python", "PostgreSQL", "AWS", "React"], PROFILE)
    assert score == 50
    assert missing == ["AWS", "React"]


def test_full_and_zero_match():
    assert match(["Python", "Git"], PROFILE) == (100, [])
    assert match(["Kotlin"], PROFILE) == (0, ["Kotlin"])


def test_no_known_skills_gives_no_score():
    assert match([], PROFILE) == (None, [])


def test_example_profile_works():
    score, missing = match(["Python", "Kubernetes"], load_profile(EXAMPLE_PATH))
    assert (score, missing) == (50, ["Kubernetes"])
