"""
YAMLY Scanner Normaliser
========================
Converts raw JSON outputs from security scanners (OWASP ZAP, Semgrep, Trivy,
Gitleaks) into the unified FindingSchema used across the YAMLY platform.
"""

import re
import uuid
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# Severity / confidence mapping helpers
# ---------------------------------------------------------------------------

# ZAP uses numeric risk codes: 0=Informational, 1=Low, 2=Medium, 3=High
_ZAP_RISK_MAP = {
    "0": "LOW",
    "1": "LOW",
    "2": "MEDIUM",
    "3": "HIGH",
}

_ZAP_CONFIDENCE_MAP = {
    "0": "LOW",       # False Positive
    "1": "LOW",
    "2": "MEDIUM",
    "3": "HIGH",
}

_SEMGREP_SEVERITY_MAP = {
    "ERROR": "HIGH",
    "WARNING": "MEDIUM",
    "INFO": "LOW",
}

_TRIVY_SEVERITY_MAP = {
    "CRITICAL": "CRITICAL",
    "HIGH": "HIGH",
    "MEDIUM": "MEDIUM",
    "LOW": "LOW",
    "UNKNOWN": "LOW",
}

_STRIP_HTML = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    """Remove HTML tags and collapse whitespace from scanner descriptions."""
    if not text:
        return ""
    clean = _STRIP_HTML.sub("", text)
    return " ".join(clean.split()).strip()


def _gen_id() -> str:
    """Generate a short unique finding ID."""
    return uuid.uuid4().hex[:12]


# ---------------------------------------------------------------------------
# ScanNormaliser
# ---------------------------------------------------------------------------


