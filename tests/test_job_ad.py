import pytest

from jobkit.job_ad import fetch, find_skills, parse_html, parse_text

LABELLED_AD = """Junior Software Engineer
Company: Acme Tech
Location: Melbourne VIC (hybrid)

You will build REST APIs in Python and Django, deployed with Docker on AWS.
"""

PLAIN_AD = """Graduate Developer
About Canva
We're growing our Sydney team. You'll write TypeScript and React daily.
About the role
Help us ship features. Experience with Postgres is a plus.
"""


def test_labelled_ad():
    job = parse_text(LABELLED_AD)
    assert job.title == "Junior Software Engineer"
    assert job.company == "Acme Tech"
    assert job.location == "Melbourne VIC (hybrid)"
    assert job.skills == ["Python", "Django", "AWS", "Docker", "REST"]


def test_unlabelled_ad_uses_headings_and_places():
    job = parse_text(PLAIN_AD)
    assert job.title == "Graduate Developer"
    assert job.company == "Canva"  # "About the role" must not count as a company
    assert job.location == "Sydney"
    assert job.skills == ["TypeScript", "React", "PostgreSQL"]  # Postgres -> PostgreSQL


@pytest.mark.parametrize("text, expected", [
    ("Strong JavaScript skills", ["JavaScript"]),          # not Java as well
    ("C++ and C# experience", ["C++", "C#"]),
    ("Node.js, Next.js.", ["Node.js", "Next.js"]),
    ("You react quickly and are a go-getter", []),         # ordinary words
    ("Golang or Rust", ["Rust", "Go"]),
    ("CI/CD pipelines", ["CI/CD"]),
])
def test_find_skills(text, expected):
    assert find_skills(text) == expected


def test_missing_fields_are_none():
    job = parse_text("We need someone who knows Git.\n" * 3 + "x" * 120)
    assert job.company is None and job.location is None
    assert job.skills == ["Git"]


JOB_PAGE = """<html><head><title>Jobs</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
  {"@type": "Organization", "name": "Site"},
  {"@type": "JobPosting", "title": "Software Engineering Intern",
   "hiringOrganization": {"@type": "Organization", "name": "Example Pty Ltd"},
   "jobLocation": [{"@type": "Place", "address": {"addressLocality": "Melbourne",
                                                 "addressRegion": "VIC"}}],
   "description": "<p>Work with <b>Python</b> and SQL.</p><ul><li>Git</li></ul>"}]}
</script><script>var menu = "Java";</script><style>.x{}</style></head>
<body><nav>Home | Jobs | Kotlin courses</nav><h1>Intern</h1></body></html>"""


def test_job_page_uses_structured_data():
    job = parse_html(JOB_PAGE, "https://example.com/job/1")
    assert job.title == "Software Engineering Intern"
    assert job.company == "Example Pty Ltd"
    assert job.location == "Melbourne, VIC"
    assert job.skills == ["Python", "SQL", "Git"]  # from the description, not menus or scripts
    assert job.url == "https://example.com/job/1"


def test_page_without_structured_data_falls_back_to_text():
    html = "<title>Job Application for Data Analyst at Acme | Jobs</title>"
    html += "<nav>Menu</nav><h1>Data Analyst</h1><p>Location: Perth</p><p>Tableau, SQL</p>"
    job = parse_html(html)
    assert job.title == "Data Analyst"
    assert job.company == "Acme"  # from the browser title
    assert job.location == "Perth"
    assert job.skills == ["SQL", "Tableau"]


@pytest.mark.parametrize("title, company", [
    ("Job Application for Intern at Acme", "Acme"),
    ("Developer at Coca-Cola - Careers", "Coca-Cola"),  # hyphen inside a name is kept
    ("Careers | Acme", None),
])
def test_company_from_browser_title(title, company):
    assert parse_html(f"<title>{title}</title><p>text</p>").company == company


def test_broken_json_ld_is_ignored():
    html = '<script type="application/ld+json">{not json</script><h1>Tester</h1>'
    assert parse_html(html).title == "Tester"


def test_fetch_only_allows_web_addresses():
    with pytest.raises(ValueError):
        fetch("file:///C:/Windows/win.ini")
