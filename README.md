# Job Application Agent

`jobkit` finds software jobs on SEEK, Indeed and LinkedIn, scores them against my
profile, tracks them in Excel, writes a tailored CV and cover letter for each with the
Claude API, and walks me through applying. I'm building it for software internships and
part-time roles in Melbourne.

**You stay in charge.** You log in to job sites yourself, jobkit never sees or stores a
password, and it never submits an application unless you type `y` at its summary.

## Features

| | |
|---|---|
| **Search preferences** | Job type, field, location, remote, keywords, posting age, jobs per site |
| **Job finder** | SEEK, Indeed and LinkedIn in a visible browser with your own login; polite 3-8 s pauses, a per-site cap, stops on CAPTCHAs; duplicates across sites removed |
| **Match score** | 0-100% of the job's skills found in your profile, plus the skills you're missing |
| **Careers pages** | The company's official careers page when it can be verified, otherwise "not found" |
| **Tailored documents** | CV and cover letter per job (Claude API), as DOCX and PDF in `outputs/<company>_<role>/` |
| **Tracker** | SQLite plus an Excel file with statuses; re-runs keep your edits |
| **Apply assistant** | Fills Easy/Quick Apply forms, asks you new questions (and remembers the answers), submits only on your `y`; daily limit |
| **Dashboard** | Streamlit page to search, filter, write documents, update statuses and download the tracker |

## How it fits together

```mermaid
flowchart LR
    prefs[data/search_profile.yaml] --> find
    browser[Visible browser<br/>data/browser_profile/<br/>you log in] --> find
    subgraph find [jobkit find]
        seek[SEEK] & indeed[Indeed] & linkedin[LinkedIn] --> dedupe[De-duplicate]
    end
    dedupe --> match[Match score<br/>vs data/profile.yaml]
    match --> careers[Careers page finder]
    careers --> db[(data/jobs.db)]
    db <--> xlsx[outputs/job_tracker.xlsx]
    db --> docs[jobkit docs<br/>Claude API]
    docs --> out[outputs/company_role/<br/>CV + cover letter<br/>DOCX + PDF]
    db --> apply[jobkit apply]
    out --> apply
    apply -->|you type y| submit([Application submitted])
    apply -->|external job| you([You apply, then answer y/n])
    dash[jobkit dashboard] <--> db
```

| Module | Job |
|---|---|
| `config.py` | Paths, `.env`, logging to `logs/jobkit.log` |
| `profile.py` | Loads and checks `data/profile.yaml` |
| `search_profile.py` | Asks and saves search preferences |
| `browser.py` | Visible browser with saved login; CAPTCHA pause |
| `scrapers/` | Search engine (`__init__.py`) and one module per site |
| `job_ad.py` | Reads a single ad from text or a URL; the skill list |
| `matcher.py` | Match score and missing skills |
| `careers.py` | Verified careers page finder |
| `documents.py` | Claude API tailoring, DOCX and PDF writers |
| `tracker.py` | SQLite store and Excel export |
| `apply.py` | Apply assistant |
| `cli.py`, `dashboard.py` | The `jobkit` command and the web dashboard |

## Setup (first time)

Requires Python 3.13 or newer. On Windows PowerShell:

```powershell
git clone https://github.com/Govardhan-BS/job-application-agent.git
cd job-application-agent
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env                              # then put your Claude API key in .env
Copy-Item data\profile.example.yaml data\profile.yaml    # then fill in your real details
python -m jobkit.profile                                  # checks your profile
python -m pytest                                          # optional: run the tests
```

Get a Claude API key at https://platform.claude.com (the API is billed separately from a
claude.ai plan). Only `jobkit docs`, `apply` and `run` use it.

## Commands

| Command | What it does |
|---|---|
| `jobkit setup` | Choose job types, fields, location, remote, keywords, posting age and jobs per site |
| `jobkit login [seek indeed linkedin]` | Opens each site's login page; you log in, then press Enter |
| `jobkit find [--sites seek indeed]` | Searches, scores, finds careers pages, adds new jobs, refreshes Excel |
| `jobkit match` | Re-scores every job after you change your profile |
| `jobkit docs [IDS...] [--min-score 60]` | Writes tailored CV + cover letter for chosen jobs (asks before using the API) |
| `jobkit tracker [--status New Applied]` | Lists jobs with IDs and refreshes `outputs/job_tracker.xlsx` |
| `jobkit apply [--min-score 60] [--limit 10]` | Goes through matching jobs one by one (details below) |
| `jobkit run` | `find` then `apply`, then prints found / new / prepared / applied / skipped |
| `jobkit dashboard` | Opens the web dashboard in your browser |

`python -m jobkit <command>` works too. Single tools: `python -m jobkit.job_ad <url or file>`
reads one ad; `python -m jobkit.browser` is the same as `jobkit login`.

### Applying

For each job at or above `--min-score` you choose `y` (apply), `s` (skip for good),
Enter (later) or `q` (quit). On `y` jobkit writes the documents if they don't exist yet, then:

