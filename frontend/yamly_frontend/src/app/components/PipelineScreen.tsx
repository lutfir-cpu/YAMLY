import { useEffect, useMemo, useState } from "react";
import { ArrowRight, CheckCircle2, ChevronDown, ChevronRight, Clock, FileBarChart2, GitPullRequest, Loader2, RefreshCw, XCircle } from "lucide-react";
import { IngestResponse, PullRequestSummary, Repository, ScanRun } from "../api";
import yamlyLogo from "../../imports/yamly_transparent_background.png";

interface PipelineScreenProps {
  repo: Repository;
  pullRequests: PullRequestSummary[];
  selectedPullNumber: number | null;
  scans: ScanRun[];
  newPullNumbers: number[];
  onScanViewed: (pullNumber: number) => void;
  onSelectPullNumber: (pullNumber: number | null) => Promise<void>;
  onRefresh: () => Promise<void>;
  onIngest: (pullNumber: number) => Promise<IngestResponse>;
  onNavigate: (screen: string) => void;
}

function statusIcon(status: string) {
  if (status === "completed") return <CheckCircle2 size={14} color="var(--status-pass)" />;
  if (status === "failed") return <XCircle size={14} color="var(--status-fail)" />;
  return <Clock size={14} color="var(--status-run)" />;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function prLabel(pr: PullRequestSummary) {
  return `#${pr.number} ${pr.title}`;
}

export function PipelineScreen({ repo, pullRequests, selectedPullNumber, scans, newPullNumbers, onScanViewed, onSelectPullNumber, onRefresh, onIngest, onNavigate }: PipelineScreenProps) {
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedPullNumber, setExpandedPullNumber] = useState<number | null>(selectedPullNumber);
  const selectedOpenPull = pullRequests.some((pr) => pr.number === selectedPullNumber);
  const scanGroups = useMemo(() => pullRequests.map((pull) => {
    const latestByTool = new Map<string, ScanRun>();
    scans
      .filter((scan) => scan.pull_number === pull.number)
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .forEach((scan) => {
        if (!latestByTool.has(scan.scanner_name)) latestByTool.set(scan.scanner_name, scan);
      });
    const latestScans = Array.from(latestByTool.values());
    return {
      pull,
      latestScans,
      latestAt: latestScans[0]?.created_at ?? null,
      findings: latestScans.reduce((total, scan) => total + scan.findings_count, 0),
    };
  }), [pullRequests, scans]);

  useEffect(() => {
    if (selectedPullNumber && pullRequests.some((pull) => pull.number === selectedPullNumber)) {
      setExpandedPullNumber(selectedPullNumber);
      return;
    }
    const newest = [...scanGroups].sort((a, b) => (b.latestAt ?? "").localeCompare(a.latestAt ?? ""))[0];
    setExpandedPullNumber(newest?.pull.number ?? null);
  }, [repo.id, selectedPullNumber, pullRequests, scanGroups]);

  useEffect(() => {
    if (expandedPullNumber && newPullNumbers.includes(expandedPullNumber)) {
      onScanViewed(expandedPullNumber);
    }
  }, [expandedPullNumber, newPullNumbers, onScanViewed]);

  const expandPull = async (pullNumber: number) => {
    setExpandedPullNumber(pullNumber);
    if (pullNumber !== selectedPullNumber) await onSelectPullNumber(pullNumber);
  };

  const ingest = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedPullNumber || !selectedOpenPull) {
      setError("Select an open pull request.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await onIngest(selectedPullNumber));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not ingest scan artifacts");
    } finally {
      setBusy(false);
    }
  };

  const refresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="min-h-screen" style={{ background: "var(--background)" }}>
      <div className="sticky top-0 z-30" style={{ background: "var(--surface-navy)", borderBottom: "1px solid var(--sidebar-border)" }}>
        <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 overflow-hidden">
              <img src={yamlyLogo} alt="" className="h-full w-full scale-[1.3] object-cover brightness-0 invert" />
            </div>
            <span className="font-bold" style={{ color: "#e6edf3", fontSize: "15px" }}>YAMLY</span>
            <span style={{ color: "#30363d" }}>/</span>
            <span style={{ color: "#8b949e", fontSize: "14px" }}>{repo.name}</span>
            <span style={{ color: "#30363d" }}>/</span>
            <span style={{ color: "#8b949e", fontSize: "14px" }}>Scan Runs</span>
          </div>
          <button onClick={() => onNavigate("dashboard")} style={{ color: "#58a6ff", background: "none", border: "none", cursor: "pointer", fontSize: "13px" }}>
            Back to Dashboard
          </button>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="font-semibold mb-1" style={{ fontSize: "22px", color: "var(--foreground)" }}>Scan Runs</h1>
            <p style={{ color: "var(--muted-foreground)", fontSize: "14px" }}>
              Pull recognized scanner artifacts from the latest completed YAMLY workflow run for a pull request.
            </p>
          </div>
          <button
            onClick={() => onNavigate("repo-overview")}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
          >
            Security Overview
            <ArrowRight size={16} />
          </button>
        </div>

        <form onSubmit={ingest} className="rounded-xl p-5 mb-6" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
          <div className="flex flex-wrap gap-3 items-end">
            <div className="flex-1 min-w-[220px]">
              <label style={{ display: "block", fontSize: "12px", color: "var(--muted-foreground)", marginBottom: "6px" }}>Pull request</label>
              <div className="relative">
                <GitPullRequest size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted-foreground)" }} />
                <select
                  value={selectedOpenPull ? selectedPullNumber ?? "" : ""}
                  onChange={(event) => onSelectPullNumber(event.target.value ? Number(event.target.value) : null)}
                  style={{ width: "100%", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "10px 12px 10px 36px", fontSize: "14px", outline: "none" }}
                >
                  <option value="">Select an open PR</option>
                  {pullRequests.map((pr) => <option key={pr.number} value={pr.number}>{prLabel(pr)}</option>)}
                </select>
              </div>
            </div>
            <button
              type="submit"
              disabled={busy || !selectedOpenPull}
              className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400"
            >
              {busy ? <Loader2 size={15} className="animate-spin" /> : <FileBarChart2 size={15} />}
              Manual ingest
            </button>
          </div>
          <div style={{ color: "var(--muted-foreground)", fontSize: "11px", marginTop: "6px" }}>
            Automatic polling normally ingests completed workflows. Use this for an immediate manual check.
          </div>
        </form>

        {error && (
          <div className="rounded-lg p-3 mb-5" style={{ background: "#ffebe9", border: "1px solid #cf222e44", color: "#86181d", fontSize: "13px" }}>
            {error}
          </div>
        )}

        {result && (
          <div className="rounded-xl p-5 mb-6" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
            <div className="font-semibold mb-3" style={{ fontSize: "14px" }}>Ingestion result for PR #{result.pull_number}</div>
            <div className="grid sm:grid-cols-3 gap-3 mb-3">
              <div className="rounded-lg p-3" style={{ background: "var(--status-pass-bg)", color: "var(--status-pass)" }}>Accepted: {result.accepted.length}</div>
              <div className="rounded-lg p-3" style={{ background: "var(--muted)", color: "var(--muted-foreground)" }}>Skipped: {result.skipped.length}</div>
              <div className="rounded-lg p-3" style={{ background: result.errors.length ? "#ffebe9" : "var(--muted)", color: result.errors.length ? "var(--status-fail)" : "var(--muted-foreground)" }}>Errors: {result.errors.length}</div>
            </div>
            <div style={{ fontSize: "12px", color: "var(--muted-foreground)", fontFamily: "var(--font-mono)" }}>
              workflow_run_id={result.workflow_run_id} head_sha={result.head_sha}
            </div>
            {result.errors.length > 0 && (
              <div className="mt-3 space-y-2">
                {result.errors.map((item, index) => (
                  <div key={index} style={{ fontSize: "12px", color: "var(--status-fail)" }}>
                    Artifact {item.artifact_id ?? "unknown"}: {item.detail}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="rounded-xl overflow-hidden" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
          <div className="px-5 py-4 flex flex-wrap items-center justify-between gap-3" style={{ borderBottom: "1px solid var(--border)", background: "var(--muted)" }}>
            <div>
              <div className="font-semibold" style={{ fontSize: "14px" }}>Stored scan runs</div>
              <div style={{ fontSize: "12px", color: "var(--muted-foreground)", marginTop: "2px" }}>Latest scanner results grouped by open pull request</div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <span style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>{pullRequests.length} open PR{pullRequests.length === 1 ? "" : "s"}</span>
              <button
                type="button"
                onClick={refresh}
                disabled={refreshing}
                className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-wait disabled:opacity-50"
              >
                <RefreshCw size={14} className={refreshing ? "animate-spin" : ""} />
                Refresh
              </button>
            </div>
          </div>
          {pullRequests.length === 0 ? (
            <div className="p-8 text-center" style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
              No open pull requests are available for this repository.
            </div>
          ) : (
            <div className="divide-y">
              {scanGroups.map(({ pull, latestScans, latestAt, findings }) => {
                const expanded = expandedPullNumber === pull.number;
                const isNew = newPullNumbers.includes(pull.number);
                return (
                <div key={pull.number}>
                  <button
                    type="button"
                    aria-expanded={expanded}
                    onClick={() => expandPull(pull.number)}
                    className="flex w-full items-center gap-3 px-5 py-4 text-left hover:bg-muted/30"
                    style={{ background: expanded ? "var(--card)" : "var(--muted)", border: "none", cursor: "pointer" }}
                  >
                    {isNew && <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-blue-500" aria-label="New scan available" />}
                    <div className="min-w-0 flex-1">
                      <div className="truncate" style={{ fontSize: "13px", fontWeight: 600 }}>PR #{pull.number} · {pull.title}</div>
                      <div className="truncate" style={{ fontSize: "11px", color: "var(--muted-foreground)", fontFamily: "var(--font-mono)", marginTop: "3px" }}>{pull.source_branch} -&gt; {pull.target_branch}</div>
                    </div>
                    <div className="hidden sm:block text-right" style={{ fontSize: "11px", color: "var(--muted-foreground)" }}>
                      <div>{findings} findings</div>
                      <div>{latestAt ? formatDate(latestAt) : "No scans yet"}</div>
                    </div>
                    {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                  </button>
                  {expanded && (
                    <div className="px-5 pb-4" style={{ background: "var(--card)" }}>
                      {latestScans.length === 0 ? (
                        <div className="py-6 text-center" style={{ color: "var(--muted-foreground)", fontSize: "12px" }}>No scans ingested yet.</div>
                      ) : latestScans.map((scan) => (
                        <div key={scan.id} className="flex flex-wrap items-center gap-3 border-t py-3" style={{ borderColor: "var(--border)" }}>
                          <div className="flex min-w-[180px] items-center gap-2">
                            {statusIcon(scan.status)}
                            <span style={{ fontSize: "13px", fontWeight: 600 }}>{scan.scanner_name}</span>
                            <span className="rounded-md px-2 py-0.5" style={{ background: "var(--muted)", color: "var(--muted-foreground)", fontSize: "11px" }}>{scan.status}</span>
                          </div>
                          <div style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>{scan.findings_count} findings</div>
                          <div style={{ fontSize: "11px", color: "var(--muted-foreground)", fontFamily: "var(--font-mono)" }}>{scan.head_sha?.slice(0, 7) ?? "sha n/a"}</div>
                          <div style={{ fontSize: "12px", color: "var(--muted-foreground)", marginLeft: "auto" }}>{formatDate(scan.created_at)}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
