"""Shared job search engine. Each site module (seek, indeed, linkedin) only knows its own
URLs and page layout:

    SOURCE                                   name shown in the tracker
    search_url(query, job_type, prefs)       results page for one search
    parse_results(html) -> list[Job]         job cards on a results page
    parse_detail(html) -> dict               {"description": str, "easy_apply": bool}
    prepare(page)  (optional)                e.g. scroll so lazy cards load

Politeness: one page at a time, a random 3-8 s pause between pages, a cap on jobs per site,
jobs already in the tracker are not re-opened, and any block or error stops that site.
"""

import logging
import random
import time
from dataclasses import dataclass

from jobkit.browser import wait_for_human

log = logging.getLogger(__name__)

# What each field means as search words. Fields you typed in yourself are searched as-is.
FIELD_QUERIES = {
    "Software Engineering": "software engineer",
    "AI/ML": "machine learning",
    "Web/Full-stack": "full stack developer",
    "3D/Graphics (Three.js, Blender)": "3D developer",
    "Cloud/DevOps": "devops",
    "Data": "data analyst",
    "Cybersecurity": "cyber security",
}


@dataclass
class Job:
    title: str
    company: str
    location: str
    url: str
    source: str
    job_type: str = ""
    posted: str = ""
    salary: str = ""
    description: str = ""
    easy_apply: bool = False
    field: str = ""

    @property
    def key(self) -> str:
        """Same company + title + location = same job, whichever site listed it."""
        return " | ".join(" ".join(part.lower().split())
                          for part in (self.company, self.title, self.location))


def dedupe(jobs: list[Job]) -> list[Job]:
    """Drop repeats of the same job; the first one seen wins."""
    seen, unique = set(), []
    for job in jobs:
        if job.key not in seen:
            seen.add(job.key)
            unique.append(job)
    return unique


def build_searches(prefs: dict) -> list[tuple[str, str, str]]:
    """(search words, field, job type) for every field x job type in the search preferences."""
    searches = []
    for field in prefs["fields"]:
        words = FIELD_QUERIES.get(field, field)
        for job_type in prefs["job_types"]:
            query = f"{words} intern" if job_type == "Internship" else words
            searches.append((query, field, job_type))
    return searches


def wanted(job: Job, prefs: dict) -> bool:
    """Apply the include/exclude keywords and the remote preference."""
    text = f"{job.title} {job.description}".lower()
    if any(word.lower() in text for word in prefs["exclude_keywords"]):
        return False
    if prefs["include_keywords"] and not any(w.lower() in text for w in prefs["include_keywords"]):
        return False
    return prefs["remote_ok"] or "remote" not in job.location.lower()


def polite_pause():
    time.sleep(random.uniform(3, 8))


def scrape_site(context, site, prefs: dict, known: set = frozenset(), ask=input,
                pause=polite_pause) -> list[Job]:
    """Search one site with the logged-in browser context. Never raises for site problems:
    it logs them and returns what it found so far."""
    limit = prefs["max_jobs_per_site"]
    searches = build_searches(prefs)
    per_search = max(5, limit // max(1, len(searches)))  # share the cap between searches
    found: list[Job] = []
    page = context.new_page()
    try:
        for query, field, job_type in searches:
            log.info("%s: searching %r (%s)", site.SOURCE, query, job_type)
            page.goto(site.search_url(query, job_type, prefs))
            if not wait_for_human(page, ask):
                log.warning("%s: stopped at a human check", site.SOURCE)
                break
            if hasattr(site, "prepare"):
                site.prepare(page)
            taken = 0
            for job in site.parse_results(page.content()):
                if len(found) >= limit:
                    return found
                if taken >= per_search:
                    break
                if job.key in known or job.key in {j.key for j in found}:
                    continue  # already tracked or already found: don't open it again
                pause()
                page.goto(job.url)
                if not wait_for_human(page, ask):
                    return found
                detail = site.parse_detail(page.content())
                log.info("%s: read %s", site.SOURCE, job.url)
                job.description = detail["description"]
                job.easy_apply = job.easy_apply or detail["easy_apply"]
                job.field, job.job_type = field, job.job_type or job_type
                if wanted(job, prefs):
                    found.append(job)
                    taken += 1
            pause()
    except Exception as error:  # a site change or network trouble must not lose other sites' jobs
        log.error("%s: stopped after an error: %s", site.SOURCE, error)
    finally:
        page.close()
    return found
