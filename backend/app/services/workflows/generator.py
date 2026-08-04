"""Deterministic GitHub Actions workflow generation for YAMLY scanners."""

from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined


SUPPORTED_SCANNERS = ("semgrep", "trivy", "gitleaks", "zap")


class WorkflowGenerator:
    def __init__(self, templates_dir=None):
        directory = templates_dir or Path(__file__).with_name("templates")
        self.env = Environment(
            loader=FileSystemLoader(directory),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )

    def generate(self, scanners: list[str], zap_target_url: str | None = None) -> str:
        if not scanners:
            raise ValueError("Select at least one scanner")
        if len(scanners) != len(set(scanners)):
            raise ValueError("Scanner names must not be repeated")

        unsupported = sorted(set(scanners) - set(SUPPORTED_SCANNERS))
        if unsupported:
            raise ValueError(f"Unsupported scanners: {', '.join(unsupported)}")
        if "zap" in scanners and not zap_target_url:
            raise ValueError("zap_target_url is required when ZAP is selected")

        selected = [scanner for scanner in SUPPORTED_SCANNERS if scanner in scanners]
        rendered = self.env.get_template("security.yml.j2").render(
            scanners=selected,
            zap_target_url=zap_target_url,
        )
        yaml.safe_load(rendered)
        return rendered