class ScanNormaliser:
    """Normalises raw scanner JSON into unified Finding dicts.

    Each ``normalize_*`` method accepts the raw JSON (parsed dict/list) from
    its respective scanner and a ``scan_id`` string, and returns a list of
    dicts matching the ``FindingSchema`` fields.
    """

    # ----- OWASP ZAP (DAST) ------------------------------------------------

    def normalize_zap(self, raw_json: dict, scan_id: str = "") -> list:
        """Parse OWASP ZAP JSON report.

        ZAP structure::

            { "site": [ { "alerts": [ { ..., "instances": [ ... ] } ] } ] }

        Each *alert* may contain multiple *instances* (unique URL+param combos).
        We emit one Finding per instance so the downstream Red Agent can target
        each individually.
        """
        findings: list[dict] = []

        for site in raw_json.get("site", []):
            for alert in site.get("alerts", []):
                cwe_raw = alert.get("cweid", "")
                cwe = f"CWE-{cwe_raw}" if cwe_raw else None

                severity = _ZAP_RISK_MAP.get(
                    str(alert.get("riskcode", "0")), "LOW"
                )
                confidence = _ZAP_CONFIDENCE_MAP.get(
                    str(alert.get("confidence", "1")), "LOW"
                )

                description = _strip_html(alert.get("desc", ""))
                solution = _strip_html(alert.get("solution", ""))
                alert_name = alert.get("alert", "")

                for inst in alert.get("instances", []):
                    uri = inst.get("uri", "")
                    parsed = urlparse(uri)
                    url_path = parsed.path or uri

                    findings.append(
                        {
                            "finding_id": _gen_id(),
                            "scan_id": scan_id,
                            "tool": "zap",
                            "severity": severity,
                            "file_path": None,
                            "line": None,
                            "url_path": url_path,
                            "parameter": inst.get("param"),
                            "method": inst.get("method"),
                            "attack": inst.get("attack"),
                            "cwe": cwe,
                            "description": f"{alert_name}: {description}",
                            "evidence": inst.get("evidence"),
                            "solution": solution,
                            "confidence": confidence,
                            "status": "PENDING",
                        }
                    )

        return findings

    # ----- Semgrep (SAST) --------------------------------------------------

    def normalize_semgrep(self, raw_json: dict, scan_id: str = "") -> list:
        """Parse Semgrep JSON report.

        Semgrep structure::

            { "results": [ { "check_id": ..., "path": ..., ... } ] }
        """
        findings: list[dict] = []

        for result in raw_json.get("results", []):
            extra = result.get("extra", {})
            metadata = extra.get("metadata", {})

            severity_raw = extra.get("severity", "INFO").upper()
            severity = _SEMGREP_SEVERITY_MAP.get(severity_raw, "LOW")

            cwe_list = metadata.get("cwe", [])
            if isinstance(cwe_list, str):
                cwe_list = [cwe_list]
            cwe = cwe_list[0] if cwe_list else None

            confidence_raw = metadata.get("confidence", "MEDIUM").upper()
            confidence = confidence_raw if confidence_raw in (
                "LOW", "MEDIUM", "HIGH"
            ) else "MEDIUM"

            description = extra.get("message", result.get("check_id", ""))
            evidence = extra.get("lines", "")

            findings.append(
                {
                    "finding_id": _gen_id(),
                    "scan_id": scan_id,
                    "tool": "semgrep",
                    "severity": severity,
                    "file_path": result.get("path", ""),
                    "line": result.get("start", {}).get("line"),
                    "url_path": None,
                    "parameter": None,
                    "method": None,
                    "attack": None,
                    "cwe": cwe,
                    "description": description,
                    "evidence": evidence,
                    "solution": None,
                    "confidence": confidence,
                    "status": "PENDING",
                }
            )

        return findings

    # ----- Trivy (SCA / Container) -----------------------------------------

    def normalize_trivy(self, raw_json: dict, scan_id: str = "") -> list:
        """Parse Trivy JSON report.

        Trivy structure::

            { "Results": [ { "Target": ..., "Vulnerabilities": [ ... ] } ] }
        """
        findings: list[dict] = []

        for target_block in raw_json.get("Results", []):
            target_file = target_block.get("Target", "")

            for vuln in target_block.get("Vulnerabilities", []):
                severity_raw = vuln.get("Severity", "UNKNOWN").upper()
                severity = _TRIVY_SEVERITY_MAP.get(severity_raw, "LOW")

                vuln_id = vuln.get("VulnerabilityID", "")
                pkg = vuln.get("PkgName", "")
                installed = vuln.get("InstalledVersion", "")
                fixed = vuln.get("FixedVersion", "")
                title = vuln.get("Title", "")
                desc = vuln.get("Description", "")

                cwe_list = vuln.get("CweIDs", [])
                cwe = cwe_list[0] if cwe_list else None

                description = (
                    f"{vuln_id}: {title}" if title else f"{vuln_id}: {desc}"
                )
                evidence = (
                    f"Package: {pkg} (installed: {installed}, "
                    f"fixed: {fixed})"
                    if pkg
                    else ""
                )

                findings.append(
                    {
                        "finding_id": _gen_id(),
                        "scan_id": scan_id,
                        "tool": "trivy",
                        "severity": severity,
                        "file_path": target_file,
                        "line": None,
                        "url_path": None,
                        "parameter": None,
                        "method": None,
                        "attack": None,
                        "cwe": cwe,
                        "description": description,
                        "evidence": evidence,
                        "solution": None,
                        "confidence": "HIGH",
                        "status": "PENDING",
                    }
                )

        return findings

    # ----- Gitleaks (Secret Detection) -------------------------------------

    def normalize_gitleaks(self, raw_json: list, scan_id: str = "") -> list:
        """Parse Gitleaks JSON report.

        Gitleaks structure::

            [ { "Description": ..., "File": ..., "StartLine": ..., ... } ]
        """
        findings: list[dict] = []

        if not isinstance(raw_json, list):
            return findings

        for leak in raw_json:
            description = leak.get("Description", "Hardcoded secret detected")
            file_path = leak.get("File", "")
            line = leak.get("StartLine")
            match_text = leak.get("Match", "")
            rule_id = leak.get("RuleID", "")
            commit = leak.get("Commit", "")

            evidence = f"Rule: {rule_id}"
            if commit:
                evidence += f", Commit: {commit[:8]}"
            if match_text:
                # Redact most of the secret, show only prefix
                redacted = (
                    match_text[:6] + "****" if len(match_text) > 6 else "****"
                )
                evidence += f", Match: {redacted}"

            findings.append(
                {
                    "finding_id": _gen_id(),
                    "scan_id": scan_id,
                    "tool": "gitleaks",
                    "severity": "HIGH",
                    "file_path": file_path,
                    "line": line,
                    "url_path": None,
                    "parameter": None,
                    "method": None,
                    "attack": None,
                    "cwe": "CWE-798",  # Use of Hard-coded Credentials
                    "description": description,
                    "evidence": evidence,
                    "solution": "Remove or rotate the exposed credential and "
                    "use environment variables or a secrets manager.",
                    "confidence": "HIGH",
                    "status": "PENDING",
                }
            )

        return findings
