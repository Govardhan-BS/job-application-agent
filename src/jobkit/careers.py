"""Find a company's official careers page. Only a URL that checks out is returned; otherwise
NOT_FOUND. Nothing is guessed:

1. Greenhouse / Workable job boards: their public APIs return the company's registered name,
   which must match exactly.
2. The company's own website, taken from links in the job ad whose domain contains the
   company's name: /careers or /jobs must load and talk about jobs or careers.
"""

import json
import logging
import re
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

NOT_FOUND = "not found"
SUFFIXES = r"\b(pty|ltd|limited|inc|llc|group|australia|holdings|corporation|corp|co)\b\.?"
DOMAIN = r"\b(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:com\.au|net\.au|org\.au|com|io|ai|co|dev|tech|org|net|au))\b"


def normalise(company: str) -> str:
    """'Culture Amp Pty Ltd' -> 'cultureamp'"""
    return re.sub(r"[^a-z0-9]", "", re.sub(SUFFIXES, "", company.lower()))


def slugs(company: str) -> list[str]:
    """Board names to try: 'Culture Amp' -> ['cultureamp', 'culture-amp']"""
    words = re.sub(SUFFIXES, "", company.lower())
    words = re.sub(r"[^a-z0-9 ]", "", words).split()
    return list(dict.fromkeys(["".join(words), "-".join(words)])) if words else []


def http_get(url: str) -> tuple[str, str] | None:
    """(final URL, body) for a 200 response; None for anything else."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (jobkit)"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.geturl(), response.read(2_000_000).decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def _board_name(get, url: str) -> str | None:
    response = get(url)
    try:
        return json.loads(response[1]).get("name") if response else None
    except (ValueError, AttributeError):
        return None


def find_careers_page(company: str, ad_text: str = "", get=http_get) -> str:
    target = normalise(company)
    if not target:
        return NOT_FOUND

    for slug in slugs(company):
        boards = (
            (f"https://boards-api.greenhouse.io/v1/boards/{slug}", f"https://job-boards.greenhouse.io/{slug}"),
            (f"https://apply.workable.com/api/v1/widget/accounts/{slug}", f"https://apply.workable.com/{slug}/"),
        )
        for api, page in boards:
            name = _board_name(get, api)
            if name and normalise(name) == target:
                return page

    domains = dict.fromkeys(re.findall(DOMAIN, ad_text.lower()))
    for domain in (d for d in domains if target in d.split(".")[0].replace("-", "")):
        for path in ("/careers", "/jobs", "/careers/", "/about/careers"):
            response = get(f"https://{domain}{path}")
            if not response:
                continue
            final_url, body = response
            same_site = domain in final_url.lower()
            if same_site and re.search(r"\b(careers?|jobs|vacanc|join (us|our team))", body, re.I):
                return final_url
    log.info("careers page not found for %s", company)
    return NOT_FOUND
