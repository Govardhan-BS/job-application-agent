"""Job tracker: SQLite (data/jobs.db) as the store, Excel (outputs/job_tracker.xlsx) to read
and edit.

- Re-running a search only ADDS new jobs; your status, dates and notes are never replaced.
- You may edit Status, Date applied and Notes in Excel. Before each export those edits are
  read back, so nothing you typed is lost. Only cells changed since the last export count,
  so an old spreadsheet can't undo a newer change (like `jobkit apply` marking Applied).
"""

import datetime
import logging
import sqlite3
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation

from jobkit.config import DATA_DIR, OUTPUTS_DIR

log = logging.getLogger(__name__)

DB_PATH = DATA_DIR / "jobs.db"
XLSX_PATH = OUTPUTS_DIR / "job_tracker.xlsx"
STATUSES = ("New", "Docs prepared", "Ready to apply", "Applied", "Interview", "Rejected",
            "Offer", "Skipped")

# Excel header -> database column, in sheet order.
COLUMNS = (("ID", "id"), ("Date found", "date_found"), ("Source", "source"), ("Title", "title"),
           ("Company", "company"), ("Location", "location"), ("Type", "job_type"),
           ("Field", "field"), ("Match score", "match_score"), ("Job link", "url"),
           ("Careers page", "careers_page"), ("Easy Apply", "easy_apply"), ("Status", "status"),
           ("Date applied", "date_applied"), ("Docs folder", "docs_folder"), ("Notes", "notes"))
EDITABLE_IN_EXCEL = ("status", "date_applied", "notes")
UPDATABLE = {"status", "date_applied", "notes", "docs_folder", "careers_page", "match_score",
             "missing_skills"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key TEXT UNIQUE NOT NULL,          -- company | title | location, for de-duplication
    date_found TEXT, source TEXT, title TEXT, company TEXT, location TEXT, job_type TEXT,
    field TEXT, posted TEXT, salary TEXT, description TEXT, url TEXT,
    easy_apply INTEGER DEFAULT 0, match_score INTEGER, missing_skills TEXT DEFAULT '',
    careers_page TEXT DEFAULT '', status TEXT DEFAULT 'New', date_applied TEXT DEFAULT '',
    docs_folder TEXT DEFAULT '', notes TEXT DEFAULT '',
    xl_status TEXT, xl_date_applied TEXT, xl_notes TEXT  -- values at the last Excel export
)"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    return conn


def today() -> str:
    return datetime.date.today().isoformat()


def known_keys(conn) -> set[str]:
    return {row[0] for row in conn.execute("SELECT job_key FROM jobs")}


def add_jobs(conn, jobs, scores: dict | None = None) -> int:
    """Insert jobs not seen before; returns how many were new. Existing rows are untouched.
    scores: {job.key: (score, missing_skills)}"""
    scores = scores or {}
    new = 0
    for job in jobs:
        score, missing = scores.get(job.key, (None, []))
        cursor = conn.execute(
            """INSERT OR IGNORE INTO jobs (job_key, date_found, source, title, company, location,
               job_type, field, posted, salary, description, url, easy_apply, match_score,
               missing_skills) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (job.key, today(), job.source, job.title, job.company, job.location, job.job_type,
             job.field, job.posted, job.salary, job.description, job.url, int(job.easy_apply),
             score, ", ".join(missing)))
        new += cursor.rowcount
    conn.commit()
    return new


def get_jobs(conn, min_score: int | None = None, statuses=None) -> list[sqlite3.Row]:
    """Jobs, best match first (unscored last)."""
    sql, args = "SELECT * FROM jobs WHERE 1=1", []
    if min_score is not None:
        sql += " AND match_score >= ?"
        args.append(min_score)
    if statuses:
        sql += f" AND status IN ({','.join('?' * len(statuses))})"
        args += list(statuses)
    return conn.execute(sql + " ORDER BY match_score IS NULL, match_score DESC, id", args).fetchall()


def get_job(conn, job_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()


def update(conn, job_id: int, **fields) -> None:
    unknown = set(fields) - UPDATABLE
    if unknown:
        raise ValueError(f"Can't update {', '.join(unknown)}")
    if "status" in fields and fields["status"] not in STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(STATUSES)}")
    if fields:
        assignments = ", ".join(f"{name} = ?" for name in fields)
        conn.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", (*fields.values(), job_id))
        conn.commit()


def applied_today(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'Applied' AND date_applied = ?",
                        (today(),)).fetchone()[0]


def _cell_text(value) -> str:
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.strftime("%Y-%m-%d")
    return "" if value is None else str(value).strip()


def sync_from_excel(conn, path: Path = XLSX_PATH) -> int:
    """Copy Status / Date applied / Notes you edited in Excel into the database."""
    if not path.is_file():
        return 0
    sheet = load_workbook(path).active
    rows = sheet.iter_rows(values_only=True)
    headers = {name: i for i, name in enumerate(next(rows, ()))}
    names = {db: excel for excel, db in COLUMNS}
    changed = 0
    for row in rows:
        job = get_job(conn, row[headers["ID"]]) if "ID" in headers and row[headers["ID"]] else None
        if not job:
            continue
        edits = {}
        for field in EDITABLE_IN_EXCEL:
            if names[field] not in headers:
                continue
            value = _cell_text(row[headers[names[field]]])
            if value != (job[f"xl_{field}"] or "") and value != (job[field] or ""):
                if field == "status" and value not in STATUSES:
                    log.warning("Ignored unknown status %r for job %s", value, job["id"])
                    continue
                edits[field] = value
        if edits:
            update(conn, job["id"], **edits)
            changed += 1
    return changed


def export_excel(conn, path: Path = XLSX_PATH) -> Path:
    """Write the tracker spreadsheet, after keeping any edits made in the old one."""
    sync_from_excel(conn, path)
    jobs = get_jobs(conn)
    book = Workbook()
    sheet = book.active
    sheet.title = "Jobs"
    sheet.append([excel for excel, _ in COLUMNS])
    for job in jobs:
        sheet.append(["Yes" if db == "easy_apply" and job[db] else
                      ("" if db == "easy_apply" else job[db]) for _, db in COLUMNS])

    for cell in sheet[1]:
        cell.font = Font(bold=True)
    links = [i for i, (excel, _) in enumerate(COLUMNS, 1) if excel in ("Job link", "Careers page")]
    for row in sheet.iter_rows(min_row=2):
        for i in links:
            cell = row[i - 1]
            if str(cell.value).startswith("http"):
                cell.hyperlink, cell.style = cell.value, "Hyperlink"
    widths = {"Title": 40, "Company": 25, "Location": 22, "Job link": 30, "Careers page": 30,
              "Notes": 40, "Docs folder": 30, "Status": 15}
    for i, (excel, _) in enumerate(COLUMNS, 1):
        sheet.column_dimensions[sheet.cell(1, i).column_letter].width = widths.get(excel, 12)
    status_col = sheet.cell(1, [e for e, _ in COLUMNS].index("Status") + 1).column_letter
    dropdown = DataValidation(type="list", formula1=f'"{",".join(STATUSES)}"', allow_blank=True)
    sheet.add_data_validation(dropdown)
    dropdown.add(f"{status_col}2:{status_col}{max(2, len(jobs) + 1)}")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        book.save(path)
    except PermissionError:
        raise RuntimeError(f"Can't write {path.name}: close it in Excel and try again.") from None
    conn.execute("UPDATE jobs SET xl_status = status, xl_date_applied = date_applied, "
                 "xl_notes = notes")
    conn.commit()
    return path
