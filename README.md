# Job Application Agent

`jobkit` is a Python tool that will read a job ad, compare it with my profile, and
draft a tailored CV and cover letter. I'm building it for software internships and
part-time software roles in Melbourne.

**It never submits applications.** It prepares documents and tracks them; I review
and submit everything myself.

> Status: early development. Structure, config and the master profile are done;
> no job features exist yet.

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

## Project structure

| Path | Contents |
|---|---|
| `src/jobkit/` | Application code; `config.py` holds paths and reads `.env`, `profile.py` loads your profile |
| `data/` | Your profile (gitignored) and `profile.example.yaml` |
| `templates/` | Document templates |
| `outputs/` | Generated CVs and cover letters (gitignored) |
| `tests/` | Automated tests |

## Roadmap

- [x] 0. Repo setup
- [x] 1. Project structure and config
- [x] 2. Structured profile (master CV)
- [ ] 3. Job ad parser (text or URL)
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
