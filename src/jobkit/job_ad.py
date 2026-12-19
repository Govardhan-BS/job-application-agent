"""Read a job ad (pasted text, a .txt file or a URL) and pull out the key facts.

Plain rules, no AI: free, instant and testable. Step 5 brings in Claude.
"""

import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

# shortcut: fixed skill list, so a skill not listed here is not found; add skills as you meet them.
# Single letters (C, R) and "Go" are left out: they match too many ordinary words.
SKILLS = (
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Rust", "Kotlin", "Swift",
    "PHP", "Ruby", "SQL", "Bash", "PowerShell", "HTML", "CSS",
    "React", "Angular", "Vue", "Node.js", "Express.js", "Next.js", "Django", "Flask",
    "FastAPI", "Spring Boot", ".NET", "Pandas", "NumPy", "TensorFlow", "PyTorch",
    "PostgreSQL", "MySQL", "MongoDB", "SQLite", "Redis",
    "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Terraform", "Git", "GitHub", "Linux",
    "Jenkins", "CI/CD", "REST", "GraphQL", "Agile", "Scrum", "Jira", "Power BI", "Tableau",
)
# Other spellings ads use, mapped to the name above.
ALIASES = {"Golang": "Go", "Postgres": "PostgreSQL", "K8s": "Kubernetes",
           "ReactJS": "React", "NodeJS": "Node.js", "RESTful": "REST"}
# These are also ordinary English words ("react to feedback"), so only the capitalised form counts.
CASE_SENSITIVE = {"React", "Rust", "Swift"}

# The user targets Australian roles; extend this for other places.
PLACES = ("Melbourne", "Sydney", "Brisbane", "Perth", "Adelaide", "Canberra", "Hobart",
          "Darwin", "Geelong", "Remote")


@dataclass
class JobAd:
    title: str | None
    company: str | None
    location: str | None
    skills: list[str]
    text: str  # the full ad, kept for matching (step 4) and tailoring (step 5)
    url: str | None = None


def find_skills(text: str) -> list[str]:
    """Return the known skills mentioned in text, each once."""
    found = []
    for name in SKILLS + tuple(ALIASES):
        flags = 0 if name in CASE_SENSITIVE else re.IGNORECASE
        # Whole words only: "Java" must not match inside "JavaScript", and "C++" keeps its pluses.
        if re.search(rf"(?<![\w+#.]){re.escape(name)}(?![\w+#])", text, flags):
            skill = ALIASES.get(name, name)
            if skill not in found:
                found.append(skill)
    return found


def _labelled(text: str, *labels: str) -> str | None:
    """Value of a 'Label: value' line, e.g. 'Location: Melbourne VIC'."""
    pattern = rf"^\s*(?:{'|'.join(labels)})\s*:\s*(.+?)\s*$"
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(1) if match else None


def parse_text(text: str, url: str | None = None) -> JobAd:
    """Parse a pasted job ad. Fields that can't be found are None."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    title = _labelled(text, "job title", "title", "role", "position")
    if not title and lines and len(lines[0]) <= 100:
        title = lines[0]  # most ads start with the job title

    company = _labelled(text, "company", "employer", "organisation", "organization")
    if not company:  # many ads have an "About Acme" heading
        match = re.search(r"^About (?!(?:the|this|us|you|our)\b)(.{2,50})$", text, re.MULTILINE)
        company = match.group(1).strip() if match else None

    location = _labelled(text, "location")
    if not location:
        match = re.search(rf"\b({'|'.join(PLACES)})\b", text)
        location = match.group(1) if match else None

    return JobAd(title, company, location, find_skills(text), text, url)


class _Page(HTMLParser):
    """Collects a page's visible text, <title>, first <h1>, and JSON-LD data blocks."""

    BLOCK_TAGS = {"p", "br", "li", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.parts, self.json_ld, self.h1, self.title = [], [], None, ""
        self._skip = None  # inside <script> or <style>
        self._in_h1 = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "title"):
            self._skip = tag
            if tag == "script" and dict(attrs).get("type") == "application/ld+json":
                self.json_ld.append("")
                self._skip = "ld+json"
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")
        self._in_h1 = self._in_h1 or (tag == "h1" and self.h1 is None)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "title"):
            self._skip = None
        if tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        if self._skip == "ld+json":
            self.json_ld[-1] += data
        elif self._skip == "title":
            self.title += data
        elif not self._skip:
            self.parts.append(data)
            if self._in_h1 and data.strip():
                self.h1 = (self.h1 or "") + data.strip()

    def text(self) -> str:
        lines = (" ".join(line.split()) for line in "".join(self.parts).splitlines())
        return "\n".join(line for line in lines if line)


