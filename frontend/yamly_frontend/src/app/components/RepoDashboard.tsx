import { useMemo, useState } from "react";
import {
  AlertTriangle, CheckCircle2, ChevronDown, ExternalLink, GitBranch, Info, Loader2,
  OctagonX, Plus, Search, Settings, ShieldCheck, Trash2, TriangleAlert, Workflow, X,
} from "lucide-react";
import { api, DashboardSummary, GitHubConnection, PollingCheckResult, PollingSettings, Repository, WorkflowPayload, WorkflowPreview } from "../api";
import yamlyLogo from "../../imports/yamly_transparent_background.png";

interface RepoDashboardProps {
  connection: GitHubConnection | null;
  repos: Repository[];
  dashboard: DashboardSummary | null;
  error: string | null;
  pollingSettings: PollingSettings | null;
  pollingResult: PollingCheckResult | null;
  pollingError: string | null;
  newScanRepoIds: number[];
  onUpdatePolling: (payload: { enabled?: boolean; interval_minutes?: number }) => Promise<void>;
  onRefresh: () => Promise<void>;
  onRepoCreated: (repo: Repository) => Promise<void>;
  onDeleteRepo: (repo: Repository) => Promise<void>;
  onOpenRepo: (repo: Repository) => void;
  onViewScans: (repo: Repository) => void;
}

function ownerFromUrl(url: string) {
  const match = url.match(/github\.com\/([^/]+)\/([^/]+)/);
  return match ? match[1] : "GitHub";
}

