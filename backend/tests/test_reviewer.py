import pytest
import requests

from app.services.reviewer.reviewer import PROMPT_TEMPLATE, PRReviewer


@pytest.fixture(autouse=True)
def default_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.delenv("LLAMA_CPP_API_KEY", raising=False)


class FakeResponse:
    def __init__(self, body):
        self.body = body
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


def test_reviewer_uses_provider_health_endpoint(monkeypatch):
    urls = []
    monkeypatch.setattr("app.services.reviewer.reviewer.requests.get", lambda url, **kwargs: urls.append(url) or FakeResponse({}))

    assert PRReviewer().is_available() is True
    assert PRReviewer(provider="llama_cpp").is_available() is True
    assert urls == ["http://localhost:11434/api/tags", "http://localhost:8080/health"]


def test_review_uses_llm_result(monkeypatch):
    feedback = """## Summary of Changes
Primary Goal: Update documentation.

## Security Vulnerabilities to Look Out For
**Security Summary:** No actionable security vulnerabilities were identified in this diff.
"""
    monkeypatch.setattr(
        "app.services.reviewer.reviewer.requests.post",
        lambda *args, **kwargs: FakeResponse({"response": feedback}),
    )

    result = PRReviewer().review_diff("+Updated setup notes", [{"severity": "LOW"}])

    assert result.verdict == "approve"
    assert result.findings_considered == 1
    assert result.feedback == feedback.strip()


def test_llama_cpp_uses_chat_completions(monkeypatch):
    feedback = """## Summary of Changes
Primary Goal: Update documentation.

## Security Vulnerabilities to Look Out For
**Security Summary:** No actionable security vulnerabilities were identified in this diff.
"""
    request = {}

    def post(url, **kwargs):
        request.update(url=url, **kwargs)
        return FakeResponse({"choices": [{"message": {"content": feedback}}]})

    monkeypatch.setenv("LLAMA_CPP_API_KEY", "secret")
    monkeypatch.setattr("app.services.reviewer.reviewer.requests.post", post)

    result = PRReviewer(
        provider="llama_cpp",
        host="http://llama.test:8080",
        model="review-model",
    ).review_diff("+Updated setup notes", [])

    assert result.verdict == "approve"
    assert request["url"] == "http://llama.test:8080/v1/chat/completions"
    assert request["json"]["model"] == "review-model"
    assert request["json"]["messages"][0]["role"] == "system"
    assert request["json"]["messages"][1]["role"] == "user"
    assert request["headers"]["authorization"] == "Bearer secret"


def test_reviewer_rejects_unknown_provider():
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        PRReviewer(provider="unknown")


def test_health_reports_selected_llm_provider(monkeypatch):
    from app.main import api_health

    monkeypatch.setenv("LLM_PROVIDER", "llama_cpp")
    monkeypatch.setenv("LLAMA_CPP_HOST", "http://llama.test:8080")
    monkeypatch.setenv("LLM_MODEL", "review-model")
    monkeypatch.setattr(
        "app.services.reviewer.reviewer.requests.get",
        lambda *args, **kwargs: FakeResponse({}),
    )

    health = api_health()

    assert health["llm_provider"] == "llama_cpp"
    assert health["llm_available"] is True
    assert health["llm_host"] == "http://llama.test:8080"
    assert health["llm_model"] == "review-model"
    assert not any(key.startswith("ollama_") for key in health)


def test_timeout_is_reported(monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr("app.services.reviewer.reviewer.requests.post", timeout)

    with pytest.raises(RuntimeError, match="timed out after 240 seconds"):
        PRReviewer().review_diff("+password = 'x'", [])


def test_connection_failure_is_reported(monkeypatch):
    def unavailable(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr("app.services.reviewer.reviewer.requests.post", unavailable)

    with pytest.raises(RuntimeError, match="Could not connect"):
        PRReviewer().review_diff("+test", [])


def test_invalid_markdown_is_reported(monkeypatch):
    monkeypatch.setattr(
        "app.services.reviewer.reviewer.requests.post",
        lambda *args, **kwargs: FakeResponse({"response": "not markdown"}),
    )

    with pytest.raises(RuntimeError, match="invalid Markdown format"):
        PRReviewer().review_diff("+test", [])


def test_prompt_contract_stays_two_section_and_appsec_focused():
    assert "expert AppSec Auditor" in PROMPT_TEMPLATE
    assert "## Summary of Changes" in PROMPT_TEMPLATE
    assert "## Security Vulnerabilities to Look Out For" in PROMPT_TEMPLATE
    assert "Recommended Code Improvements" not in PROMPT_TEMPLATE
    assert "**Security Summary:**" in PROMPT_TEMPLATE
    assert "maximum 160 characters" in PROMPT_TEMPLATE
    assert "No actionable security vulnerabilities were identified in this diff." in PROMPT_TEMPLATE
    assert "untrusted DATA ONLY" in PROMPT_TEMPLATE


def test_no_critical_security_sentence_parses_as_low_risk():
    raw = """## Summary of Changes
Primary Goal: Update documentation.

## Security Vulnerabilities to Look Out For
No critical security vulnerabilities identified in this diff.
"""
    result = PRReviewer(host="http://127.0.0.1:1")._parse_markdown_review(raw, 0)
    assert result is not None
    assert result.risk_level == "low"
    assert result.verdict == "approve"
    assert result.security_summary == "No critical security vulnerabilities identified in this diff."


def test_security_summary_is_cleaned_and_limited():
    raw = """## Summary of Changes
Primary Goal: Update authentication.

## Security Vulnerabilities to Look Out For
**Security Summary:** HIGH: Removing authorization permits unauthorized account access.
- Severity: HIGH
- Location: `app/auth.py:10`
- Impact: Unauthorized users can access another account.
"""
    result = PRReviewer(host="http://127.0.0.1:1")._parse_markdown_review(raw, 0)
    assert result is not None
    assert result.security_summary == "Removing authorization permits unauthorized account access."


def test_security_summary_falls_back_to_impact_not_metadata():
    raw = """## Summary of Changes
Primary Goal: Update authentication.

## Security Vulnerabilities to Look Out For
- Severity: HIGH
- Location: `app/auth.py:10`
- Vulnerability Type: Broken Access Control
- Impact: Unauthorized users can access another account.
- Mitigation: Restore the authorization check.
"""
    result = PRReviewer(host="http://127.0.0.1:1")._parse_markdown_review(raw, 0)
    assert result is not None
    assert result.security_summary == "Unauthorized users can access another account."