def html_to_text(html: str) -> str:
    page = _Page()
    page.feed(html)
    return page.text()


def _find_posting(data):
    """Find a schema.org JobPosting anywhere in parsed JSON-LD."""
    if isinstance(data, list):
        return next(filter(None, map(_find_posting, data)), None)
    if isinstance(data, dict):
        kind = data.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            return data
        return _find_posting(data.get("@graph"))
    return None


def _posting_location(posting: dict) -> str | None:
    if posting.get("jobLocationType") == "TELECOMMUTE":
        return "Remote"
    place = posting.get("jobLocation")
    place = place[0] if isinstance(place, list) and place else place
    address = place.get("address") if isinstance(place, dict) else None
    if isinstance(address, str):
        return address
    if isinstance(address, dict):
        parts = [address.get("addressLocality"), address.get("addressRegion")]
        return ", ".join(p for p in parts if isinstance(p, str) and p) or None
    return None


def parse_html(html: str, url: str | None = None) -> JobAd:
    """Parse a job ad web page: JobPosting data first, then the visible text."""
    page = _Page()
    page.feed(html)
    job = parse_text(page.text(), url)
    if page.h1:
        job.title = page.h1  # page text starts with menus, so the heading beats the first line
    if not job.company:  # browser titles often read "Job Application for <role> at <company>"
        match = re.search(r" at (.+?)(?:\s+[|\-–]\s+.*)?$", page.title.strip())
        job.company = match.group(1) if match else None

    posting = None
    for block in page.json_ld:
        try:
            posting = _find_posting(json.loads(block))
        except ValueError:
            continue  # broken JSON on someone else's page: ignore that block
        if posting:
            break
    if posting:
        org = posting.get("hiringOrganization")
        job.title = posting.get("title") or job.title
        job.company = (org.get("name") if isinstance(org, dict) else org) or job.company
        job.location = _posting_location(posting) or job.location
        if posting.get("description"):  # the description is the ad itself, without menus
            job.text = html_to_text(str(posting["description"]))
            job.skills = find_skills(job.text)
    return job


def fetch(url: str) -> str:
    """Download a page. Only http(s), with a time and size limit."""
    if not re.match(r"https?://", url, re.IGNORECASE):
        raise ValueError(f"Not a web address: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (jobkit)"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(5_000_000).decode(charset, errors="replace")
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Couldn't download {url} ({error}). Paste the ad text instead.")


def load_job_ad(source: str) -> JobAd:
    """source is a URL or the path of a text file."""
    if re.match(r"https?://", source, re.IGNORECASE):
        return parse_html(fetch(source), source)
    return parse_text(Path(source).read_text(encoding="utf-8"))


# Try it:
#   python -m jobkit.job_ad https://...      a job ad URL
#   python -m jobkit.job_ad ad.txt           a saved ad
#   python -m jobkit.job_ad                  paste, then Ctrl+Z and Enter (Windows)
if __name__ == "__main__":
    try:
        job = load_job_ad(sys.argv[1]) if len(sys.argv) > 1 else parse_text(sys.stdin.read())
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"Error: {error}")
    for label in ("title", "company", "location"):
        print(f"{label.capitalize() + ':':<10} {getattr(job, label) or '(not found)'}")
    print(f"{'Skills:':<10} {', '.join(job.skills) or '(none found)'}")
