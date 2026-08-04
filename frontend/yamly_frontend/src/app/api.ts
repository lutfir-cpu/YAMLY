const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export interface GitHubConnection {
  configured: boolean;
  connected: boolean;
  github_login: string | null;
}

export interface Repository {
  id: number;
  name: string;
  github_url: string;
  default_branch: string | null;
  last_selected_pull_number: number | null;
  last_selected_pull_title: string | null;
  last_selected_source_branch: string | null;
  last_selected_target_branch: string | null;
  workflow_configured: boolean;
  workflow_tools: string[];
  polling_enabled: boolean;
  description: string;
  scan_count: number;
  finding_count: number;
  last_scan_ingested_at: string | null;
  severity_breakdown: {
    critical: number;
    high: number;
    medium: number;
    low: number;
    medium_low: number;
    total: number;
  };
  latest_pr_review_summary: string | null;
  latest_pr_review_security_finding: string | null;
  latest_pr_review_feedback: string | null;
  latest_pr_review_stale: boolean;
}

export interface DashboardSummary {
  totals: { repositories: number; scans: number; findings: number };
  severity_breakdown: Record<"CRITICAL" | "HIGH" | "MEDIUM" | "LOW", number>;
  status_breakdown: Record<"PENDING" | "EXPLOIT_CONFIRMED" | "PATCHED" | "FALSE_POSITIVE", number>;
  recent_scans: ScanRun[];
}

export interface ScanRun {
  id: number;
  repository_id: number;
  scanner_name: string;
  status: string;
  findings_count: number;
  pull_number: number | null;
  pull_title: string | null;
  source_branch: string | null;
  target_branch: string | null;
  head_sha: string | null;
  workflow_run_id: number | null;
  workflow_run_attempt: number | null;
  created_at: string;
}

export interface PullRequestSummary {
  number: number;
  title: string;
  source_branch: string;
  target_branch: string;
  head_sha: string;
  updated_at: string;
}

export interface Finding {
  id: number;
  scan_run_id: number;
  tool: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  confidence: string;
  file_path: string | null;
  line: number | null;
  url_path: string | null;
  parameter: string | null;
  method: string | null;
  attack: string | null;
  cwe: string | null;
  description: string;
  evidence: string | null;
  solution: string | null;
  status: "PENDING" | "EXPLOIT_CONFIRMED" | "PATCHED" | "FALSE_POSITIVE";
  created_at: string;
  attack_attempts_count: number;
  patch_attempts_count: number;
}

