from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import jobkit
from jobkit import search_profile, tracker
from jobkit.scrapers import Job

APP = str(Path(jobkit.__file__).with_name("dashboard.py"))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(tracker, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(tracker, "XLSX_PATH", tmp_path / "job_tracker.xlsx")
    monkeypatch.setattr(search_profile, "SEARCH_PROFILE_PATH", tmp_path / "search_profile.yaml")
    return tmp_path


def test_empty_dashboard_explains_next_step(home):
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    assert "No jobs yet" in app.info[0].value


def test_jobs_table_and_status_update(home):
    conn = tracker.connect(tracker.DB_PATH)
    jobs = [Job("Data Analyst", "Acme", "Melbourne", "https://x/1", "SEEK"),
            Job("ML Intern", "Beta", "Melbourne", "https://x/2", "Indeed")]
    tracker.add_jobs(conn, jobs, {jobs[0].key: (90, []), jobs[1].key: (40, ["PyTorch"])})

    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    table = app.dataframe[0].value
    assert list(table["title"]) == ["Data Analyst", "ML Intern"]  # best match first

    app.slider[0].set_value(50).run(timeout=30)
    assert list(app.dataframe[0].value["title"]) == ["Data Analyst"]

    app.selectbox(key="status").set_value("Applied")
    app.text_area(key="notes").input("Emailed the recruiter")
    app.button(key="save").click()
    app.run(timeout=30)
    row = tracker.get_job(conn, 1)
    assert (row["status"], row["notes"], row["date_applied"]) == (
        "Applied", "Emailed the recruiter", tracker.today())
    assert tracker.XLSX_PATH.is_file()
    conn.close()
