"""jobkit web dashboard. Start it with: jobkit dashboard

Pick job types and fields, run a search, browse jobs by match score, open links, write
tailored documents, update statuses and download the Excel tracker. Applying stays with
you (or `jobkit apply` in the terminal).
"""

import threading
from types import SimpleNamespace

import pandas as pd
import streamlit as st

from jobkit import cli, search_profile, tracker
from jobkit.documents import generate_documents

st.set_page_config(page_title="jobkit", layout="wide")
st.title("jobkit: job finder and tracker")
st.caption("jobkit prepares and tracks. You submit every application yourself.")

conn = tracker.connect(tracker.DB_PATH)

# --- Sidebar: what to search for ---
with st.sidebar:
    st.header("Search")
    prefs = search_profile.load_search_profile(search_profile.SEARCH_PROFILE_PATH)
    job_types = st.multiselect("Job type", search_profile.JOB_TYPES, prefs["job_types"])
    known_fields = [f for f in search_profile.FIELDS if f != "Other"]
    custom = [f for f in prefs["fields"] if f not in known_fields]
    fields = st.multiselect("Field", known_fields + custom, prefs["fields"])
    extra = st.text_input("Other field (optional)")
    sites = st.multiselect("Sites", list(cli.SITES), list(cli.SITES))
    if st.button("Run search", type="primary", disabled=not (job_types and (fields or extra) and sites)):
        prefs.update(job_types=job_types, fields=fields + ([extra.strip()] if extra.strip() else []))
        search_profile.save_search_profile(prefs, search_profile.SEARCH_PROFILE_PATH)
        result = {}

        def search():  # own thread: Playwright's sync API can't share Streamlit's thread
            try:
                # A CAPTCHA can't be answered from this page, so stop that site ("q").
                result.update(cli.cmd_find(SimpleNamespace(sites=sites), ask=lambda prompt: "q"))
            except Exception as error:
                result["error"] = str(error)

        with st.spinner("Searching in the browser window. This takes a few minutes..."):
            worker = threading.Thread(target=search)
            worker.start()
            worker.join()
        if "error" in result:
            st.error(result["error"])
        else:
            st.success(f"Found {result['found']}, new {result['new']}. If a site asked for a "
                       "CAPTCHA, run `jobkit find` in the terminal to solve it yourself.")

# --- Jobs table ---
jobs = pd.DataFrame([dict(row) for row in tracker.get_jobs(conn)])
if jobs.empty:
    st.info("No jobs yet. Choose job types and fields on the left, then Run search.")
    st.stop()

left, middle, right = st.columns(3)
min_score = left.slider("Minimum match %", 0, 100, 0)
statuses = middle.multiselect("Status", tracker.STATUSES, [s for s in tracker.STATUSES if s != "Skipped"])
sources = right.multiselect("Source", sorted(jobs["source"].unique()), sorted(jobs["source"].unique()))
shown = jobs[(jobs["match_score"].fillna(0) >= min_score) & jobs["status"].isin(statuses)
             & jobs["source"].isin(sources)]
st.dataframe(
    shown[["id", "match_score", "status", "title", "company", "location", "job_type", "source",
           "easy_apply", "url", "careers_page", "missing_skills", "date_found"]],
    hide_index=True, width="stretch",
    column_config={
        "id": "ID", "match_score": st.column_config.NumberColumn("Match %"),
        "easy_apply": st.column_config.CheckboxColumn("Easy Apply"),
        "url": st.column_config.LinkColumn("Job link", display_text="open"),
        "careers_page": st.column_config.LinkColumn("Careers page", display_text="open"),
    },
)
st.caption(f"{len(shown)} of {len(jobs)} jobs. Click a column header to sort.")

# --- One job: documents and status ---
st.subheader("Work on a job")
labels = {int(r.id): f"{r.id}: {r.title} at {r.company}" for r in shown.itertuples()}
if not labels:
    st.stop()
job_id = st.selectbox("Job", list(labels), format_func=labels.get, key="job")
job = tracker.get_job(conn, job_id)
links = st.columns(3)
links[0].link_button("Open job ad", job["url"])
if job["careers_page"].startswith("http"):
    links[1].link_button("Open careers page", job["careers_page"])
st.write(f"**Missing skills:** {job['missing_skills'] or 'none'}"
         + (f"  \n**Documents:** `{job['docs_folder']}`" if job["docs_folder"] else ""))

if st.button("Write tailored CV + cover letter (Claude API)", key="docs"):
    try:
        with st.spinner("Writing documents..."):
            folder = generate_documents(cli.load_profile(), dict(job))
        tracker.update(conn, job_id, docs_folder=str(folder),
                       status="Docs prepared" if job["status"] == "New" else job["status"])
        st.success(f"Saved to {folder}")
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        st.error(str(error))

with st.form("status_form"):
    status = st.selectbox("Status", tracker.STATUSES, tracker.STATUSES.index(job["status"]), key="status")
    date_applied = st.text_input("Date applied (YYYY-MM-DD)", job["date_applied"], key="date")
    notes = st.text_area("Notes", job["notes"], key="notes")
    if st.form_submit_button("Save", key="save"):
        if status == "Applied" and not date_applied:
            date_applied = tracker.today()
        tracker.update(conn, job_id, status=status, date_applied=date_applied, notes=notes)
        st.success("Saved.")

# --- Excel ---
try:
    path = cli.export(conn)
    st.download_button("Download Excel tracker", path.read_bytes(), file_name=path.name,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
except RuntimeError as error:  # the file is open in Excel
    st.warning(str(error))
