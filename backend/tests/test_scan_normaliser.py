"""
Tests for the YAMLY Scanner Normaliser.

Covers all four normalizer methods (ZAP, Semgrep, Trivy, Gitleaks) with
realistic sample data mirroring the actual JSON structures each scanner emits.
"""

import pytest

from app.services.scanning.normaliser import ScanNormaliser


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def normaliser():
    return ScanNormaliser()


# -- ZAP sample -------------------------------------------------------------

ZAP_SAMPLE = {
    "site": [
        {
            "@name": "http://localhost:5000",
            "alerts": [
                {
                    "pluginid": "90020",
                    "alert": "Remote OS Command Injection",
                    "riskcode": "3",
                    "confidence": "2",
                    "desc": "<p>App allows raw command injection.</p>",
                    "instances": [
                        {
                            "uri": "http://localhost:5000/api/search?q=127.0.0.1",
                            "method": "GET",
                            "param": "q",
                            "attack": "127.0.0.1; cat /etc/passwd",
                            "evidence": "root:x:0:0",
                        }
                    ],
                    "solution": "<p>Sanitize inputs.</p>",
                    "cweid": "78",
                },
                {
                    "pluginid": "40018",
                    "alert": "SQL Injection",
                    "riskcode": "3",
                    "confidence": "3",
                    "desc": "<p>SQL Injection via concatenation.</p>",
                    "instances": [
                        {
                            "uri": "http://localhost:5000/api/users?id=1",
                            "method": "GET",
                            "param": "id",
                            "attack": "1' OR '1'='1",
                            "evidence": "admin",
                        }
                    ],
                    "solution": "<p>Use parameterized queries.</p>",
                    "cweid": "89",
                },
            ],
        }
    ]
}


# -- Semgrep sample ---------------------------------------------------------

SEMGREP_SAMPLE = {
    "results": [
        {
            "check_id": "rules.security.exec-injection",
            "path": "app/routes/search.js",
            "start": {"line": 42, "col": 5},
            "end": {"line": 42, "col": 60},
            "extra": {
                "severity": "ERROR",
                "message": "User-controlled input flows into exec() call",
                "lines": "exec('grep ' + req.query.q)",
                "metadata": {
                    "cwe": ["CWE-78: OS Command Injection"],
                    "confidence": "HIGH",
                },
            },
        },
        {
            "check_id": "rules.security.eval-usage",
            "path": "lib/utils.js",
            "start": {"line": 10, "col": 1},
            "end": {"line": 10, "col": 30},
            "extra": {
                "severity": "WARNING",
                "message": "Avoid using eval()",
                "lines": "eval(userInput)",
                "metadata": {
                    "cwe": "CWE-95: Eval Injection",
                    "confidence": "MEDIUM",
                },
            },
        },
    ]
}


# -- Trivy sample -----------------------------------------------------------

TRIVY_SAMPLE = {
    "Results": [
        {
            "Target": "package-lock.json",
            "Vulnerabilities": [
                {
                    "VulnerabilityID": "CVE-2021-3807",
                    "PkgName": "ansi-regex",
                    "InstalledVersion": "3.0.0",
                    "FixedVersion": "6.0.1",
                    "Severity": "HIGH",
                    "Title": "Inefficient Regular Expression Complexity",
                    "Description": "ansi-regex is vulnerable to ReDoS.",
                    "CweIDs": ["CWE-1333"],
                },
                {
                    "VulnerabilityID": "CVE-2023-45133",
                    "PkgName": "@babel/traverse",
                    "InstalledVersion": "7.15.4",
                    "FixedVersion": "7.23.2",
                    "Severity": "CRITICAL",
                    "Title": "Code injection via crafted code",
                    "Description": "Babel vulnerable to arbitrary code execution.",
                    "CweIDs": ["CWE-94"],
                },
            ],
        }
    ]
}


# -- Gitleaks sample --------------------------------------------------------

GITLEAKS_SAMPLE = [
    {
        "Description": "Generic API Key",
        "StartLine": 5,
        "EndLine": 5,
        "Match": "AKIAIOSFODNN7EXAMPLE",
        "File": ".env",
        "RuleID": "generic-api-key",
        "Commit": "a1b2c3d4e5f6g7h8",
    },
    {
        "Description": "AWS Secret Access Key",
        "StartLine": 12,
        "EndLine": 12,
        "Match": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        "File": "config/deploy.sh",
        "RuleID": "aws-secret-access-key",
        "Commit": "b2c3d4e5f6g7h8i9",
    },
]


# ---------------------------------------------------------------------------
# ZAP Tests
# ---------------------------------------------------------------------------

