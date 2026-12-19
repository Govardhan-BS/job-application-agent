"""The jobkit command, with the browser, job sites and Claude replaced by fakes."""

from contextlib import contextmanager

import pytest
import yaml

from jobkit import cli, profile, search_profile, tracker
from jobkit.scrapers import Job


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Point every file jobkit uses into tmp_path, with a profile and search preferences."""
    monkeypatch.setattr(tracker, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(tracker, "XLSX_PATH", tmp_path / "job_tracker.xlsx")
    monkeypatch.setattr(profile, "PROFILE_PATH", profile.EXAMPLE_PATH)
    prefs = tmp_path / "search_profile.yaml"
    prefs.write_text(yaml.safe_dump({**search_profile.DEFAULTS, "job_types": ["Full-time"],
                                     "fields": ["Data"]}), encoding="utf-8")
    monkeypatch.setattr(search_profile, "SEARCH_PROFILE_PATH", prefs)
    monkeypatch.setattr(cli, "setup_logging", lambda: tmp_path / "jobkit.log")

    @contextmanager
    def fake_browser():
        yield "browser"
    monkeypatch.setattr(cli, "browser_session", fake_browser)
    monkeypatch.setattr(cli, "find_careers_page", lambda company, text: "not found")
    return tmp_path


def site_jobs(name):
    """Two jobs per site; 'Shared role' is listed on every site."""
    return [Job("Shared role", "Acme", "Melbourne VIC", f"https://{name}/1", name,
                description="Python and SQL"),
            Job(f"{name} only", "Beta", "Melbourne VIC", f"https://{name}/2", name,
                description="Kubernetes")]


def test_find_adds_deduplicated_scored_jobs(home, monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "scrape_site",
                        lambda ctx, site, prefs, known, ask: calls.append(known) or site_jobs(site.SOURCE))
    assert cli.main(["find", "--sites", "seek", "indeed"]) == 0
    conn = tracker.connect(tracker.DB_PATH)
    jobs = {j["title"]: j for j in tracker.get_jobs(conn)}
    assert set(jobs) == {"Shared role", "SEEK only", "Indeed only"}   # shared one kept once
    assert jobs["Shared role"]["match_score"] == 100
    assert jobs["Indeed only"]["missing_skills"] == "Kubernetes"
    assert jobs["Shared role"]["careers_page"] == "not found"
    assert len(calls[1]) == 2  # second site already knows the first site's jobs
    assert tracker.XLSX_PATH.is_file()

    # A second run adds nothing new and keeps my status.
    tracker.update(conn, jobs["Shared role"]["id"], status="Interview")
    assert cli.main(["find", "--sites", "seek"]) == 0
    assert len(tracker.get_jobs(conn)) == 3
    assert tracker.get_job(conn, jobs["Shared role"]["id"])["status"] == "Interview"
    conn.close()


def test_find_without_setup_explains_what_to_do(home, monkeypatch, capsys):
    monkeypatch.setattr(search_profile, "SEARCH_PROFILE_PATH", home / "missing.yaml")
    assert cli.main(["find"]) == 1
    assert "Run: jobkit setup" in capsys.readouterr().err


def test_match_rescoring_and_tracker_listing(home, capsys):
    conn = tracker.connect(tracker.DB_PATH)
    tracker.add_jobs(conn, site_jobs("SEEK"))  # added without scores
    assert cli.main(["match"]) == 0
    assert cli.main(["tracker"]) == 0
    out = capsys.readouterr().out
    assert "100%" in out and "Shared role / Acme" in out and "job_tracker.xlsx" in out
    conn.close()


def test_docs_for_chosen_ids(home, monkeypatch):
    conn = tracker.connect(tracker.DB_PATH)
    tracker.add_jobs(conn, site_jobs("SEEK"))
    made = []

    def fake_generate(prof, job):
        made.append(job["title"])
        folder = home / "docs" / str(job["id"])
        folder.mkdir(parents=True)
        return folder
    monkeypatch.setattr(cli, "generate_documents", fake_generate)
    cli.cmd_docs(cli.build_parser().parse_args(["docs", "2"]), ask=lambda prompt: "y")
    assert made == ["SEEK only"]
    job = tracker.get_job(conn, 2)
    assert job["status"] == "Docs prepared" and job["docs_folder"].endswith("2")
    conn.close()


def test_run_prints_summary(home, monkeypatch, capsys):
    monkeypatch.setattr(cli, "scrape_site", lambda ctx, site, prefs, known, ask: site_jobs(site.SOURCE))
    monkeypatch.setattr(cli, "apply_to_jobs",
                        lambda conn, ctx, prof, prep, score, limit, ask: {"applied": 1, "skipped": 2})
    assert cli.main(["run", "--sites", "seek"]) == 0
    assert "Summary: found 2 | new 2 | prepared 0 | applied 1 | skipped 2" in capsys.readouterr().out


def test_unexpected_errors_point_to_the_log(home, monkeypatch, capsys):
    def crash(*args):
        raise KeyError("boom")
    monkeypatch.setattr(cli, "scrape_site", crash)
    assert cli.main(["find", "--sites", "seek"]) == 1
    assert "jobkit.log" in capsys.readouterr().err
