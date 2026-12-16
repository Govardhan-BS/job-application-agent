# Job Application Agent

`jobkit` is a Python tool that will read a job ad, compare it with my profile, and
draft a tailored CV and cover letter. I'm building it for software internships and
part-time software roles in Melbourne.

**It never submits applications.** It prepares documents and tracks them; I review
and submit everything myself.

> Status: early development. Only the repository setup is done so far.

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

## Roadmap

- [x] 0. Repo setup
- [ ] 1. Project structure and config
- [ ] 2. Structured profile (master CV)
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
