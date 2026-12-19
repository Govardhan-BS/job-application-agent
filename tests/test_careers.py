import json

from jobkit.careers import NOT_FOUND, find_careers_page, normalise, slugs


def fake_web(pages):
    """Stands in for http_get: {url: (final_url, body)}; anything else is a failed request."""
    return lambda url: pages.get(url)


def test_names_and_slugs():
    assert normalise("Culture Amp Pty Ltd") == "cultureamp"
    assert slugs("Culture Amp Pty Ltd") == ["cultureamp", "culture-amp"]
    assert slugs("Acme") == ["acme"]


def test_greenhouse_board_with_matching_name():
    web = fake_web({"https://boards-api.greenhouse.io/v1/boards/cultureamp":
                    ("", json.dumps({"name": "Culture Amp"}))})
    assert find_careers_page("Culture Amp", get=web) == "https://job-boards.greenhouse.io/cultureamp"


def test_board_with_a_different_company_name_is_rejected():
    web = fake_web({"https://boards-api.greenhouse.io/v1/boards/acme":
                    ("", json.dumps({"name": "Acme Rockets Inc"}))})
    assert find_careers_page("Acme", get=web) == NOT_FOUND


def test_workable_board():
    web = fake_web({"https://apply.workable.com/api/v1/widget/accounts/shopco":
                    ("", json.dumps({"name": "ShopCo"}))})
    assert find_careers_page("ShopCo Pty Ltd", get=web) == "https://apply.workable.com/shopco/"


def test_company_site_from_the_ad():
    ad = "Learn more at www.acme-tech.com.au or email jobs@recruiter.com"
    web = fake_web({"https://acme-tech.com.au/jobs":
                    ("https://acme-tech.com.au/jobs", "<h1>Join our team</h1> Open jobs")})
    assert find_careers_page("Acme Tech", ad, get=web) == "https://acme-tech.com.au/jobs"


def test_unrelated_domains_and_redirects_are_not_trusted():
    ad = "Apply via www.seek.com.au. Visit acmetech.com/careers"
    web = fake_web({
        "https://seek.com.au/careers": ("https://seek.com.au/careers", "careers"),
        "https://acmetech.com/careers": ("https://parked-domains.com/", "jobs jobs"),
    })
    assert find_careers_page("Acme Tech", ad, get=web) == NOT_FOUND


def test_page_that_is_not_about_jobs_is_rejected():
    web = fake_web({"https://acme.com/careers": ("https://acme.com/careers", "Page not found")})
    assert find_careers_page("Acme", "acme.com", get=web) == NOT_FOUND


def test_nothing_found():
    assert find_careers_page("Acme", "", get=fake_web({})) == NOT_FOUND
    assert find_careers_page("", "", get=fake_web({})) == NOT_FOUND
