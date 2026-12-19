"""Apply assistant. You stay in charge:

- Easy Apply / Quick Apply: jobkit opens the form, uploads your tailored CV and cover letter,
  fills fields it knows (your profile and answers you gave before), asks you the rest, and
  clicks only Next / Continue / Review. At the submit button it shows a summary and clicks
  submit ONLY if you type y. Anything unexpected hands the window back to you.
- Other jobs: it opens the job (and careers page) with your documents ready; you apply and
  answer "Applied? (y/n)".
- A daily limit (default 10) caps applications per day. The tracker is updated as you go.
"""

import logging
import re
from pathlib import Path

import yaml

from jobkit import tracker
from jobkit.browser import wait_for_human
from jobkit.config import DATA_DIR

log = logging.getLogger(__name__)

ANSWERS_PATH = DATA_DIR / "answers.yaml"
DAILY_LIMIT = 10
SUBMIT = re.compile(r"\bsubmit\b", re.IGNORECASE)
NEXT = re.compile(r"^\s*(next|continue|review)\b", re.IGNORECASE)

# Where each site's own apply form starts: (apply button, form container or None for the page)
EASY_APPLY = {
    "LinkedIn": ("button.jobs-apply-button", "[role=dialog]"),
    "SEEK": ('[data-automation="job-detail-apply"]', None),
    "Indeed": ("#indeedApplyButton", None),
}

# Reads the current form step. Each field gets a data-jobkit number so Python can find it.
SCAN_JS = """(rootSelector) => {
  const scope = (rootSelector && document.querySelector(rootSelector)) || document.body;
  const visible = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const clean = (s) => (s || '').replace(/\\s+/g, ' ').trim();
  const legendOf = (e) => { const fs = e.closest('fieldset'); const l = fs && fs.querySelector('legend'); return l ? l.innerText : ''; };
  const labelOf = (e) => clean((e.labels && e.labels.length && e.labels[0].innerText)
      || e.getAttribute('aria-label') || legendOf(e) || e.placeholder || e.name);
  const fields = [], groups = {};
  scope.querySelectorAll('input, textarea, select').forEach((e, i) => {
    const kind = (e.getAttribute('type') || e.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset'].includes(kind)) return;
    if (kind !== 'file' && !visible(e)) return;  // file inputs often hide behind a styled button
    e.setAttribute('data-jobkit', i);
    if (kind === 'radio') {
      const key = e.name || ('r' + i);
      if (!groups[key]) {
        groups[key] = {kind: 'radio', label: clean(legendOf(e) || e.name), ids: [], options: [], value: ''};
        fields.push(groups[key]);
      }
      const option = clean((e.labels && e.labels.length && e.labels[0].innerText) || e.value);
      groups[key].ids.push(i); groups[key].options.push(option);
      if (e.checked) groups[key].value = option;
      return;
    }
    const f = {kind: kind, label: labelOf(e), ids: [i], options: [], value: ''};
    if (kind === 'select') {
      f.options = [...e.options].map((o) => clean(o.text));
      f.value = e.selectedIndex > 0 ? f.options[e.selectedIndex] : '';
    } else if (kind === 'checkbox') { f.value = e.checked ? 'yes' : ''; }
    else if (kind === 'file') { f.value = e.files.length ? 'file chosen' : ''; }
    else { f.value = e.value; }
    fields.push(f);
  });
  return fields;
}"""


def load_answers(path: Path = ANSWERS_PATH) -> dict:
    saved = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None
    return saved if isinstance(saved, dict) else {}


def save_answers(answers: dict, path: Path = ANSWERS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Your answers to application questions, reused next time. Edit freely.\n"
                    + yaml.safe_dump(answers, sort_keys=True, allow_unicode=True), encoding="utf-8")


def _key(label: str) -> str:
    return " ".join(label.lower().split())