function formatDate(value: string | null) {
  if (!value) return "Not validated";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function repoWorkflowPayload(scanners: Record<WorkflowPayload["scanners"][number], boolean>, zapTarget: string): WorkflowPayload {
  const selected = (Object.keys(scanners) as WorkflowPayload["scanners"]).filter((key) => scanners[key]);
  return {
    scanners: selected,
    ...(selected.includes("zap") ? { zap_target_url: zapTarget } : {}),
  };
}

function AddRepoModal({
  onClose,
  onRepoCreated,
}: {
  onClose: () => void;
  onRepoCreated: (repo: Repository) => Promise<void>;
}) {
  const [githubUrl, setGithubUrl] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const createRepo = async () => {
    setError(null);
    setBusy("repo");
    try {
      const created = await api.createRepository(githubUrl.trim(), description.trim());
      await onRepoCreated(created);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register repository");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: "rgba(0,0,0,0.55)" }}>
      <div role="dialog" aria-modal="true" aria-labelledby="add-repository-title" className="flex max-h-[90vh] w-full max-w-[520px] flex-col rounded-xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
          <div>
            <div id="add-repository-title" className="text-base font-semibold text-slate-900">Add repository</div>
            <div className="mt-1 text-xs text-slate-500">Validate and register a GitHub repository.</div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close add repository" className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          <section>
            <span className="text-xs font-medium text-slate-600">Repository</span>
            <div className="mt-3 grid gap-3">
              <input
                value={githubUrl}
                onChange={(event) => setGithubUrl(event.target.value)}
                placeholder="https://github.com/owner/repository"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
              <input
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Optional description"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
              <button
                onClick={createRepo}
                disabled={busy === "repo" || githubUrl.trim().length === 0}
                className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy === "repo" ? <Loader2 size={14} className="animate-spin" /> : <GitBranch size={14} />}
                Validate and register repo
              </button>
            </div>
          </section>

          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              {error}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function WorkflowModal({
  repo,
  onClose,
  onUpdated,
}: {
  repo: Repository;
  onClose: () => void;
  onUpdated: () => Promise<void>;
}) {
  const [scanners, setScanners] = useState<Record<WorkflowPayload["scanners"][number], boolean>>({
    semgrep: true,
    trivy: true,
    gitleaks: true,
    zap: false,
  });
  const [zapTarget, setZapTarget] = useState("");
  const [preview, setPreview] = useState<WorkflowPreview | null>(null);
  const [installResult, setInstallResult] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const payload = useMemo(() => repoWorkflowPayload(scanners, zapTarget), [scanners, zapTarget]);
  const canUseWorkflow = payload.scanners.length > 0 && (!payload.scanners.includes("zap") || zapTarget.trim().length > 0);

  const previewWorkflow = async () => {
    if (!canUseWorkflow) return;
    setError(null);
    setBusy("preview");
    try {
      setPreview(await api.previewWorkflow(repo.id, payload));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview workflow");
    } finally {
      setBusy(null);
    }
  };

  const installWorkflow = async () => {
    if (!canUseWorkflow) return;
    setError(null);
    setBusy("install");
    try {
      const result = await api.installWorkflow(repo.id, payload);
      setInstallResult(`${result.status} on ${result.branch}${result.commit_sha ? ` at ${result.commit_sha.slice(0, 7)}` : ""}`);
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not install workflow");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: "rgba(0,0,0,0.55)" }}>
      <div role="dialog" aria-modal="true" aria-labelledby="workflow-settings-title" className="flex max-h-[90vh] w-full max-w-[720px] flex-col rounded-xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
          <div>
            <div id="workflow-settings-title" className="text-base font-semibold text-slate-900">Configure workflow</div>
            <div className="mt-1 text-xs text-slate-500">{repo.name} · select scanners, preview YAML, then install.</div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close workflow settings" className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          <section>
            <span className="text-xs font-medium text-slate-600">Scanner workflow</span>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {[
                ["semgrep", "Semgrep SAST"],
                ["trivy", "Trivy SCA"],
                ["gitleaks", "Gitleaks Secrets"],
                ["zap", "OWASP ZAP DAST"],
              ].map(([key, label]) => (
                <label key={key} className={`flex cursor-pointer items-center gap-3 rounded-lg border p-3 text-sm text-slate-900 ${scanners[key as keyof typeof scanners] ? "border-blue-200 bg-blue-50" : "border-slate-200 bg-slate-50"}`}>
                  <input
                    type="checkbox"
                    checked={scanners[key as keyof typeof scanners]}
                    onChange={(event) => setScanners((current) => ({ ...current, [key]: event.target.checked }))}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                  />
                  {label}
                </label>
              ))}
            </div>
            {scanners.zap && (
              <input
                value={zapTarget}
                onChange={(event) => setZapTarget(event.target.value)}
                placeholder="http://web:4000"
                className="mt-3 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            )}
          </section>

          <div className="flex flex-wrap gap-3">
            <button
              onClick={previewWorkflow}
              disabled={!canUseWorkflow || busy === "preview"}
              className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "preview" ? <Loader2 size={14} className="animate-spin" /> : <Workflow size={14} />}
              Preview workflow
            </button>
            <button
              onClick={installWorkflow}
              disabled={!canUseWorkflow || busy === "install"}
              className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "install" ? <Loader2 size={14} className="animate-spin" /> : <ExternalLink size={14} />}
              Install workflow
            </button>
          </div>

          {preview && (
            <pre style={{ margin: 0, padding: "14px", borderRadius: "8px", fontSize: "11px", color: "#e6edf3", background: "#0f172a", border: "1px solid #334155", overflowX: "auto", fontFamily: "var(--font-mono)", lineHeight: 1.7 }}>
              {preview.workflow}
            </pre>
          )}

          {installResult && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">
              Workflow {installResult}.
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              {error}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function PollingSettingsModal({
  settings,
  result,
  error,
  onClose,
  onUpdate,
}: {
  settings: PollingSettings | null;
  result: PollingCheckResult | null;
  error: string | null;
  onClose: () => void;
  onUpdate: (payload: { enabled?: boolean; interval_minutes?: number }) => Promise<void>;
}) {
  const [enabled, setEnabled] = useState(settings?.enabled ?? false);
  const [intervalMinutes, setIntervalMinutes] = useState(String(settings?.interval_minutes ?? 2));
  const [busy, setBusy] = useState(false);
  const [controlError, setControlError] = useState<string | null>(null);
  const interval = Number(intervalMinutes);

  const save = async () => {
    setBusy(true);
    setControlError(null);
    try {
      await onUpdate({ enabled, interval_minutes: interval });
      onClose();
    } catch (err) {
      setControlError(err instanceof Error ? err.message : "Could not update polling settings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: "rgba(0,0,0,0.55)" }}>
      <div role="dialog" aria-modal="true" aria-labelledby="polling-settings-title" className="w-full max-w-[520px] rounded-xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
          <div>
            <div id="polling-settings-title" className="text-base font-semibold text-slate-900">Settings</div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close polling settings" className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500">
            <X size={18} />
          </button>
        </div>

        <div className="space-y-5 px-6 py-5">
          <div>
            <div className="text-sm font-semibold text-slate-900">Automatic scan ingestion</div>
            <div className="mt-1 text-xs text-slate-500">Poll GitHub for completed scan artifacts while YAMLY is open.</div>
          </div>
          <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div>
              <div className="text-sm font-medium text-slate-900">Enable automatic ingestion</div>
              <div className="mt-1 text-xs text-slate-500">Repository switches choose which repositories are polled.</div>
            </div>
            <label className="relative inline-flex cursor-pointer items-center">
              <input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} className="peer sr-only" />
              <span className="h-6 w-11 rounded-full bg-slate-300 transition-colors peer-checked:bg-blue-600 peer-focus:ring-2 peer-focus:ring-blue-500 peer-focus:ring-offset-2 after:absolute after:left-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow-sm after:transition-transform peer-checked:after:translate-x-5" />
              <span className="sr-only">Enable automatic scan ingestion</span>
            </label>
          </div>

          <label className="block text-sm font-medium text-slate-700">
            Poll every (minutes)
            <input
              type="number"
              min="0.5"
              step="0.5"
              value={intervalMinutes}
              onChange={(event) => setIntervalMinutes(event.target.value)}
              className="mt-2 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </label>

          <div className="text-xs text-slate-500">
            {settings?.last_checked_at ? `Last checked ${formatDate(settings.last_checked_at)}` : "Not checked yet"}
            {result?.performed ? ` · ${result.reports_ingested} new report(s)` : ""}
          </div>
          <div className="text-xs text-slate-500">Changes take effect only after you select Save settings.</div>
          {(error || controlError) && <div className="text-xs text-rose-700">{controlError || error}</div>}
        </div>

        <div className="flex justify-end gap-2 border-t border-slate-200 px-6 py-4">
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Cancel</button>
          <button type="button" onClick={save} disabled={busy || !settings || !Number.isFinite(interval) || interval < 0.5} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? "Saving..." : "Save settings"}
          </button>
        </div>
      </div>
    </div>
  );
}

function RepoCard({
  repo,
  onConfigure,
  onOpen,
  onViewScans,
  onDelete,
  onTogglePolling,
  pollingAvailable,
  hasNewScanResults,
}: {
  repo: Repository;
  onConfigure: () => void;
  onOpen: () => void;
  onViewScans: () => void;
  onDelete: () => void;
  onTogglePolling: (enabled: boolean) => Promise<void>;
  pollingAvailable: boolean;
  hasNewScanResults: boolean;
}) {
  const branchContext = repo.last_selected_pull_number
    ? `PR #${repo.last_selected_pull_number} ${repo.last_selected_pull_title ?? ""} · ${repo.last_selected_source_branch ?? "branch"} -> ${repo.last_selected_target_branch ?? "branch"}`
    : repo.default_branch ?? "default branch unknown";
  const severity = repo.severity_breakdown ?? { critical: 0, high: 0, medium_low: 0, total: 0 };
  const workflowLabel = repo.workflow_configured && repo.workflow_tools.length > 0
    ? `Workflows: ${repo.workflow_tools.map((tool) => tool === "zap" ? "ZAP" : tool[0].toUpperCase() + tool.slice(1)).join(", ")}`
    : "Workflows: None";
  const workflowAction = repo.workflow_configured ? "Configure →" : "Set up →";
  const aiReviewText = repo.latest_pr_review_summary?.replace(/^Primary Goal:\s*/i, "") || "Not reviewed (select branch to run)";
  const findingsTone = severity.critical > 0
    ? "border-rose-200 bg-rose-50"
    : severity.high > 0
      ? "border-amber-200 bg-amber-50"
      : severity.medium_low > 0
        ? "border-sky-200 bg-sky-50"
        : "border-slate-200 bg-slate-50";

  return (
    <div className="flex w-full max-w-[480px] flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lg">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
            <GitBranch size={16} aria-hidden="true" />
          </div>
          <div className="min-w-0 leading-tight">
            <div className="truncate text-sm font-bold text-slate-900">{repo.name}</div>
            <div className="truncate text-xs text-slate-500">{ownerFromUrl(repo.github_url)}</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onDelete}
          aria-label={`Delete ${repo.name}`}
          title="Delete repository"
          className="rounded-md p-2 text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
        >
          <Trash2 size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="mb-3 flex items-center gap-1.5 rounded-md bg-slate-100 px-2.5 py-1.5 text-xs text-slate-600">
        <GitBranch size={12} aria-hidden="true" />
        <span className="truncate font-mono">{branchContext}</span>
      </div>

      <div className="mb-2 flex w-full items-center gap-2 rounded-md bg-slate-100 px-2.5 py-2 text-xs text-slate-600">
        <Workflow size={13} aria-hidden="true" />
        <span className="min-w-0 flex-1 truncate">{workflowLabel}</span>
        <button
          type="button"
          onClick={onConfigure}
          className="shrink-0 text-xs font-medium text-blue-600 hover:underline focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
        >
          {workflowAction}
        </button>
      </div>

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs ${repo.last_scan_ingested_at ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-slate-100 text-slate-500"}`}>
          {repo.last_scan_ingested_at ? <CheckCircle2 size={12} aria-hidden="true" /> : <Info size={12} aria-hidden="true" />}
          <span>{repo.last_scan_ingested_at ? `Last scan ${formatDate(repo.last_scan_ingested_at)}` : "No scans ingested"}</span>
        </div>
        <label className={`inline-flex items-center gap-2 rounded-md border border-transparent px-2.5 py-1.5 text-xs font-medium ${pollingAvailable ? "cursor-pointer text-slate-600" : "cursor-not-allowed text-slate-400"}`}>
          Poll scans
          <input
            type="checkbox"
            checked={repo.polling_enabled}
            disabled={!pollingAvailable}
            onChange={(event) => onTogglePolling(event.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
          />
        </label>
      </div>

      <div className="mb-3 grid grid-cols-2 gap-3">
        <div className={`rounded-lg border p-3 ${findingsTone}`}>
          <div className="mb-2 text-xs font-medium text-slate-600">Findings Breakdown</div>
          <div className="flex flex-wrap gap-1.5">
            {severity.critical > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-900 px-2 py-0.5 text-xs font-semibold text-white">
                <OctagonX size={12} aria-hidden="true" />
                {severity.critical} Crit
              </span>
            )}
            {severity.high > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500 px-2 py-0.5 text-xs font-semibold text-white">
                <TriangleAlert size={12} aria-hidden="true" />
                {severity.high} High
              </span>
            )}
            {severity.medium_low > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-xs text-sky-800">
                <Info size={12} aria-hidden="true" />
                {severity.medium_low} Med/Low
              </span>
            )}
            {severity.critical === 0 && severity.high === 0 && severity.medium_low === 0 && (
              <span className="text-xs text-slate-500">No findings</span>
            )}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3">
          <div className="mb-2 text-xs font-medium text-slate-600">Sandbox Attack Test</div>
          <div className="mb-1 text-xs font-medium text-slate-500">✕ Not configured</div>
          <button
            type="button"
            onClick={onOpen}
            className="text-xs font-medium text-blue-600 hover:underline focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
          >
            Run now →
          </button>
        </div>
      </div>

      <div className="mb-5 rounded-lg border border-slate-200 bg-slate-50/50 p-3">
        <div className="mb-2 flex items-center justify-between gap-3">
          <div className="text-xs font-medium text-slate-600">AI PR Reviewer</div>
          <button
            type="button"
            onClick={onOpen}
            className="shrink-0 text-xs font-medium text-blue-600 hover:underline focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
          >
            See details →
          </button>
        </div>
        <div
          className="overflow-hidden text-xs leading-[1.5] text-slate-500"
          style={{ display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2, minHeight: "3em" }}
        >
          {aiReviewText}
        </div>
      </div>

      <div className="mt-auto grid gap-2">
        <div className="relative inline-block w-full">
          {hasNewScanResults && (
            <span className="absolute -right-2 -top-2 z-10 rounded-full bg-blue-500 px-2 py-1 text-[10px] font-semibold text-white shadow-sm" role="status">
              NEW SCAN AVAILABLE
            </span>
          )}
          <button
            type="button"
            onClick={onViewScans}
            className={`flex w-full items-center justify-center gap-2 rounded-lg border bg-white py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${hasNewScanResults ? "border-blue-500" : "border-slate-300"}`}
          >
            View Scan Runs <ChevronDown size={14} aria-hidden="true" />
          </button>
        </div>
        <button
          type="button"
          onClick={onOpen}
          className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
        >
          Open Security Overview <ShieldCheck size={15} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

export function RepoDashboard({
  connection,
  repos,
  dashboard,
  error,
  pollingSettings,
  pollingResult,
  pollingError,
  newScanRepoIds,
  onUpdatePolling,
  onRefresh,
  onRepoCreated,
  onDeleteRepo,
  onOpenRepo,
  onViewScans,
}: RepoDashboardProps) {
  const [showModal, setShowModal] = useState(false);
  const [showPollingSettings, setShowPollingSettings] = useState(false);
  const [workflowRepo, setWorkflowRepo] = useState<Repository | null>(null);
  const [search, setSearch] = useState("");
  const [repoPollingError, setRepoPollingError] = useState<string | null>(null);

  const filtered = repos.filter((repo) => {
    const value = `${repo.name} ${repo.github_url}`.toLowerCase();
    return value.includes(search.toLowerCase());
  });

  const stats = dashboard?.totals ?? { repositories: repos.length, scans: 0, findings: 0 };

  return (
    <div className="relative isolate min-h-screen" style={{ background: "var(--background)" }}>
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div
          className="absolute bottom-0 left-[47.5%] w-[102vw] max-w-none -translate-x-1/2 translate-y-[38%] opacity-[0.065]"
          style={{
            aspectRatio: "1",
            background: "#2563eb",
            WebkitMask: `url(${yamlyLogo}) center / contain no-repeat`,
            mask: `url(${yamlyLogo}) center / contain no-repeat`,
          }}
        />
      </div>
      <div className="sticky top-0 z-30" style={{ background: "var(--surface-navy)", borderBottom: "1px solid var(--sidebar-border)" }}>
        <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 overflow-hidden">
              <img src={yamlyLogo} alt="" className="h-full w-full scale-[1.3] object-cover brightness-0 invert" />
            </div>
            <span className="font-bold" style={{ color: "#e6edf3", fontSize: "15px" }}>YAMLY</span>
            <div style={{ color: "#30363d" }}>/</div>
            <span style={{ color: "#8b949e", fontSize: "14px" }}>Repository Dashboard</span>
          </div>
          <div className="flex-1 max-w-sm">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "#57606a" }} />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search repositories" style={{ width: "100%", background: "#0d1117", border: "1px solid #30363d", borderRadius: "6px", padding: "6px 12px 6px 32px", color: "#e6edf3", fontSize: "13px", outline: "none" }} />
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => setShowPollingSettings(true)} aria-label="Automatic scan ingestion settings" title="Automatic scan ingestion settings" className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-600 text-slate-300 transition-colors hover:bg-slate-800 hover:text-white focus:outline-none focus:ring-2 focus:ring-blue-500">
              <Settings size={15} aria-hidden="true" />
            </button>
          </div>
        </div>
        <div style={{ background: connection?.connected ? "var(--accent)" : "#fff8c5", borderTop: "1px solid var(--blue-100)", padding: "5px 24px", fontSize: "11px", color: connection?.connected ? "var(--blue-700)" : "#7d4e00", display: "flex", alignItems: "center", gap: "6px" }}>
          {connection?.connected ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
          {connection?.connected ? `GitHub connected as ${connection.github_login ?? "configured account"}` : "GitHub is not connected. Return to setup before registering repositories."}
        </div>
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-6 py-6">
        {(error || repoPollingError) && (
          <div className="rounded-lg p-3 mb-4" style={{ background: "#ffebe9", border: "1px solid #cf222e44", color: "#86181d", fontSize: "13px" }}>
            {repoPollingError || error}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
          {[
            { label: "Repositories", value: stats.repositories, color: "var(--foreground)" },
            { label: "Scan Runs", value: stats.scans, color: "var(--primary)" },
            { label: "Findings", value: stats.findings, color: stats.findings > 0 ? "var(--status-run)" : "var(--status-pass)" },
          ].map((stat) => (
            <div key={stat.label} className="rounded-xl p-4" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
              <div style={{ color: "var(--muted-foreground)", fontSize: "12px", marginBottom: "4px" }}>{stat.label}</div>
              <div style={{ color: stat.color, fontSize: "28px", fontWeight: 800, lineHeight: 1 }}>{stat.value}</div>
            </div>
          ))}
        </div>

        <div className="mb-3">
          <h2 className="font-semibold" style={{ fontSize: "16px", color: "var(--foreground)" }}>Repositories</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((repo) => (
            <RepoCard
              key={repo.id}
              repo={repo}
              pollingAvailable={pollingSettings?.enabled ?? false}
              hasNewScanResults={newScanRepoIds.includes(repo.id)}
              onConfigure={() => setWorkflowRepo(repo)}
              onOpen={() => onOpenRepo(repo)}
              onViewScans={() => onViewScans(repo)}
              onTogglePolling={async (enabled) => {
                setRepoPollingError(null);
                try {
                  await api.updateRepositoryPolling(repo.id, enabled);
                  await onRefresh();
                } catch (err) {
                  setRepoPollingError(err instanceof Error ? err.message : "Could not update repository polling");
                }
              }}
              onDelete={() => {
                if (window.confirm(`Remove ${repo.name} from local YAMLY?`)) {
                  onDeleteRepo(repo);
                }
              }}
            />
          ))}

          <button onClick={() => setShowModal(true)} className="rounded-xl flex flex-col items-center justify-center gap-3 transition-all duration-150 group" style={{ background: "transparent", border: "2px dashed var(--border)", minHeight: "260px", cursor: "pointer" }}>
            <div className="w-12 h-12 rounded-full flex items-center justify-center transition-all group-hover:bg-primary group-hover:scale-110" style={{ background: "var(--muted)" }}>
              <Plus size={22} style={{ color: "var(--muted-foreground)" }} className="group-hover:text-white" />
            </div>
            <div>
              <div style={{ color: "var(--foreground)", fontSize: "14px", fontWeight: 600 }}>Add Repository</div>
              <div style={{ color: "var(--muted-foreground)", fontSize: "12px" }}>Validate repo and install workflow</div>
            </div>
          </button>
        </div>

        {repos.length === 0 && (
          <div className="rounded-xl p-5 mt-4 flex items-start gap-3" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
            <ChevronDown size={18} color="var(--primary)" />
            <div>
              <div style={{ fontSize: "14px", fontWeight: 600 }}>No repositories registered yet</div>
              <div style={{ fontSize: "12px", color: "var(--muted-foreground)", marginTop: "3px" }}>Add a GitHub repository to generate the YAMLY security workflow and ingest scan findings.</div>
            </div>
          </div>
        )}
      </div>

      {showModal && <AddRepoModal onClose={() => setShowModal(false)} onRepoCreated={onRepoCreated} />}
      {showPollingSettings && (
        <PollingSettingsModal
          settings={pollingSettings}
          result={pollingResult}
          error={pollingError}
          onClose={() => setShowPollingSettings(false)}
          onUpdate={onUpdatePolling}
        />
      )}
      {workflowRepo && <WorkflowModal repo={workflowRepo} onClose={() => setWorkflowRepo(null)} onUpdated={onRefresh} />}
    </div>
  );
}
