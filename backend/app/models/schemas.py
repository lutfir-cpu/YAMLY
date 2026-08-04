"""Pydantic contracts shared by YAMLY controllers and services."""

from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, model_validator


class GitHubConnectionRequest(BaseModel):
    pat: SecretStr


class GitHubConnectionResponse(BaseModel):
    configured: bool
    connected: bool
    github_login: str | None = None


class RepoCreate(BaseModel):
    github_url: str
    description: str | None = ""


class SelectedContextRequest(BaseModel):
    pull_number: int


class RepoPollingRequest(BaseModel):
    enabled: bool


class RepoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    github_url: str
    default_branch: str | None = None
    last_selected_pull_number: int | None = None
    last_selected_pull_title: str | None = None
    last_selected_source_branch: str | None = None
    last_selected_target_branch: str | None = None
    workflow_configured: bool = False
    workflow_tools: list[str] = Field(default_factory=list)
    polling_enabled: bool = True
    description: str
    scan_count: int = 0
    finding_count: int = 0
    last_scan_ingested_at: datetime | None = None
    severity_breakdown: dict[str, int] = Field(
        default_factory=lambda: {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "medium_low": 0,
            "total": 0,
        }
    )
    latest_pr_review_summary: str | None = None
    latest_pr_review_security_finding: str | None = None
    latest_pr_review_feedback: str | None = None
    latest_pr_review_stale: bool = False


class PullRequestResponse(BaseModel):
    number: int
    title: str
    source_branch: str
    target_branch: str
    head_sha: str
    updated_at: datetime


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scan_run_id: int
    tool: str
    severity: str
    confidence: str
    file_path: str | None = None
    line: int | None = None
    url_path: str | None = None
    parameter: str | None = None
    method: str | None = None
    attack: str | None = None
    cwe: str | None = None
    description: str
    evidence: str | None = None
    solution: str | None = None
    status: str
    created_at: datetime
    attack_attempts_count: int = 0
    patch_attempts_count: int = 0


class FindingsPageResponse(BaseModel):
    items: list[FindingResponse]
    total: int
    limit: int
    offset: int
    has_more: bool
    available_tools: list[str] = Field(default_factory=list)
    severity_breakdown: dict[str, int] = Field(default_factory=dict)


class AttackAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_id: int
    try_number: int
    max_tries: int
    payload: str
    stdout: str
    stderr: str
    exit_code: int | None = None
    is_exploitable: bool
    outcome: str
    created_at: datetime


class PatchAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_id: int
    try_number: int
    max_tries: int
    proposed_patch: str
    syntax_valid: bool
    verification_result: str
    escalated_to_human: bool
    log_output: str
    created_at: datetime


class ScanRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repository_id: int
    scanner_name: str
    status: str
    findings_count: int
    pull_number: int | None = None
    pull_title: str | None = None
    source_branch: str | None = None
    target_branch: str | None = None
    head_sha: str | None = None
    workflow_run_id: int | None = None
    workflow_run_attempt: int | None = None
    created_at: datetime


class IngestRequest(BaseModel):
    pull_number: int = Field(gt=0)


class IngestedReport(BaseModel):
    scanner: str
    artifact_id: int
    scan_run_id: int


class IngestError(BaseModel):
    artifact_id: int | None = None
    scanner: str | None = None
    detail: str


class IngestResponse(BaseModel):
    pull_number: int
    workflow_run_id: int
    workflow_run_attempt: int
    head_sha: str
    accepted: list[IngestedReport]
    skipped: list[IngestedReport]
    errors: list[IngestError]


class PollingSettingsUpdate(BaseModel):
    enabled: bool | None = None
    interval_minutes: float | None = Field(default=None, ge=0.5)


class PollingSettingsResponse(BaseModel):
    enabled: bool
    interval_minutes: float
    last_checked_at: datetime | None


class PollingCheckError(BaseModel):
    repository_id: int
    pull_number: int | None = None
    detail: str


class NewScanResult(BaseModel):
    repository_id: int
    pull_number: int
    reports_ingested: int


class PollingCheckResponse(BaseModel):
    performed: bool
    enabled: bool
    checked_at: datetime | None
    repositories_checked: int = 0
    pull_requests_checked: int = 0
    pending_pull_requests: int = 0
    reports_ingested: int = 0
    reports_skipped: int = 0
    new_results: list[NewScanResult] = Field(default_factory=list)
    errors: list[PollingCheckError] = Field(default_factory=list)


RiskLevel = Literal["low", "medium", "high", "critical"]
Verdict = Literal["approve", "comment", "request_changes"]


class ReviewRequest(BaseModel):
    diff: str = Field(min_length=1)
    changed_files: list[str] = Field(default_factory=list)
    repo_url: str | None = None
    pr_number: int | None = None
    pr_title: str | None = None
    target_branch: str | None = None
    source_branch: str | None = None


class GitHubReviewRequest(BaseModel):
    post_comment: bool = True


class ReviewResult(BaseModel):
    summary: str
    security_summary: str = ""
    risk_level: RiskLevel
    verdict: Verdict
    feedback: str
    recommended_actions: list[str] = Field(default_factory=list)
    findings_considered: int = 0


class GitHubReviewResponse(BaseModel):
    review: ReviewResult
    comment_url: str | None = None
    comment_error: str | None = None


class WorkflowRequest(BaseModel):
    scanners: list[Literal["semgrep", "trivy", "gitleaks", "zap"]]
    zap_target_url: AnyHttpUrl | None = None

    @model_validator(mode="after")
    def validate_selection(self):
        if not self.scanners:
            raise ValueError("Select at least one scanner")
        if len(self.scanners) != len(set(self.scanners)):
            raise ValueError("Scanner names must not be repeated")
        if "zap" in self.scanners and self.zap_target_url is None:
            raise ValueError("zap_target_url is required when ZAP is selected")
        return self


class FindingSchema(BaseModel):
    finding_id: str
    scan_id: str
    tool: str
    severity: str
    file_path: str | None = None
    line: int | None = None
    url_path: str | None = None
    parameter: str | None = None
    method: str | None = None
    attack: str | None = None
    cwe: str | None = None
    description: str
    evidence: str | None = None
    solution: str | None = None
    confidence: str | None = "MEDIUM"
    status: str = "PENDING"


class FeedbackSchema(BaseModel):
    feedback_id: str
    finding_id: str
    source_agent: str
    verdict: str
    verdict_message: str
    priority: str
    fix_steps: str
    status: str


class AttackAttemptSchema(BaseModel):
    attempt_id: str
    finding_id: str
    try_number: int
    max_tries: int
    outcome: str
    log_ref: str


class PatchAttemptSchema(BaseModel):
    patch_id: str
    finding_id: str
    try_number: int
    max_tries: int
    verification_result: str
    escalated_to_human: bool
    proposed_patch_ref: str
    log_ref: str
