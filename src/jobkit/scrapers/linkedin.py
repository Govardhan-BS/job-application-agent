"""LinkedIn jobs. Reads both the logged-in layout and the public (guest) layout.

Only searching and reading happen here. LinkedIn's terms forbid automated access, and it
restricts accounts it suspects: keep max_jobs_per_site low.
"""

import re
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from jobkit.scrapers import Job

SOURCE = "LinkedIn"
BASE = "https://www.linkedin.com"
JOB_TYPES = {"Full-time": "F", "Part-time": "P", "Internship": "I"}
AGES = {"24h": "r86400", "7d": "r604800", "30d": "r2592000"}


def search_url(query: str, job_type: str, prefs: dict) -> str:
    words = query.removesuffix(" intern") if job_type == "Internship" else query
    params = {"keywords": words, "location": prefs["location"],
              "f_TPR": AGES.get(prefs["posted_within"], "r604800")}
    if job_type in JOB_TYPES:
        params["f_JT"] = JOB_TYPES[job_type]
    return f"{BASE}/jobs/search/?{urlencode(params)}"


def prepare(page):
    """The logged-in list only renders cards as they scroll into view."""
    for _ in range(6):
        page.mouse.wheel(0, 1500)
        page.wait_for_timeout(700)


def _text(card, selector: str) -> str:
    found = card.select_one(selector)
    return found.get_text(" ", strip=True) if found else ""


def _job_url(href: str) -> str | None:
    match = re.search(r"/jobs/view/(?:[^/?]*-)?(\d+)", href or "")
    return f"{BASE}/jobs/view/{match.group(1)}/" if match else None


def parse_results(html: str) -> list[Job]:
    jobs = []
    soup = BeautifulSoup(html, "html.parser")
    # Logged-in cards
    for card in soup.select("div.job-card-container"):
        link = card.select_one("a.job-card-list__title, a.job-card-list__title--link")
        url = _job_url(link.get("href") if link else "")
        if not url:
            continue
        title = link.select_one("strong")
        jobs.append(Job(
            title=(title or link).get_text(" ", strip=True),
            company=_text(card, ".artdeco-entity-lockup__subtitle"),
            location=_text(card, ".job-card-container__metadata-wrapper li")
                     or _text(card, ".artdeco-entity-lockup__caption"),
            url=url, source=SOURCE,
            posted=_text(card, "time"),
            easy_apply="easy apply" in card.get_text(" ", strip=True).lower(),
        ))
    # Guest (logged-out) cards
    for card in soup.select("div.base-search-card"):
        url = _job_url((card.select_one("a.base-card__full-link") or {}).get("href", ""))
        if not url:
            continue
        jobs.append(Job(
            title=_text(card, ".base-search-card__title"),
            company=_text(card, ".base-search-card__subtitle"),
            location=_text(card, ".job-search-card__location"),
            url=url, source=SOURCE,
            posted=_text(card, "time"),
            salary=_text(card, ".job-search-card__salary-info"),
        ))
    return jobs


def parse_detail(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    details = soup.select_one(".jobs-description__content, #job-details, "
                              ".show-more-less-html__markup")
    apply = soup.select_one("button.jobs-apply-button")
    return {
        "description": details.get_text("\n", strip=True) if details else "",
        "easy_apply": bool(apply and "easy apply" in apply.get_text(" ", strip=True).lower()),
    }