export interface FindingsPage {
  items: Finding[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  available_tools: string[];
  severity_breakdown: Record<"critical" | "high" | "medium" | "low", number>;
}

export interface FindingFilters {
  tool?: string;
  severity?: Finding["severity"];
  status?: Finding["status"];
  keyword?: string;
  limit?: number;
  offset?: number;
}

export interface IngestResponse {
  pull_number: number;
  workflow_run_id: number;
  workflow_run_attempt: number;
  head_sha: string;
  accepted: { scanner: string; artifact_id: number; scan_run_id: number }[];
  skipped: { scanner: string; artifact_id: number; scan_run_id: number }[];
  errors: { artifact_id: number | null; scanner: string | null; detail: string }[];
}

export interface PollingSettings {
  enabled: boolean;
  interval_minutes: number;
  last_checked_at: string | null;
}

export interface PollingCheckResult {
  performed: boolean;
  enabled: boolean;
  checked_at: string | null;
  repositories_checked: number;
  pull_requests_checked: number;
  pending_pull_requests: number;
  reports_ingested: number;
  reports_skipped: number;
  new_results: { repository_id: number; pull_number: number; reports_ingested: number }[];
  errors: { repository_id: number; pull_number: number | null; detail: string }[];
}

export interface WorkflowPayload {
  scanners: ("semgrep" | "trivy" | "gitleaks" | "zap")[];
  zap_target_url?: string;
}

export interface WorkflowPreview {
  path: string;
  workflow: string;
}

export interface WorkflowInstallResult {
  status: "created" | "updated" | "unchanged";
  path: string;
  branch: string;
  commit_sha?: string;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}`;
    const text = await response.text();
    if (text) {
      try {
        const body = JSON.parse(text);
        message = typeof body?.detail === "string"
          ? body.detail
          : JSON.stringify(body?.detail ?? body) || message;
      } catch {
        message = text;
      }
    }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const api = {
  connection: () => request<GitHubConnection>("/api/github/connection"),
  connectGitHub: (pat: string) =>
    request<GitHubConnection>("/api/github/connection", {
      method: "POST",
      body: JSON.stringify({ pat }),
    }),
  repositories: () => request<Repository[]>("/api/repos/"),
  repository: (repoId: number) => request<Repository>(`/api/repos/${repoId}`),
  createRepository: (github_url: string, description: string) =>
    request<Repository>("/api/repos/", {
      method: "POST",
      body: JSON.stringify({ github_url, description }),
    }),
  deleteRepository: (repoId: number) =>
    request<void>(`/api/repos/${repoId}`, { method: "DELETE" }),
  updateRepositoryPolling: (repoId: number, enabled: boolean) =>
    request<Repository>(`/api/repos/${repoId}/polling`, {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    }),
  dashboard: () => request<DashboardSummary>("/api/dashboard/summary"),
  previewWorkflow: (repoId: number, payload: WorkflowPayload) =>
    request<WorkflowPreview>(`/api/repos/${repoId}/workflow/preview`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  installWorkflow: (repoId: number, payload: WorkflowPayload) =>
    request<WorkflowInstallResult>(`/api/repos/${repoId}/workflow/install`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  pullRequests: (repoId: number) => request<PullRequestSummary[]>(`/api/repos/${repoId}/pulls`),
  updateSelectedContext: (repoId: number, pull_number: number) =>
    request<Repository>(`/api/repos/${repoId}/selected-context`, {
      method: "PATCH",
      body: JSON.stringify({ pull_number }),
    }),
  scans: (repoId: number, pullNumber?: number | null) =>
    request<ScanRun[]>(`/api/repos/${repoId}/scans/${pullNumber ? `?pull_number=${pullNumber}` : ""}`),
  ingestScan: (repoId: number, pull_number: number) =>
    request<IngestResponse>(`/api/repos/${repoId}/scans/ingest`, {
      method: "POST",
      body: JSON.stringify({ pull_number }),
    }),
  pollingSettings: () => request<PollingSettings>("/api/scan-polling/settings"),
  updatePollingSettings: (payload: { enabled?: boolean; interval_minutes?: number }) =>
    request<PollingSettings>("/api/scan-polling/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  pollScans: () =>
    request<PollingCheckResult>("/api/scan-polling/check", { method: "POST" }),
  findings: (repoId: number, pullNumber?: number | null, filters: FindingFilters = {}) => {
    const params = new URLSearchParams({ repo_id: String(repoId) });
    params.set("latest_only", "true");
    if (pullNumber) params.set("pull_number", String(pullNumber));
    if (filters.tool) params.set("tool", filters.tool);
    if (filters.severity) params.set("severity", filters.severity);
    if (filters.status) params.set("status", filters.status);
    if (filters.keyword) params.set("keyword", filters.keyword);
    params.set("limit", String(filters.limit ?? 100));
    params.set("offset", String(filters.offset ?? 0));
    return request<FindingsPage>(`/api/findings/?${params}`);
  },
  updateFindingStatus: (findingId: number, status: Finding["status"]) =>
    request<{ message: string }>(`/api/findings/${findingId}/status?status=${status}`, {
      method: "PATCH",
    }),
  reviewGitHubPr: (repoId: number, pullNumber: number, postComment: boolean) =>
    request<Record<string, unknown>>(`/api/pr-review/github/${repoId}/${pullNumber}`, {
      method: "POST",
      body: JSON.stringify({ post_comment: postComment }),
    }),
};