- **Easy Apply / Quick Apply jobs:** it opens the site's form, uploads your tailored CV and
  cover letter, fills fields it knows (your profile and answers you gave before) and asks
  you any new question. Your answers are saved in `data/answers.yaml` for next time. It
  clicks only Next / Continue / Review. At the submit button it lists what was filled and
  **submits only if you type `y`**. If the form does something unexpected, the window is
  yours to finish.
- **Other jobs:** it opens the job and the careers page; you apply, then answer
  `Applied? (y/n)`.

The tracker records `Applied` and today's date. `--limit` (default 10) caps applications per day.

### The tracker

`outputs/job_tracker.xlsx` has: ID | Date found | Source | Title | Company | Location |
Type | Field | Match score | Job link | Careers page | Easy Apply | Status | Date applied |
Docs folder | Notes.

Statuses: New, Docs prepared, Ready to apply, Applied, Interview, Rejected, Offer, Skipped.
You can change Status, Date applied and Notes in Excel. jobkit reads your edits back
before each export, so they are never overwritten. Close the file in Excel before running
jobkit, or it can't save.

## Dashboard

```powershell
jobkit dashboard
```

Choose job types and fields on the left and press **Run search** (a browser window opens;
if a site shows a CAPTCHA, that site is skipped, so use `jobkit find` in the terminal to
solve it yourself). Filter by match, status and source, sort by any column, open job and
careers links, write documents, update status and notes, and download the Excel tracker.

<!-- Screenshots: save them in docs/screenshots/ and uncomment.
![Jobs table](docs/screenshots/dashboard-jobs.png)
![Working on a job](docs/screenshots/dashboard-job.png)
-->
*Screenshots: coming soon.*

## Safety design

- **Passwords:** you log in by hand in a visible browser. The session cookies stay in
  `data/browser_profile/` (gitignored); delete it to log out everywhere.
- **CAPTCHAs** and "are you human" checks are never bypassed. jobkit pauses until you solve
  them, or you stop.
- **Submitting:** only after your `y`. Next / Continue / Review are the only buttons it
  clicks by itself, and a test checks this against a real multi-step form.
- **Made-up facts:** Claude may only choose and reword what's in your profile. Titles,
  employers and dates come straight from `profile.yaml`, and skills you don't list are
  dropped. Still read every document before you send it.
- **Job ads are untrusted:** they are passed to Claude as data, and instructions inside an
  ad are ignored.

## Responsible use

SEEK, Indeed and LinkedIn do not allow automated access in their terms of service, and
LinkedIn restricts accounts it suspects of automation. jobkit is built to be gentle: one
page at a time, random 3-8 s pauses, a small cap per site, no re-opening of jobs it has
seen, and it stops at any block. Even so, **using it is your decision and your risk.**
Keep `max_jobs_per_site` low, don't run it constantly, and prefer company careers pages
when you can. Don't use the apply assistant to mass-apply: apply only to jobs you have
read and want.

## Privacy

Gitignored, so they never reach GitHub: `.env`, `data/` (your profile, answers, search
preferences, browser profile and `jobs.db`), `outputs/`, `logs/`, and PDF/DOCX files
outside `templates/`. Only `.example` files with placeholder values are committed. Your
profile and job ads are sent to the Claude API when documents are written.

## Project structure

| Path | Contents |
|---|---|
| `src/jobkit/` | Application code (see the module table above) |
| `data/` | Your profile, answers, search preferences, browser profile, `jobs.db` (all gitignored) and `profile.example.yaml` |
| `templates/` | `cv.docx` and `cover_letter.docx` set fonts and styles; replace them with your own design, keeping the style names Title, Heading 1 and List Bullet |
| `outputs/` | Tailored documents and `job_tracker.xlsx` (gitignored) |
| `logs/` | `jobkit.log` (gitignored) |
| `tests/` | Tests; `tests/fixtures/` holds saved sample pages, so tests never touch live sites |

## Troubleshooting

| Problem | Fix |
|---|---|
| `The browser isn't installed` | `python -m playwright install chromium` |
| A site shows "Blocked" or a CAPTCHA every time | Log in with `jobkit login`, wait a day, lower `max_jobs_per_site`, or skip that site with `--sites` |
| A site finds 0 jobs | Sites change their pages; the parsers in `src/jobkit/scrapers/` may need updating. Check `logs/jobkit.log` |
| `Can't write job_tracker.xlsx` | Close it in Excel |
| `ANTHROPIC_API_KEY` errors | Check the key in `.env` and your Console credit balance |

## Roadmap

- [x] 0. Repo setup
- [x] 1. Project structure and config
- [x] 2. Structured profile (master CV)
- [x] 3. Job ad parser (text or URL)
- [x] 4. Match score and missing skills
- [x] 5. CV tailoring with the Claude API
- [x] 6. Cover letter generator
- [x] 7. DOCX/PDF export
- [x] 8. Application tracker
- [x] 9. Command line interface
- [x] 10. Web UI
- [x] 11. Tests for the parser, matcher and generators
- [ ] 12. Demo GIF and dashboard screenshots

## Acknowledgements

Inspired by [jobkit](https://github.com/rahulsuresh2569/jobkit) by Rahul Suresh.
