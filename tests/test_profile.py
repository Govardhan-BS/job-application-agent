import pytest
import yaml

from jobkit.profile import EXAMPLE_PATH, load_profile


def test_example_profile_is_valid():
    profile = load_profile(EXAMPLE_PATH)
    assert profile["name"]
    assert "Python" in profile["skills"]["languages"]


def write_profile(tmp_path, data):
    path = tmp_path / "profile.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_missing_fields_are_all_reported(tmp_path):
    data = yaml.safe_load(EXAMPLE_PATH.read_text(encoding="utf-8"))
    del data["email"]
    data["projects"] = []
    with pytest.raises(ValueError) as error:
        load_profile(write_profile(tmp_path, data))
    assert "'email' is missing" in str(error.value)
    assert "'projects' needs at least one entry" in str(error.value)


def test_skills_must_be_grouped_lists(tmp_path):
    data = yaml.safe_load(EXAMPLE_PATH.read_text(encoding="utf-8"))
    data["skills"] = {"languages": "Python"}
    with pytest.raises(ValueError, match="skills.languages should be a list"):
        load_profile(write_profile(tmp_path, data))


def test_missing_file_says_how_to_fix(tmp_path):
    with pytest.raises(FileNotFoundError, match="profile.example.yaml"):
        load_profile(tmp_path / "profile.yaml")
