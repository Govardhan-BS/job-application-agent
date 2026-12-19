"""The jobkit command. Run `jobkit --help`, or `jobkit <command> --help`."""

import argparse
import logging
import sys
from contextlib import contextmanager
from pathlib import Path

from jobkit import profile as profile_module
from jobkit import search_profile, tracker
from jobkit.apply import DAILY_LIMIT, apply_to_jobs
from jobkit.browser import SITES as LOGIN_SITES
from jobkit.browser import login, open_browser
from jobkit.careers import find_careers_page
from jobkit.config import setup_logging
from jobkit.documents import generate_documents
from jobkit.job_ad import find_skills
from jobkit.matcher import match
from jobkit.scrapers import dedupe, indeed, linkedin, scrape_site, seek

log = logging.getLogger(__name__)

SITES = {"seek": seek, "indeed": indeed, "linkedin": linkedin}


@contextmanager
def browser_session():
    """The visible, logged-in browser; closing it saves the session."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        try:
            context = open_browser(playwright)
        except PlaywrightError as error:
            if "Executable doesn't exist" in str(error):
                raise RuntimeError("The browser isn't installed. Run: "
                                   "python -m playwright install chromium") from None
            raise
        try:
            yield context
        finally:
            context.close()


def load_prefs() -> dict:
    if not search_profile.SEARCH_PROFILE_PATH.is_file():
        raise FileNotFoundError("No search preferences yet. Run: jobkit setup")
    return search_profile.load_search_profile(search_profile.SEARCH_PROFILE_PATH)


def load_profile() -> dict:
    return profile_module.load_profile(profile_module.PROFILE_PATH)


def score(job, profile: dict) -> tuple[int | None, list[str]]:
    title, description = (job["title"], job["description"]) if isinstance(job, dict) else \
        (job.title, job.description)
    return match(find_skills(f"{title}\n{description or ''}"), profile)


def open_tracker():
    return tracker.connect(tracker.DB_PATH)


def export(conn) -> Path:
    return tracker.export_excel(conn, tracker.XLSX_PATH)


def fill_careers_pages(conn) -> None:
    """Look up careers pages for jobs not checked yet ('' = never looked)."""
    rows = conn.execute("SELECT id, company, description FROM jobs WHERE careers_page = ''").fetchall()
    found = {}
    for row in rows:
        if row["company"] not in found:
            found[row["company"]] = find_careers_page(row["company"], row["description"] or "")
        tracker.update(conn, row["id"], careers_page=found[row["company"]])


# --- commands ---

def cmd_setup(args):
    search_profile.run_setup(search_profile.SEARCH_PROFILE_PATH)
    print(f"Saved to {search_profile.SEARCH_PROFILE_PATH}")


def cmd_login(args):
    with browser_session() as context:
        done = login(context, args.sites or list(LOGIN_SITES))
    print(f"Session saved for: {', '.join(done) or 'none'}")


def cmd_find(args, ask=input) -> dict:
    prefs = load_prefs()
    try:
        profile = load_profile()
    except (FileNotFoundError, ValueError) as error:
        profile = None
        print(f"Note: jobs won't get match scores until your profile works ({error})")
    conn = open_tracker()
    known = tracker.known_keys(conn)
    found = []
    with browser_session() as context:
        for name in args.sites:
            print(f"Searching {name}... (pausing 3-8 s between pages)")
            jobs = scrape_site(context, SITES[name], prefs, known | {j.key for j in found}, ask)
            print(f"  {len(jobs)} jobs")
            found += jobs
    found = dedupe(found)
    scores = {job.key: score(job, profile) for job in found} if profile else {}
    new = tracker.add_jobs(conn, found, scores)
    print("Looking up careers pages...")
    fill_careers_pages(conn)
    path = export(conn)
    print(f"Found {len(found)}, new {new}. Tracker: {path}")
    return {"found": len(found), "new": new}


def cmd_match(args):
    profile = load_profile()
    conn = open_tracker()
    jobs = tracker.get_jobs(conn)
    for job in jobs:
        value, missing = score(dict(job), profile)
        tracker.update(conn, job["id"], match_score=value, missing_skills=", ".join(missing))
    export(conn)
    print(f"Re-scored {len(jobs)} jobs against your profile.")


def make_prepare_docs(conn, profile: dict, counter: dict):
    """prepare_docs(job) -> folder, reusing documents made earlier."""
    def prepare_docs(job):
        if job["docs_folder"] and Path(job["docs_folder"]).is_dir():
            return Path(job["docs_folder"])
        print(f"  Writing CV and cover letter for {job['title']} with Claude...")
        folder = generate_documents(profile, dict(job))
        status = "Docs prepared" if job["status"] == "New" else job["status"]
        tracker.update(conn, job["id"], docs_folder=str(folder), status=status)
        counter["prepared"] = counter.get("prepared", 0) + 1
        return folder
    return prepare_docs


def cmd_docs(args, ask=input):
    profile = load_profile()
    conn = open_tracker()
    if args.ids:
        jobs = [job for job in map(lambda i: tracker.get_job(conn, i), args.ids) if job]
    else:
        jobs = tracker.get_jobs(conn, args.min_score, ["New"])
    if not jobs:
        print("No matching jobs. Try `jobkit tracker` to see IDs, or lower --min-score.")
        return
    if ask(f"Write documents for {len(jobs)} job(s) with the Claude API? (y/n): ").strip().lower() != "y":
        return
    prepare = make_prepare_docs(conn, profile, {})
    for job in jobs:
        try:
            print(f"  -> {prepare(job)}")
        except RuntimeError as error:
            print(f"  Skipped {job['title']}: {error}")
    export(conn)


def cmd_tracker(args):
    conn = open_tracker()
    jobs = tracker.get_jobs(conn, statuses=args.status)
    print(f"{'ID':>4}  {'Match':>5}  {'Status':<14} {'Source':<8} Title / Company")
    for job in jobs[: args.limit]:
        value = "" if job["match_score"] is None else f"{job['match_score']}%"
        print(f"{job['id']:>4}  {value:>5}  {job['status']:<14} {job['source']:<8} "
              f"{job['title']} / {job['company']}")
    if len(jobs) > args.limit:
        print(f"... and {len(jobs) - args.limit} more")
    print(f"\nExcel: {export(conn)}")


def cmd_apply(args, ask=input) -> dict:
    profile = load_profile()
    conn = open_tracker()
    counter = {}
    with browser_session() as context:
        counts = apply_to_jobs(conn, context, profile, make_prepare_docs(conn, profile, counter),
                               args.min_score, args.limit, ask)
    export(conn)
    return {**counts, "prepared": counter.get("prepared", 0)}


def cmd_run(args, ask=input):
    found = cmd_find(args, ask)
    done = cmd_apply(args, ask)
    print("\nSummary: found {found} | new {new} | prepared {prepared} | applied {applied} | "
          "skipped {skipped}".format(**found, **done))


def cmd_dashboard(args):
    import subprocess
    dashboard = Path(__file__).with_name("dashboard.py")
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(dashboard)], check=False)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobkit", description=(
        "Finds jobs, tracks them and prepares applications. You submit every application."))
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, func, text):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(func=func)
        return command

    def site_option(command):
        command.add_argument("--sites", nargs="+", choices=list(SITES), default=list(SITES),
                             help="sites to search (default: all)")

    def apply_options(command):
        command.add_argument("--min-score", type=int, default=60, help="only jobs at or above this match %%")
        command.add_argument("--limit", type=int, default=DAILY_LIMIT, help="max applications today")

    add("setup", cmd_setup, "Choose job types, fields, location and keywords")
    add("login", cmd_login, "Log in to job sites yourself in a visible browser").add_argument(
        "sites", nargs="*", choices=list(LOGIN_SITES), help="default: all")
    site_option(add("find", cmd_find, "Search the job sites and add new jobs to the tracker"))
    add("match", cmd_match, "Re-score every tracked job against your current profile")
    docs = add("docs", cmd_docs, "Write tailored CVs and cover letters with Claude")
    docs.add_argument("ids", nargs="*", type=int, help="job IDs (default: New jobs above --min-score)")
    docs.add_argument("--min-score", type=int, default=60)
    tracker_cmd = add("tracker", cmd_tracker, "Show tracked jobs and refresh the Excel file")
    tracker_cmd.add_argument("--status", nargs="+", choices=tracker.STATUSES)
    tracker_cmd.add_argument("--limit", type=int, default=30, help="rows to print")
    apply_options(add("apply", cmd_apply, "Go through matching jobs and apply, with your OK"))
    run = add("run", cmd_run, "find + apply in one go, then print a summary")
    site_option(run)
    apply_options(run)
    add("dashboard", cmd_dashboard, "Open the web dashboard")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    log_file = setup_logging()
    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        log.error("%s failed: %s", args.command, error)
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except Exception:
        log.exception("%s crashed", args.command)
        print(f"Something went wrong. Details are in {log_file}", file=sys.stderr)
        return 1
    return 0