def profile_facts(profile: dict) -> list[tuple[str, str]]:
    """(label pattern, value) pairs for fields every form asks."""
    first, _, last = profile["name"].partition(" ")
    links = profile.get("links") or {}
    facts = [(r"first name|given name", first), (r"last name|surname|family name", last),
             (r"full name|^name$|your name", profile["name"]), (r"e-?mail", profile.get("email")),
             (r"phone|mobile", profile.get("phone")), (r"city|suburb|location", profile.get("location")),
             (r"linkedin", links.get("linkedin")), (r"github", links.get("github")),
             (r"website|portfolio", links.get("website") or links.get("github"))]
    return [(pattern, str(value)) for pattern, value in facts if value]


def known_answer(field: dict, profile: dict, answers: dict) -> str | None:
    saved = answers.get(_key(field["label"]))
    if field["options"]:  # choices must still exist on this form
        match = next((o for o in field["options"] if saved and o.lower() == str(saved).lower()), None)
        return match
    if saved is not None:
        return str(saved)
    if field["kind"] in ("checkbox",):
        return None
    return next((value for pattern, value in profile_facts(profile)
                 if re.search(pattern, field["label"], re.IGNORECASE)), None)


def ask_field(field: dict, ask) -> str:
    """Ask you a question the form has; returns your answer ("" = leave blank)."""
    print(f"\nThe form asks: {field['label'] or '(unlabelled field)'}")
    if field["kind"] == "checkbox":
        return "yes" if ask("  Tick it? (y/n): ").strip().lower().startswith("y") else "no"
    if field["options"]:
        # A dropdown's first option is its "Select an option" placeholder: don't offer it.
        choices = field["options"][1:] if field["kind"] == "select" else field["options"]
        for number, option in enumerate(choices, start=1):
            print(f"  {number}. {option}")
        while True:
            answer = ask("  Choose a number (Enter = leave it for now): ").strip()
            if not answer:
                return ""
            if answer.isdigit() and 1 <= int(answer) <= len(choices):
                return choices[int(answer) - 1]
    return ask("  Your answer (Enter = leave blank): ").strip()


def _fill(page, field: dict, answer: str) -> None:
    first = page.locator(f'[data-jobkit="{field["ids"][0]}"]')
    if field["kind"] == "select":
        first.select_option(index=field["options"].index(answer))
    elif field["kind"] == "radio":
        page.locator(f'[data-jobkit="{field["ids"][field["options"].index(answer)]}"]').check()
    elif field["kind"] == "checkbox":
        if answer == "yes":
            first.check()
    else:
        first.fill(answer)


def fill_step(page, root, profile: dict, files: dict, answers: dict, ask,
              answers_path: Path = ANSWERS_PATH) -> list[tuple[str, str]]:
    """Fill every empty field on the current step; returns (label, value) for the summary."""
    filled = []
    for field in page.evaluate(SCAN_JS, root):
        if field["value"]:
            filled.append((field["label"], field["value"]))
            continue  # already filled (sites often pre-fill from your account)
        if field["kind"] == "file":
            which = "letter" if "cover" in field["label"].lower() else "cv"
            page.locator(f'[data-jobkit="{field["ids"][0]}"]').set_input_files(str(files[which]))
            filled.append((field["label"], Path(files[which]).name))
            continue
        answer = known_answer(field, profile, answers)
        if answer is None:
            answer = ask_field(field, ask)
            if field["label"]:
                answers[_key(field["label"])] = answer
                save_answers(answers, answers_path)
        if answer:
            _fill(page, field, answer)
        filled.append((field["label"], answer or "(left blank)"))
    return filled


def find_button(page, root, pattern):
    scope = page.locator(root).last if root else page
    buttons = scope.get_by_role("button", name=pattern)
    for i in range(buttons.count()):
        button = buttons.nth(i)
        if button.is_visible() and button.is_enabled():
            return button
    return None


