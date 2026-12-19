"""Indeed Australia (au.indeed.com)."""

from urllib.parse import urlencode

from bs4 import BeautifulSoup

from jobkit.scrapers import Job

SOURCE = "Indeed"
BASE = "https://au.indeed.com"
JOB_TYPES = {"Full-time": "fulltime", "Part-time": "parttime", "Internship": "internship"}
DAYS = {"24h": "1", "7d": "7", "30d": "14"}  # 14 days is the longest Indeed offers


def search_url(query: str, job_type: str, prefs: dict) -> str:
    # The internship filter does the work here, so drop the extra " intern" search word.
    words = query.removesuffix(" intern") if job_type == "Internship" else query
    params = {"q": words, "l": prefs["location"], "fromage": DAYS.get(prefs["posted_within"], "7")}
    if job_type in JOB_TYPES:
        params["jt"] = JOB_TYPES[job_type]
    return f"{BASE}/jobs?{urlencode(params)}"


def _text(card, selector: str) -> str:
    found = card.select_one(selector)
    return found.get_text(" ", strip=True) if found else ""


def parse_results(html: str) -> list[Job]:
    jobs = []
    for card in BeautifulSoup(html, "html.parser").select("div.job_seen_beacon"):
        link = card.select_one("h2.jobTitle a[data-jk]")
        if not link:
            continue
        snippets = [s.get_text(" ", strip=True)
                    for s in card.select('[data-testid="attribute_snippet_testid"]')]
        jobs.append(Job(
            title=_text(link, "span[title]") or link.get_text(" ", strip=True),
            company=_text(card, '[data-testid="company-name"]'),
            location=_text(card, '[data-testid="text-location"]'),
            url=f"{BASE}/viewjob?jk={link['data-jk']}",
            source=SOURCE,
            salary=next((s for s in snippets if "$" in s), ""),
            job_type=next((s for s in snippets if s.lower() in
                           ("full-time", "part-time", "internship", "casual", "contract")), ""),
            posted=_text(card, '[data-testid="myJobsStateDate"]') or _text(card, "span.date"),
            easy_apply="easily apply" in card.get_text(" ", strip=True).lower(),
        ))
    return jobs


def parse_detail(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    details = soup.select_one("#jobDescriptionText")
    return {
        "description": details.get_text("\n", strip=True) if details else "",
        # Indeed's own form has this button; "Apply on company site" jobs don't.
        "easy_apply": soup.select_one("#indeedApplyButton") is not None,
    }
