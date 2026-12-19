"""SEEK (seek.com.au). Its pages mark each field with a data-automation attribute."""

from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup

from jobkit.scrapers import Job

SOURCE = "SEEK"
BASE = "https://www.seek.com.au"
WORK_TYPES = {"Full-time": "242", "Part-time": "243"}  # SEEK has no internship type: "intern" is in the query
DATE_RANGES = {"24h": "1", "7d": "7", "30d": "31"}


def search_url(query: str, job_type: str, prefs: dict) -> str:
    params = {"keywords": query, "where": prefs["location"],
              "daterange": DATE_RANGES.get(prefs["posted_within"], "7")}
    if job_type in WORK_TYPES:
        params["worktype"] = WORK_TYPES[job_type]
    return f"{BASE}/jobs?{urlencode(params)}"


def _text(card, automation: str) -> str:
    found = card.select(f'[data-automation="{automation}"]')
    return ", ".join(dict.fromkeys(f.get_text(" ", strip=True) for f in found))  # unique, in order


def parse_results(html: str) -> list[Job]:
    jobs = []
    soup = BeautifulSoup(html, "html.parser")
    for card in soup.select('article[data-automation="normalJob"], article[data-card-type="JobCard"]'):
        link = card.select_one('a[data-automation="jobTitle"]')
        if not link or not link.get("href"):
            continue
        url = urljoin(BASE, link["href"]).split("?")[0]  # drop tracking parameters
        jobs.append(Job(
            title=link.get_text(" ", strip=True),
            company=_text(card, "jobCompany") or "(private advertiser)",
            location=_text(card, "jobLocation"),
            url=url,
            source=SOURCE,
            job_type=_text(card, "jobWorkType"),
            posted=_text(card, "jobListingDate"),
            salary=_text(card, "jobSalary"),
        ))
    return jobs


def parse_detail(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    details = soup.select_one('[data-automation="jobAdDetails"]')
    apply = soup.select_one('[data-automation="job-detail-apply"]')
    return {
        "description": details.get_text("\n", strip=True) if details else "",
        "easy_apply": bool(apply and "quick apply" in apply.get_text(" ", strip=True).lower()),
    }
