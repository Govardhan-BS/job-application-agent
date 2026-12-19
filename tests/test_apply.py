"""The apply assistant against a local fake application form in a real (headless) browser."""

import pytest
from playwright.sync_api import sync_playwright

from jobkit import apply as assistant
from jobkit import tracker
from jobkit.profile import EXAMPLE_PATH, load_profile
from jobkit.scrapers import Job

PROFILE = load_profile(EXAMPLE_PATH)

FORM = """<html><body><div role="dialog">
<div id="step1">
  <label for="fn">First name</label><input id="fn" required>
  <label for="em">Email address</label><input id="em" type="email">
  <label for="cv">Upload resume</label><input id="cv" type="file" style="display:none">
  <label for="yrs">How many years of Python experience do you have?</label><input id="yrs">
  <button onclick="document.getElementById('step1').hidden=true;document.getElementById('step2').hidden=false">Next</button>
</div>
<div id="step2" hidden>
  <label for="rights">Do you have the right to work in Australia?</label>
  <select id="rights"><option>Select an option</option><option>Yes</option><option>No</option></select>
  <fieldset><legend>Are you willing to work hybrid?</legend>
    <input type="radio" name="hy" id="h1"><label for="h1">Yes</label>
    <input type="radio" name="hy" id="h2"><label for="h2">No</label></fieldset>
  <button onclick="document.getElementById('step2').hidden=true;document.getElementById('step3').hidden=false">Review</button>
</div>
<div id="step3" hidden>
  <p>Please check your application.</p>
  <button aria-label="Submit application" onclick="document.body.dataset.submitted='yes'">Submit</button>
</div></div></body></html>"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page()
    page.set_content(FORM)
    yield page
    page.close()


@pytest.fixture
def files(tmp_path):
    cv, letter = tmp_path / "CV.pdf", tmp_path / "Cover_Letter.pdf"
    cv.write_bytes(b"%PDF cv")
    letter.write_bytes(b"%PDF letter")
    return {"cv": cv, "letter": letter}


class Answers:
    """Plays you at the keyboard: replies by matching words in each prompt."""

    def __init__(self, replies):
        self.replies, self.prompts = replies, []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return next((reply for words, reply in self.replies.items() if words in prompt.lower()), "")


def submitted(page):
    return page.evaluate("document.body.dataset.submitted") == "yes"


def test_form_is_filled_but_not_submitted_without_yes(page, files, tmp_path):
    you = Answers({"your answer": "3", "choose a number": "1", "submit this": "n"})
    result = assistant.run_form(page, "[role=dialog]", PROFILE, files, {}, you,
                                tmp_path / "answers.yaml")
    assert result == "declined"
    assert not submitted(page)
    assert page.input_value("#fn") == "Alex" and page.input_value("#em") == "alex@example.com"
    assert page.input_value("#yrs") == "3"
    assert page.eval_on_selector("#cv", "e => e.files[0].name") == "CV.pdf"
    assert page.input_value("#rights") == "Yes" and page.is_checked("#h1")


def test_form_is_submitted_after_yes_and_answers_are_reused(page, files, tmp_path, browser):
    path = tmp_path / "answers.yaml"
    you = Answers({"your answer": "3", "choose a number": "1", "submit this": "y"})
    assert assistant.run_form(page, "[role=dialog]", PROFILE, files, {}, you, path) == "submitted"
    assert submitted(page)
    saved = assistant.load_answers(path)
    assert saved["how many years of python experience do you have?"] == "3"

    second = browser.new_page()
    second.set_content(FORM)
    you_again = Answers({"submit this": "y"})
    assert assistant.run_form(second, "[role=dialog]", PROFILE, files, saved, you_again, path) == "submitted"
    assert not [p for p in you_again.prompts if "form asks" in p.lower() or "answer" in p.lower()]
    second.close()


def test_stuck_form_is_handed_back(browser, files, tmp_path):
    page = browser.new_page()
    page.set_content("<label for='x'>Anything</label><input id='x'><button>Next</button>")
    you = Answers({"your answer": "hello"})
    assert assistant.run_form(page, None, PROFILE, files, {}, you, tmp_path / "a.yaml") == "handover"
    page.close()


def test_known_answer_uses_profile_then_saved_answers():
    text = {"kind": "text", "label": "Mobile phone number", "options": []}
    assert assistant.known_answer(text, PROFILE, {}) == "+61 400 000 000"
    choice = {"kind": "select", "label": "Visa", "options": ["Select", "Citizen", "Student visa"]}
    assert assistant.known_answer(choice, PROFILE, {"visa": "student visa"}) == "Student visa"
    assert assistant.known_answer(choice, PROFILE, {"visa": "Gone option"}) is None


# --- the job-by-job loop, with fake browser pages ---

class FakePage:
    url = "https://jobs.example/1"

    def goto(self, url):
        self.url = url

    def title(self):
        return "Job"

    def inner_text(self, selector):
        return ""

    def close(self):
        pass


class FakeContext:
    def new_page(self):
        return FakePage()


def test_apply_loop_updates_tracker_and_respects_daily_limit(tmp_path):
    conn = tracker.connect(tmp_path / "jobs.db")
    jobs = [Job(f"Job {n}", "Acme", "Melbourne", f"https://jobs.example/{n}", "SEEK")
            for n in range(3)]
    tracker.add_jobs(conn, jobs, {j.key: (90, []) for j in jobs})
    docs = tmp_path / "docs"
    docs.mkdir()
    you = Answers({"apply?": "y", "applied?": "y"})
    counts = assistant.apply_to_jobs(conn, FakeContext(), PROFILE, lambda job: docs,
                                     min_score=60, limit=2, ask=you,
                                     answers_path=tmp_path / "a.yaml")
    assert counts == {"applied": 2, "skipped": 0}
    statuses = [j["status"] for j in tracker.get_jobs(conn)]
    assert statuses.count("Applied") == 2 and "New" in statuses
    conn.close()


def test_skip_marks_job_skipped(tmp_path):
    conn = tracker.connect(tmp_path / "jobs.db")
    job = Job("Job", "Acme", "Melbourne", "https://jobs.example/1", "SEEK")
    tracker.add_jobs(conn, [job], {job.key: (90, [])})
    counts = assistant.apply_to_jobs(conn, FakeContext(), PROFILE, lambda j: tmp_path,
                                     ask=lambda p: "s", answers_path=tmp_path / "a.yaml")
    assert counts["skipped"] == 1 and tracker.get_job(conn, 1)["status"] == "Skipped"
    conn.close()