class TestNormalizeZap:
    def test_returns_one_finding_per_instance(self, normaliser):
        results = normaliser.normalize_zap(ZAP_SAMPLE, scan_id="scan-001")
        assert len(results) == 2

    def test_fields_populated_correctly(self, normaliser):
        results = normaliser.normalize_zap(ZAP_SAMPLE, scan_id="scan-001")
        cmd_inj = results[0]

        assert cmd_inj["tool"] == "zap"
        assert cmd_inj["scan_id"] == "scan-001"
        assert cmd_inj["severity"] == "HIGH"
        assert cmd_inj["cwe"] == "CWE-78"
        assert cmd_inj["url_path"] == "/api/search"
        assert cmd_inj["parameter"] == "q"
        assert cmd_inj["method"] == "GET"
        assert cmd_inj["attack"] == "127.0.0.1; cat /etc/passwd"
        assert cmd_inj["evidence"] == "root:x:0:0"
        assert cmd_inj["status"] == "PENDING"

    def test_html_stripped_from_description(self, normaliser):
        results = normaliser.normalize_zap(ZAP_SAMPLE, scan_id="scan-001")
        for r in results:
            assert "<p>" not in r["description"]
            assert "</p>" not in r["description"]

    def test_sql_injection_finding(self, normaliser):
        results = normaliser.normalize_zap(ZAP_SAMPLE, scan_id="scan-001")
        sqli = results[1]

        assert sqli["cwe"] == "CWE-89"
        assert sqli["parameter"] == "id"
        assert sqli["url_path"] == "/api/users"
        assert sqli["confidence"] == "HIGH"

    def test_empty_report(self, normaliser):
        assert normaliser.normalize_zap({}, scan_id="x") == []
        assert normaliser.normalize_zap({"site": []}, scan_id="x") == []

# ---------------------------------------------------------------------------
# Semgrep Tests
# ---------------------------------------------------------------------------

class TestNormalizeSemgrep:
    def test_returns_correct_count(self, normaliser):
        results = normaliser.normalize_semgrep(SEMGREP_SAMPLE, scan_id="sg-01")
        assert len(results) == 2

    def test_fields_mapped(self, normaliser):
        results = normaliser.normalize_semgrep(SEMGREP_SAMPLE, scan_id="sg-01")
        first = results[0]

        assert first["tool"] == "semgrep"
        assert first["severity"] == "HIGH"
        assert first["file_path"] == "app/routes/search.js"
        assert first["line"] == 42
        assert "CWE-78" in first["cwe"]
        assert first["confidence"] == "HIGH"

    def test_warning_maps_to_medium(self, normaliser):
        results = normaliser.normalize_semgrep(SEMGREP_SAMPLE, scan_id="sg-01")
        second = results[1]
        assert second["severity"] == "MEDIUM"

    def test_cwe_as_string_handled(self, normaliser):
        """Semgrep sometimes returns cwe as a string instead of a list."""
        results = normaliser.normalize_semgrep(SEMGREP_SAMPLE, scan_id="sg-01")
        second = results[1]
        assert second["cwe"] is not None

    def test_empty_report(self, normaliser):
        assert normaliser.normalize_semgrep({}, scan_id="x") == []
        assert normaliser.normalize_semgrep({"results": []}, scan_id="x") == []


# ---------------------------------------------------------------------------
# Trivy Tests
# ---------------------------------------------------------------------------

class TestNormalizeTrivy:
    def test_returns_correct_count(self, normaliser):
        results = normaliser.normalize_trivy(TRIVY_SAMPLE, scan_id="tv-01")
        assert len(results) == 2

    def test_critical_severity(self, normaliser):
        results = normaliser.normalize_trivy(TRIVY_SAMPLE, scan_id="tv-01")
        babel = results[1]
        assert babel["severity"] == "CRITICAL"

    def test_evidence_contains_package_info(self, normaliser):
        results = normaliser.normalize_trivy(TRIVY_SAMPLE, scan_id="tv-01")
        first = results[0]
        assert "ansi-regex" in first["evidence"]
        assert "3.0.0" in first["evidence"]
        assert "6.0.1" in first["evidence"]

    def test_cwe_mapping(self, normaliser):
        results = normaliser.normalize_trivy(TRIVY_SAMPLE, scan_id="tv-01")
        assert results[0]["cwe"] == "CWE-1333"
        assert results[1]["cwe"] == "CWE-94"

    def test_empty_report(self, normaliser):
        assert normaliser.normalize_trivy({}, scan_id="x") == []


# ---------------------------------------------------------------------------
# Gitleaks Tests
# ---------------------------------------------------------------------------

class TestNormalizeGitleaks:
    def test_returns_correct_count(self, normaliser):
        results = normaliser.normalize_gitleaks(GITLEAKS_SAMPLE, scan_id="gl-01")
        assert len(results) == 2

    def test_always_high_severity(self, normaliser):
        results = normaliser.normalize_gitleaks(GITLEAKS_SAMPLE, scan_id="gl-01")
        for r in results:
            assert r["severity"] == "HIGH"

    def test_cwe_798(self, normaliser):
        results = normaliser.normalize_gitleaks(GITLEAKS_SAMPLE, scan_id="gl-01")
        for r in results:
            assert r["cwe"] == "CWE-798"

    def test_secret_is_redacted_in_evidence(self, normaliser):
        results = normaliser.normalize_gitleaks(GITLEAKS_SAMPLE, scan_id="gl-01")
        first = results[0]
        # The full key "AKIAIOSFODNN7EXAMPLE" should NOT appear
        assert "AKIAIOSFODNN7EXAMPLE" not in first["evidence"]
        assert "****" in first["evidence"]

    def test_file_path_and_line(self, normaliser):
        results = normaliser.normalize_gitleaks(GITLEAKS_SAMPLE, scan_id="gl-01")
        assert results[0]["file_path"] == ".env"
        assert results[0]["line"] == 5
        assert results[1]["file_path"] == "config/deploy.sh"

    def test_empty_and_invalid(self, normaliser):
        assert normaliser.normalize_gitleaks([], scan_id="x") == []
        assert normaliser.normalize_gitleaks({}, scan_id="x") == []
