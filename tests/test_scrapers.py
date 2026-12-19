from pathlib import Path

from jobkit.scrapers import (
    Job, build_searches, dedupe, indeed, linkedin, scrape_site, seek, wanted,
)
from jobkit.search_profile import DEFAULTS

FIXTURES = Path(__file__).parent / "fixtures"
PREFS = {**DEFAULTS, "job_types": ["Internship", "Full-time"], "fields": ["AI/ML", "Game dev"]}


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def job(title="Dev", company="Acme", location="Melbourne VIC", **extra):
    return Job(title, company, location, url=f"https://x/{title}", source="T", **extra)


# --- shared engine ---

def test_same_job_on_two_sites_is_kept_once():
    a = job(title="Junior  Developer", company="ACME")
    b = job(title="junior developer", company="Acme")
    b.source = "Indeed"
    assert dedupe([a, b, job(title="Other")]) == [a, job(title="Other")]


def test_build_searches_crosses_fields_and_types():
    assert build_searches(PREFS) == [
        ("machine learning intern", "AI/ML", "Internship"),
        ("machine learning", "AI/ML", "Full-time"),
        ("Game dev intern", "Game dev", "Internship"),
        ("Game dev", "Game dev", "Full-time"),
    ]


def test_keyword_and_remote_filters():
    prefs = {**PREFS, "include_keywords": ["python"], "exclude_keywords": ["senior"],
             "remote_ok": False}
    assert wanted(job(description="Python role"), prefs)
    assert not wanted(job(title="Senior Dev", description="Python"), prefs)
    assert not wanted(job(description="Java only"), prefs)
    assert not wanted(job(location="Remote", description="python"), prefs)


class FakePage:
    def __init__(self, pages):
        self.pages, self.url, self.visits, self.closed = pages, "", [], False

    def goto(self, url):
        self.url = url
        self.visits.append(url)

    def content(self):
        return self.pages.get(self.url, "")

    def title(self):
        return "Blocked" if "blocked" in self.url else "Jobs"

    def inner_text(self, selector):
        return ""

    def close(self):
        self.closed = True


class FakeContext:
    def __init__(self, pages):
        self.page = FakePage(pages)

    def new_page(self):
        return self.page


class FakeSite:
    SOURCE = "Fake"

    @staticmethod
    def search_url(query, job_type, prefs):
        return f"search:{query}"

    @staticmethod
    def parse_results(html):
        return [job(title=t) for t in html.split(",") if t]

    @staticmethod
    def parse_detail(html):
        return {"description": html, "easy_apply": "easy" in html}


def test_scrape_site_visits_each_new_job_and_respects_the_cap():
    prefs = {**DEFAULTS, "job_types": ["Full-time"], "fields": ["Data"], "max_jobs_per_site": 2}
    pages = {"search:data analyst": "A,B,C,D", "https://x/A": "easy apply", "https://x/B": "text"}
    pauses = []
    context = FakeContext(pages)
    found = scrape_site(context, FakeSite, prefs, known={job(title="A").key},
                        pause=lambda: pauses.append(1))
    # A is already tracked so it is not opened; B and C fill the cap of 2; D is never opened.
    assert [j.title for j in found] == ["B", "C"]
    assert "https://x/A" not in context.page.visits and "https://x/D" not in context.page.visits
    assert found[0].field == "Data" and found[0].job_type == "Full-time"
    assert pauses and context.page.closed


def test_scrape_site_stops_when_blocked_and_user_quits():
    class Blocked(FakeSite):
        @staticmethod
        def search_url(query, job_type, prefs):
            return "blocked"

    prefs = {**DEFAULTS, "job_types": ["Full-time"], "fields": ["Data"]}
    assert scrape_site(FakeContext({}), Blocked, prefs, ask=lambda p: "q", pause=lambda: None) == []


