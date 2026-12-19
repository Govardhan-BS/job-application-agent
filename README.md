# Job Application Agent

`jobkit` is a Python tool that will read a job ad, compare it with my profile, and
draft a tailored CV and cover letter. I'm building it for software internships and
part-time software roles in Melbourne.

**It never submits applications.** It prepares documents and tracks them; I review
and submit everything myself.

> Status: early development. Structure, config, the master profile and the job ad
> parser are done.

## Setup

Requires Python 3.13 or newer. On Windows PowerShell:

```powershell
git clone https://github.com/Govardhan-BS/job-application-agent.git
cd job-application-agent
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Check the setup and run the tests:

```powershell
python -m jobkit.config
python -m pytest
```

## Your profile

`data/profile.yaml` is your master CV: contact details, grouped skills, education,
experience and projects. Every later step reads from it. Start from the example:

```powershell
Copy-Item data\profile.example.yaml data\profile.yaml
python -m jobkit.profile   # checks it and lists anything missing
```

Write every true bullet point you have; tailoring will choose and reword them, never
invent new ones. `profile.yaml` is gitignored, so your details stay on your machine.

## Reading a job ad

`jobkit.job_ad` pulls the title, company, location and skills out of a job ad. It uses
plain rules (no AI, no cost):

```powershell
python -m jobkit.job_ad https://example.com/jobs/123   # a job ad URL
python -m jobkit.job_ad ad.txt                         # a saved ad
python -m jobkit.job_ad                                # paste, then Ctrl+Z and Enter
```

For URLs it reads the page's JobPosting data when the site provides it, then falls
back to the page text. Some sites (LinkedIn, SEEK) block downloads; paste the text
instead. Skills come from a fixed list in `job_ad.py` (`SKILLS`); add any it misses.
Fields it can't find show as `(not found)`.

## Project structure

| Path | Contents |
|---|---|
| `src/jobkit/` | Application code; `config.py` holds paths and reads `.env`, `profile.py` loads your profile, `job_ad.py` reads job ads |
| `data/` | Your profile (gitignored) and `profile.example.yaml` |
| `templates/` | Document templates |
| `outputs/` | Generated CVs and cover letters (gitignored) |
| `tests/` | Automated tests |

## Roadmap

- [x] 0. Repo setup
- [x] 1. Project structure and config
- [x] 2. Structured profile (master CV)
- [x] 3. Job ad parser (text or URL)
- [ ] 4. Match score and missing skills
- [ ] 5. CV tailoring with the Claude API
- [ ] 6. Cover letter generator
- [ ] 7. DOCX/PDF export
- [ ] 8. Application tracker
- [ ] 9. Command line interface
- [ ] 10. Web UI
- [ ] 11. Tests for the parser, matcher and generators
- [ ] 12. Full docs and demo

## Privacy

API keys, personal CV data and generated documents are gitignored. Only
`.example` files with placeholder values are committed.

## Acknowledgements

Inspired by [jobkit](https://github.com/rahulsuresh2569/jobkit) by Rahul Suresh.
