import pytest

from jobkit.browser import SITES, login, looks_blocked, wait_for_human


def fake_input(*answers):
    answers = iter(answers)
    return lambda prompt="": next(answers)


class FakePage:
    """Has only what jobkit may use: no fill(), type() or click(), so any typing would crash."""

    def __init__(self, pages):
        self._pages = iter(pages)  # (url, title, text) shown on each check
        self.url, self._title, self._text = next(self._pages)
        self.visited, self.closed = [], False

    def goto(self, url):
        self.visited.append(url)

    def title(self):
        return self._title

    def inner_text(self, selector):
        current = self._text
        self.url, self._title, self._text = next(self._pages, (self.url, self._title, self._text))
        return current

    def close(self):
        self.closed = True


class FakeContext:
    def __init__(self):
        self.pages = []

    def new_page(self):
        self.pages.append(FakePage([("about:blank", "", "")]))
        return self.pages[-1]


OK_PAGE = ("https://www.seek.com.au/jobs", "Python Jobs in Melbourne - SEEK", "120 jobs found")
CLOUDFLARE = ("https://www.seek.com.au/", "Attention Required! | Cloudflare",
              "Sorry, you have been blocked")


@pytest.mark.parametrize("url, title, text", [
    CLOUDFLARE,                                                         # seen on SEEK in testing
    ("https://www.indeed.com/jobs", "Just a moment...", "Checking your browser"),
    ("https://www.linkedin.com/checkpoint/challenge/abc", "Security Verification", ""),
    ("https://au.indeed.com/jobs", "Indeed", "Please verify you are a human"),
    ("https://example.com", "hCaptcha", ""),
    ("https://secure.indeed.com/auth", "Blocked - Indeed.com", ""),           # seen on Indeed
])
def test_block_pages_are_detected(url, title, text):
    assert looks_blocked(url, title, text)


def test_normal_pages_are_not_blocked():
    assert not looks_blocked(*OK_PAGE)
    assert not looks_blocked("https://au.indeed.com/viewjob?jk=1", "Junior Developer - Indeed",
                             "Build web apps that pass the security review")


def test_wait_for_human_pauses_until_page_is_clear():
    page = FakePage([CLOUDFLARE, CLOUDFLARE, OK_PAGE])
    prompts = []
    assert wait_for_human(page, lambda p: prompts.append(p) or "")
    assert len(prompts) == 2  # asked while blocked, carried on once the page was normal


def test_wait_for_human_can_be_stopped():
    assert not wait_for_human(FakePage([CLOUDFLARE]), fake_input("q"))


def test_normal_page_does_not_pause():
    assert wait_for_human(FakePage([OK_PAGE]), fake_input())  # no answers needed


def test_login_only_opens_pages_and_waits():
    context = FakeContext()
    done = login(context, ["seek", "linkedin"], fake_input("", "s"))
    assert done == ["seek"]  # linkedin was skipped
    assert [p.visited for p in context.pages] == [[SITES["seek"][0]], [SITES["linkedin"][0]]]
    assert all(p.closed for p in context.pages)