def test_scrape_site_survives_site_errors():
    class Broken(FakeSite):
        @staticmethod
        def parse_results(html):
            raise ValueError("layout changed")

    prefs = {**DEFAULTS, "job_types": ["Full-time"], "fields": ["Data"]}
    assert scrape_site(FakeContext({}), Broken, prefs, pause=lambda: None) == []


# --- SEEK ---

def test_seek_search_url():
    prefs = {**DEFAULTS, "location": "Melbourne VIC", "posted_within": "24h"}
    assert seek.search_url("data analyst", "Part-time", prefs) == (
        "https://www.seek.com.au/jobs?keywords=data+analyst&where=Melbourne+VIC"
        "&daterange=1&worktype=243")


def test_seek_results():
    jobs = seek.parse_results(read("seek_results.html"))
    assert len(jobs) == 2
    first = jobs[0]
    assert first.title == "Graduate Software Engineer"
    assert first.company == "Acme Tech"
    assert first.location == "Melbourne CBD, Melbourne VIC"
    assert first.url == "https://www.seek.com.au/job/81234567"
    assert first.salary == "$75,000 – $85,000 per year"
    assert (first.job_type, first.posted, first.source) == ("Full time", "2d ago", "SEEK")
    assert jobs[1].company == "(private advertiser)"


def test_seek_detail():
    detail = seek.parse_detail(read("seek_detail.html"))
    assert "Python and Django" in detail["description"]
    assert detail["easy_apply"] is True


# --- Indeed ---

def test_indeed_search_url_uses_job_type_filter():
    prefs = {**DEFAULTS, "location": "Melbourne VIC", "posted_within": "30d"}
    assert indeed.search_url("data analyst intern", "Internship", prefs) == (
        "https://au.indeed.com/jobs?q=data+analyst&l=Melbourne+VIC&fromage=14&jt=internship")


def test_indeed_results():
    jobs = indeed.parse_results(read("indeed_results.html"))
    assert [j.title for j in jobs] == ["Junior Data Analyst", "Graduate Developer"]
    first = jobs[0]
    assert (first.company, first.location) == ("Data Co", "Melbourne VIC 3000")
    assert first.url == "https://au.indeed.com/viewjob?jk=a1b2c3d4"
    assert (first.salary, first.job_type) == ("$70,000 - $80,000 a year", "Full-time")
    assert first.posted == "Posted 3 days ago"
    assert first.easy_apply and not jobs[1].easy_apply


def test_indeed_detail():
    detail = indeed.parse_detail(read("indeed_detail.html"))
    assert "Strong SQL and Python." in detail["description"]
    assert detail["easy_apply"] is True
    assert indeed.parse_detail("<div id='jobDescriptionText'>x</div>")["easy_apply"] is False


# --- LinkedIn ---

def test_linkedin_search_url():
    prefs = {**DEFAULTS, "location": "Melbourne VIC", "posted_within": "7d"}
    assert linkedin.search_url("machine learning intern", "Internship", prefs) == (
        "https://www.linkedin.com/jobs/search/?keywords=machine+learning"
        "&location=Melbourne+VIC&f_TPR=r604800&f_JT=I")


def test_linkedin_results_both_layouts():
    jobs = linkedin.parse_results(read("linkedin_results.html"))
    assert [j.title for j in jobs] == ["Machine Learning Intern", "Junior Web Developer"]
    logged_in, guest = jobs
    assert logged_in.company == "Neural Labs"
    assert logged_in.location == "Melbourne, Victoria, Australia (Hybrid)"
    assert logged_in.url == "https://www.linkedin.com/jobs/view/4012345678/"
    assert logged_in.easy_apply and logged_in.posted == "2 days ago"
    assert guest.url == "https://www.linkedin.com/jobs/view/4099999999/"
    assert (guest.company, guest.salary) == ("ShopCo", "A$65,000 - A$75,000")
    assert not guest.easy_apply


def test_linkedin_detail():
    detail = linkedin.parse_detail(read("linkedin_detail.html"))
    assert "Python and Docker needed." in detail["description"]
    assert detail["easy_apply"] is True