def run_form(page, root, profile: dict, files: dict, answers: dict, ask,
             answers_path: Path = ANSWERS_PATH, max_steps: int = 12) -> str:
    """Walk a multi-step form. Returns 'submitted', 'declined' or 'handover'."""
    previous, summary = None, []
    for _ in range(max_steps):
        if not wait_for_human(page, ask):
            return "handover"
        summary += fill_step(page, root, profile, files, answers, ask, answers_path)
        fields = page.evaluate(SCAN_JS, root)
        submit = find_button(page, root, SUBMIT)
        if submit:  # checked before Next, so "Review and submit" is never clicked without you
            print("\nReady to submit. Filled in so far (check the browser window too):")
            for label, value in dict(summary).items():
                print(f"  {label or '(unlabelled)'}: {value}")
            if ask("\nSubmit this application? Type y to submit, anything else to stop: ").strip().lower() != "y":
                return "declined"
            submit.click()
            page.wait_for_timeout(2000)
            return "submitted"
        step = [(f["label"], f["kind"]) for f in fields]
        button = find_button(page, root, NEXT)
        if not button or step == previous:  # no way forward, or the form didn't move on
            return "handover"
        previous = step
        button.click()
        page.wait_for_timeout(1500)
    return "handover"


def start_easy_apply(context, page, job) -> object:
    """Open the site's own apply form; returns the page it is on (sometimes a new tab)."""
    selector, _ = EASY_APPLY[job["source"]]
    button = page.locator(selector).first
    try:
        with context.expect_page(timeout=5000) as new_tab:
            button.click()
        page = new_tab.value
    except Exception:  # no new tab: the form opened on the same page
        pass
    page.wait_for_load_state()
    return page


def apply_to_jobs(conn, context, profile: dict, prepare_docs, min_score: int = 60,
                  limit: int = DAILY_LIMIT, ask=input, answers_path: Path = ANSWERS_PATH) -> dict:
    """Go through matching jobs one by one. prepare_docs(job) -> docs folder (makes them if
    needed). Returns counts for the summary."""
    counts = {"applied": 0, "skipped": 0}
    answers = load_answers(answers_path)
    for job in tracker.get_jobs(conn, min_score, ["New", "Docs prepared", "Ready to apply"]):
        if tracker.applied_today(conn) >= limit:
            print(f"\nDaily limit of {limit} applications reached. See you tomorrow.")
            break
        print(f"\n[{job['id']}] {job['title']} at {job['company']} ({job['location']})"
              f"\n    Match {job['match_score'] if job['match_score'] is not None else '?'}%"
              f"  Missing: {job['missing_skills'] or '-'}"
              f"  {'Easy Apply' if job['easy_apply'] else 'External'}  {job['url']}")
        choice = ask("Apply? y = yes, s = skip for good, Enter = later, q = quit: ").strip().lower()
        if choice == "q":
            break
        if choice == "s":
            tracker.update(conn, job["id"], status="Skipped")
            counts["skipped"] += 1
            continue
        if choice != "y":
            continue

        folder = Path(prepare_docs(job))
        files = {"cv": folder / "CV.pdf", "letter": folder / "Cover_Letter.pdf"}
        tracker.update(conn, job["id"], status="Ready to apply", docs_folder=str(folder))
        page = context.new_page()
        page.goto(job["url"])
        result = "handover"
        if job["easy_apply"] and job["source"] in EASY_APPLY and wait_for_human(page, ask):
            try:
                form = start_easy_apply(context, page, job)
                result = run_form(form, EASY_APPLY[job["source"]][1], profile, files, answers,
                                  ask, answers_path)
            except Exception as error:  # a changed form must not crash the whole session
                log.error("Easy Apply failed for job %s: %s", job["id"], error)
                print(f"  The form didn't go as expected ({error}). It's yours in the window.")
        else:
            if job["careers_page"].startswith("http"):
                context.new_page().goto(job["careers_page"])
            print(f"  Your documents: {folder}\n  Apply in the browser window yourself.")

        if result == "submitted":
            applied = True
            print("  Submitted.")
        else:
            applied = ask("  Applied? (y/n): ").strip().lower().startswith("y")
        if applied:
            tracker.update(conn, job["id"], status="Applied", date_applied=tracker.today())
            counts["applied"] += 1
        page.close()
    return counts
