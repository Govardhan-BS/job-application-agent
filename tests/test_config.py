import pytest

from jobkit import config


def test_project_folders_exist():
    for folder in (config.DATA_DIR, config.TEMPLATES_DIR, config.OUTPUTS_DIR):
        assert folder.is_dir()


def test_api_key_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", " test-key ")
    assert config.get_api_key() == "test-key"


def test_blank_api_key_gives_helpful_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(RuntimeError, match=".env.example"):
        config.get_api_key()
