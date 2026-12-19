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


def test_setup_logging_writes_to_logs_folder(tmp_path, monkeypatch):
    import logging
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    log_file = config.setup_logging()
    logging.getLogger("jobkit.test").info("hello log")
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert log_file == tmp_path / "logs" / "jobkit.log"
    assert "hello log" in log_file.read_text(encoding="utf-8")
    logging.getLogger().handlers.clear()  # don't keep the temp file open for other tests
