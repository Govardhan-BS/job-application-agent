import pytest
from openpyxl import load_workbook

from jobkit import tracker
from jobkit.scrapers import Job


def make_job(title="Junior Dev", company="Acme", **extra):
    return Job(title, company, "Melbourne VIC", url=f"https://jobs.example/{title}",
               source="SEEK", **extra)


@pytest.fixture
def conn(tmp_path):
    connection = tracker.connect(tmp_path / "jobs.db")
    yield connection
    connection.close()


def test_add_jobs_only_adds_new_ones_and_keeps_my_edits(conn):
    first = make_job()
    assert tracker.add_jobs(conn, [first], {first.key: (80, ["AWS"])}) == 1
    job_id = tracker.get_jobs(conn)[0]["id"]
    tracker.update(conn, job_id, status="Applied", notes="Called them")

    again = make_job(description="changed text")
    assert tracker.add_jobs(conn, [again, make_job(title="Data Analyst")]) == 1
    row = tracker.get_job(conn, job_id)
    assert (row["status"], row["notes"], row["match_score"]) == ("Applied", "Called them", 80)
    assert row["missing_skills"] == "AWS"
    assert tracker.known_keys(conn) == {make_job().key, make_job(title="Data Analyst").key}


def test_jobs_are_sorted_and_filtered(conn):
    a, b, c = make_job("A"), make_job("B"), make_job("C")
    tracker.add_jobs(conn, [a, b, c], {a.key: (40, []), b.key: (90, [])})  # C has no score
    assert [j["title"] for j in tracker.get_jobs(conn)] == ["B", "A", "C"]
    assert [j["title"] for j in tracker.get_jobs(conn, min_score=50)] == ["B"]
    assert tracker.get_jobs(conn, statuses=["Skipped"]) == []


def test_update_rejects_bad_values(conn):
    tracker.add_jobs(conn, [make_job()])
    with pytest.raises(ValueError, match="Status must be one of"):
        tracker.update(conn, 1, status="Maybe")
    with pytest.raises(ValueError):
        tracker.update(conn, 1, title="Hacked")


def test_applied_today(conn):
    tracker.add_jobs(conn, [make_job("A"), make_job("B")])
    tracker.update(conn, 1, status="Applied", date_applied=tracker.today())
    tracker.update(conn, 2, status="Applied", date_applied="2020-01-01")
    assert tracker.applied_today(conn) == 1


def test_excel_export_columns_and_links(conn, tmp_path):
    tracker.add_jobs(conn, [make_job(easy_apply=True)])
    path = tracker.export_excel(conn, tmp_path / "t.xlsx")
    sheet = load_workbook(path).active
    headers = [c.value for c in sheet[1]]
    assert headers == ["ID", "Date found", "Source", "Title", "Company", "Location", "Type",
                       "Field", "Match score", "Job link", "Careers page", "Easy Apply",
                       "Status", "Date applied", "Docs folder", "Notes"]
    row = dict(zip(headers, [c.value for c in sheet[2]]))
    assert (row["Title"], row["Status"], row["Easy Apply"]) == ("Junior Dev", "New", "Yes")
    assert sheet.cell(2, headers.index("Job link") + 1).hyperlink.target == row["Job link"]


def edit_cell(path, header, value, row=2):
    book = load_workbook(path)
    sheet = book.active
    column = [c.value for c in sheet[1]].index(header) + 1
    sheet.cell(row, column).value = value
    book.save(path)


def test_my_excel_edits_survive_the_next_export(conn, tmp_path):
    path = tmp_path / "t.xlsx"
    tracker.add_jobs(conn, [make_job()])
    tracker.export_excel(conn, path)
    edit_cell(path, "Status", "Interview")
    edit_cell(path, "Notes", "Phone screen Monday")

    tracker.add_jobs(conn, [make_job(title="New job")])  # a later search run
    tracker.export_excel(conn, path)
    row = tracker.get_job(conn, 1)
    assert (row["status"], row["notes"]) == ("Interview", "Phone screen Monday")


def test_an_old_spreadsheet_does_not_undo_newer_changes(conn, tmp_path):
    path = tmp_path / "t.xlsx"
    tracker.add_jobs(conn, [make_job()])
    tracker.export_excel(conn, path)                      # Excel says "New"
    tracker.update(conn, 1, status="Applied")             # e.g. jobkit apply
    tracker.export_excel(conn, path)
    assert tracker.get_job(conn, 1)["status"] == "Applied"


def test_unknown_status_typed_in_excel_is_ignored(conn, tmp_path):
    path = tmp_path / "t.xlsx"
    tracker.add_jobs(conn, [make_job()])
    tracker.export_excel(conn, path)
    edit_cell(path, "Status", "Maybe later")
    tracker.export_excel(conn, path)
    assert tracker.get_job(conn, 1)["status"] == "New"


def test_open_spreadsheet_gives_a_clear_error(conn, tmp_path, monkeypatch):
    def locked(self, path):
        raise PermissionError
    monkeypatch.setattr("openpyxl.Workbook.save", locked)
    tracker.add_jobs(conn, [make_job()])
    with pytest.raises(RuntimeError, match="close it in Excel"):
        tracker.export_excel(conn, tmp_path / "t.xlsx")
