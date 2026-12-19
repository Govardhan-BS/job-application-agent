from jobkit.search_profile import (
    FIELDS, JOB_TYPES, load_search_profile, parse_numbers, run_setup, split_words,
)


def fake_input(*answers):
    """Stands in for input(): returns the answers in order."""
    answers = iter(answers)
    return lambda prompt="": next(answers)


def test_parse_numbers():
    assert parse_numbers("1, 3", JOB_TYPES) == ["Internship", "Full-time"]
    assert parse_numbers("2,2", JOB_TYPES) == ["Part-time"]
    assert parse_numbers("4", JOB_TYPES) is None
    assert parse_numbers("one", JOB_TYPES) is None


def test_split_words():
    assert split_words(" python, react ,,") == ["python", "react"]


def test_first_run_saves_answers(tmp_path):
    path = tmp_path / "search_profile.yaml"
    answers = fake_input(
        "9", "1,2",               # job type: 9 is rejected, then asked again
        "1, 4, 8", "Game dev",    # fields, with Other -> typed in
        "",                       # location: keep Melbourne VIC
        "n",                      # remote
        "python, react", "senior",
        "1",                      # posted within 24h
        "99", "10",               # max jobs: 99 is rejected
    )
    profile = run_setup(path, answers)
    assert profile == {
        "job_types": ["Internship", "Part-time"],
        "fields": ["Software Engineering", FIELDS[3], "Game dev"],
        "location": "Melbourne VIC",
        "remote_ok": False,
        "include_keywords": ["python", "react"],
        "exclude_keywords": ["senior"],
        "posted_within": "24h",
        "max_jobs_per_site": 10,
    }
    assert load_search_profile(path) == profile  # saved and read back unchanged


def test_second_run_keeps_answers_on_enter(tmp_path):
    path = tmp_path / "search_profile.yaml"
    first = run_setup(path, fake_input("3", "2", "Sydney NSW", "y", "ml", "", "3", ""))
    second = run_setup(path, fake_input("", "", "", "", "-", "", "", ""))  # '-' clears keywords
    assert second == {**first, "include_keywords": []}


def test_bad_hand_edits_fall_back_to_defaults(tmp_path):
    path = tmp_path / "search_profile.yaml"
    path.write_text("job_types: Internship\nlocation: Perth\n", encoding="utf-8")
    profile = load_search_profile(path)
    assert profile["job_types"] == []  # a string, not a list: ignored
    assert profile["location"] == "Perth"
