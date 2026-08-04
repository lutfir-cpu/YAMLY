import yaml

from app.services.workflows import WorkflowGenerator


def test_generates_selected_jobs_and_artifact_contracts():
    workflow = WorkflowGenerator().generate(["gitleaks", "semgrep", "trivy"])
    parsed = yaml.safe_load(workflow)

    assert list(parsed["jobs"]) == ["semgrep", "trivy", "gitleaks"]
    assert "yamly-semgrep-report" in workflow
    assert "yamly-trivy-report" in workflow
    assert "aquasecurity/trivy-action@v0.36.0" in workflow
    assert "yamly-gitleaks-report" in workflow
    assert "yamly-zap-report" not in workflow
    assert parsed["on"]["pull_request"]["types"] == [
        "opened",
        "synchronize",
        "reopened",
    ]


def test_zap_requires_and_embeds_target_url():
    generator = WorkflowGenerator()
    try:
        generator.generate(["zap"])
        raise AssertionError("Expected missing ZAP target to fail")
    except ValueError as exc:
        assert "zap_target_url" in str(exc)

    workflow = generator.generate(["zap"], "https://staging.example.com")
    assert "https://staging.example.com" in workflow
    assert "docker compose up -d" in workflow
    assert "NETWORK_NAME=\"${PROJECT_NAME}_default\"" in workflow
    assert "curlimages/curl" in workflow
    assert "--network \"$NETWORK_NAME\"" in workflow
    assert "yamly-zap-output" in workflow
    assert "chmod -R 777" in workflow
    assert "yamly-zap-report" in workflow
    assert 'cp "$GITHUB_WORKSPACE/yamly-zap-output/yamly-zap.json" "$GITHUB_WORKSPACE/yamly-zap.json"' in workflow
    assert "path: yamly-zap.json" in workflow
    assert "yamly-zap.json" in workflow


def test_output_is_deterministic_and_rejects_duplicates():
    generator = WorkflowGenerator()
    assert generator.generate(["trivy", "semgrep"]) == generator.generate(
        ["semgrep", "trivy"]
    )
    try:
        generator.generate(["semgrep", "semgrep"])
        raise AssertionError("Expected duplicate scanner selection to fail")
    except ValueError as exc:
        assert "repeated" in str(exc)
