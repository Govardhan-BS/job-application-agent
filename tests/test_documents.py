from types import SimpleNamespace

import pytest
from docx import Document

from jobkit.documents import Entry, Tailored, folder_name, generate_documents, tailor
from jobkit.profile import EXAMPLE_PATH, load_profile

PROFILE = load_profile(EXAMPLE_PATH)
JOB = {"title": "Junior Developer (Python)", "company": "Acme Pty Ltd",
       "description": "Python, Flask and AWS.", "url": "https://example.com/job/1"}


class FakeClaude:
    """Stands in for anthropic.Anthropic(): records the request, returns a canned answer."""

    def __init__(self, answer, stop_reason="end_turn"):
        self.requests = []
        parse = lambda **request: (self.requests.append(request) or
                                   SimpleNamespace(parsed_output=answer, stop_reason=stop_reason))
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=parse))


ANSWER = Tailored(
    summary="Student developer with Python and Flask experience.",
    skills=["Python", "Flask", "Kubernetes"],               # Kubernetes isn't in the profile
    experience=[Entry(index=0, bullets=["Automated weekly reports with Python."]),
                Entry(index=7, bullets=["Made-up job"])],    # no such entry
    projects=[Entry(index=0, bullets=["Built a Flask study planner."])],
    cover_letter=["I'd like to apply for the Junior Developer role.", "Thank you."],
)


def test_tailor_keeps_only_facts_from_the_profile():
    client = FakeClaude(ANSWER.model_copy(deep=True))
    result = tailor(PROFILE, JOB, client)
    assert result.skills == ["Python", "Flask"]
    assert [e.index for e in result.experience] == [0]
    request = client.requests[0]
    assert request["model"] == "claude-opus-5-5" and request["output_format"] is Tailored
    assert "<job_ad>" in request["messages"][0]["content"]  # ad is fenced off as data


def test_refusal_is_an_error():
    with pytest.raises(RuntimeError, match="declined"):
        tailor(PROFILE, JOB, FakeClaude(None, stop_reason="refusal"))


def test_folder_name():
    assert folder_name("Acme Pty Ltd", "Junior Dev (Python)") == "Acme-Pty-Ltd_Junior-Dev-Python"


def test_generate_documents_writes_docx_and_pdf(tmp_path):
    folder = generate_documents(PROFILE, JOB, FakeClaude(ANSWER.model_copy(deep=True)), tmp_path)
    assert folder == tmp_path / "Acme-Pty-Ltd_Junior-Developer-Python"
    names = {p.name for p in folder.iterdir()}
    assert names == {"CV.docx", "CV.pdf", "Cover_Letter.docx", "Cover_Letter.pdf", "job_ad.txt"}
    cv_text = "\n".join(p.text for p in Document(folder / "CV.docx").paragraphs)
    assert "Alex Example" in cv_text
    assert "IT Support Assistant (part-time), Example Library" in cv_text  # from the profile
    assert "Made-up job" not in cv_text
    letter = "\n".join(p.text for p in Document(folder / "Cover_Letter.docx").paragraphs)
    assert "Dear Hiring Manager," in letter and "Re: Junior Developer (Python)" in letter
    assert (folder / "CV.pdf").read_bytes().startswith(b"%PDF")


def test_api_errors_become_clear_messages():
    import anthropic
    import httpx2

    class Failing:
        def __init__(self, error):
            def parse(**request):
                raise error
            self.beta = SimpleNamespace(messages=SimpleNamespace(parse=parse))

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    bad_key = anthropic.AuthenticationError(
        "invalid x-api-key", response=httpx2.Response(401, request=request), body=None)
    with pytest.raises(RuntimeError, match="Check the key in .env"):
        tailor(PROFILE, JOB, Failing(bad_key))
    offline = anthropic.APIConnectionError(request=request)
    with pytest.raises(RuntimeError, match="internet connection"):
        tailor(PROFILE, JOB, Failing(offline))
