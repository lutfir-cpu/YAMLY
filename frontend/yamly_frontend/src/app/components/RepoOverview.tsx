import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle, AlertTriangle, Ban, CheckCircle2, ChevronDown,
  ChevronRight, FileText, GitPullRequest, Info, MessageSquareCode, Play, RefreshCw, Shield,
  XCircle,
} from "lucide-react";
import { api, Finding, FindingsPage, PullRequestSummary, Repository, ScanRun } from "../api";
import yamlyLogo from "../../imports/yamly_transparent_background.png";

type Severity = Finding["severity"];
type FindingStatus = Finding["status"];

const SEV_CONFIG: Record<Severity, { label: string; color: string; bg: string; order: number }> = {
  CRITICAL: { label: "Critical", color: "#cf222e", bg: "#ffebe9", order: 0 },
  HIGH: { label: "High", color: "#bf8700", bg: "#fff8c5", order: 1 },
  MEDIUM: { label: "Medium", color: "#0969da", bg: "#dbeafe", order: 2 },
  LOW: { label: "Low", color: "#1a7f37", bg: "#dafbe1", order: 3 },
};
const STATUS_OPTIONS: FindingStatus[] = ["PENDING", "EXPLOIT_CONFIRMED", "PATCHED", "FALSE_POSITIVE"];
const STATUS_CONFIG: Record<FindingStatus, { color: string; bg: string }> = {
  PENDING: { color: "#9a6700", bg: "#fff8c5" },
  EXPLOIT_CONFIRMED: { color: "#cf222e", bg: "#ffebe9" },
  PATCHED: { color: "#1a7f37", bg: "#dafbe1" },
  FALSE_POSITIVE: { color: "#57606a", bg: "#eaeef2" },
};
const EMPTY_FINDINGS_PAGE: FindingsPage = {
  items: [],
  total: 0,
  limit: 100,
  offset: 0,
  has_more: false,
  available_tools: [],
  severity_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
};

interface RepoOverviewProps {
  repo: Repository;
  scans: ScanRun[];
  pullRequests: PullRequestSummary[];
  selectedPullNumber: number | null;
  reviewOperation: ReviewOperation | null;
  onSelectPullNumber: (pullNumber: number | null) => Promise<void>;
  onRefresh: () => Promise<void>;
  onStatusChange: (findingId: number, status: Finding["status"]) => Promise<void>;
  onReviewPr: (pullNumber: number, postComment: boolean) => Promise<void>;
  onRemediateFinding: (finding: Finding) => void;
  onRemediateAll: () => void;
  onNavigate: (screen: string) => void;
}

export interface ReviewOperation {
  repositoryId: number;
  pullNumber: number;
  status: "running" | "succeeded" | "failed";
  error: string | null;
  commentNotice: string | null;
}

function prLabel(pr: PullRequestSummary) {
  return `#${pr.number} ${pr.title}`;
}

function scanContextLabel(scan: Pick<ScanRun, "pull_number" | "pull_title" | "source_branch" | "target_branch">) {
  return scan.pull_number
    ? `PR #${scan.pull_number} ${scan.pull_title ?? ""} · ${scan.source_branch ?? "branch"} -> ${scan.target_branch ?? "branch"}`
    : "Legacy scan context";
}

function MarkdownFeedback({ text }: { text: string }) {
  return (
    <div className="grid gap-2" style={{ padding: "14px", borderRadius: "8px", background: "#f6f8fa", border: "1px solid #d0d7de", color: "#24292f", fontSize: "12px", lineHeight: 1.6 }}>
      {text.split("\n").map((line, index) => {
        const value = line.trim();
        if (!value) return <div key={index} style={{ height: "4px" }} />;
        if (value.startsWith("## ")) return <h3 key={index} style={{ margin: "4px 0", fontSize: "14px", fontWeight: 700 }}>{value.slice(3)}</h3>;
        if (value.startsWith("### ")) return <h4 key={index} style={{ margin: "2px 0", fontSize: "13px", fontWeight: 700 }}>{value.slice(4)}</h4>;
        if (value.startsWith("- ")) return <div key={index} style={{ paddingLeft: "14px" }}>• {value.slice(2)}</div>;
        return <div key={index}>{value.replaceAll("**", "").replaceAll("`", "")}</div>;
      })}
    </div>
  );
}

function findingLocation(finding: Finding) {
  if (finding.file_path) {
    return `${finding.file_path}${finding.line ? `:${finding.line}` : ""}`;
  }
  if (finding.url_path) {
    return `${finding.method ?? "GET"} ${finding.url_path}${finding.parameter ? ` param=${finding.parameter}` : ""}`;
  }
  return "Location unavailable";
}

function FindingRow({
  finding,
  expanded,
  onToggle,
  onStatusChange,
  onRemediate,
}: {
  finding: Finding;
  expanded: boolean;
  onToggle: () => void;
  onStatusChange: (status: Finding["status"]) => void;
  onRemediate: () => void;
}) {
  const sev = SEV_CONFIG[finding.severity];
  const findingStatus = STATUS_CONFIG[finding.status];
  return (
    <div className="rounded-lg overflow-hidden" style={{ border: `1px solid ${expanded ? sev.color + "40" : "var(--border)"}`, background: "var(--card)" }}>
      <div className="flex items-stretch gap-3 p-4 hover:bg-muted/30">
        <button onClick={onToggle} className="flex min-w-0 flex-1 items-start gap-3 text-left" style={{ background: "none", border: "none", cursor: "pointer" }}>
          <span className="px-2 py-0.5 rounded-md shrink-0 mt-0.5" style={{ background: sev.bg, color: sev.color, fontSize: "10px", fontWeight: 700 }}>
            {sev.label.toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block" style={{ fontSize: "13px", fontWeight: 500, color: "var(--foreground)", lineHeight: 1.4 }}>{finding.description}</span>
            <span className="block" style={{ fontSize: "11px", color: "var(--muted-foreground)", fontFamily: "var(--font-mono)", marginTop: "3px" }}>{findingLocation(finding)} · {finding.tool} · {finding.cwe ?? "CWE n/a"}</span>
          </span>
        </button>
        <div className="flex shrink-0 flex-col items-end justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded-md" style={{ background: findingStatus.bg, color: findingStatus.color, fontSize: "10px", fontWeight: 700 }}>
              {finding.status}
            </span>
            <button type="button" onClick={onToggle} className="rounded p-1 hover:bg-slate-100" aria-label={expanded ? "Collapse finding" : "Expand finding"}>
              {expanded ? <ChevronDown size={15} style={{ color: "var(--muted-foreground)" }} /> : <ChevronRight size={15} style={{ color: "var(--muted-foreground)" }} />}
            </button>
          </div>
          <button
            type="button"
            onClick={onRemediate}
            className="flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-[11px] font-semibold text-blue-700 transition-colors hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
          >
            <Play size={12} />
            AI Remediate
          </button>
        </div>
      </div>
      {expanded && (
        <div className="px-4 pb-4 pt-1" style={{ borderTop: `1px solid ${sev.color}22`, background: sev.bg + "66" }}>
          <div className="grid gap-3">
            {finding.evidence && (
              <p style={{ fontSize: "12px", color: "var(--foreground)", lineHeight: "1.6" }}>
                <strong>Evidence: </strong>{finding.evidence}
              </p>
            )}
            {finding.solution && (
              <p style={{ fontSize: "12px", color: "var(--foreground)", lineHeight: "1.6" }}>
                <strong>Suggested fix: </strong>{finding.solution}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              {(["PENDING", "PATCHED", "FALSE_POSITIVE"] as Finding["status"][]).map((status) => (
                <button
                  key={status}
                  onClick={() => onStatusChange(status)}
                  className={`rounded-md border px-2.5 py-1.5 text-xs font-semibold shadow-sm transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${finding.status === status ? "border-blue-600 bg-blue-600 text-white hover:bg-blue-700" : "bg-white hover:bg-slate-50"}`}
                  style={finding.status === status ? undefined : { borderColor: STATUS_CONFIG[status].color, color: STATUS_CONFIG[status].color }}
                >
                  Mark {status.toLowerCase().replace("_", " ")}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ReviewPanel({
  repositoryId,
  pullRequests,
  selectedPullNumber,
  storedFeedback,
  storedSummary,
  storedSecurityFinding,
  stale,
  operation,
  onReviewPr,
}: {
  repositoryId: number;
  pullRequests: PullRequestSummary[];
  selectedPullNumber: number | null;
  storedFeedback: string | null;
  storedSummary: string | null;
  storedSecurityFinding: string | null;
  stale: boolean;
  operation: ReviewOperation | null;
  onReviewPr: RepoOverviewProps["onReviewPr"];
}) {
  const [postComment, setPostComment] = useState(false);
  const [open, setOpen] = useState(false);
  const selectedPull = pullRequests.find((pr) => pr.number === selectedPullNumber) ?? null;
  const selectedOpenPull = Boolean(selectedPull);
  const selectedPullLabel = selectedPull ? prLabel(selectedPull) : selectedPullNumber ? `#${selectedPullNumber}` : "No PR selected";
  const operationMatchesContext = operation?.repositoryId === repositoryId && operation.pullNumber === selectedPullNumber;
  const busy = Boolean(operationMatchesContext && operation?.status === "running");
  const reviewRunning = operation?.status === "running";
  const error = operationMatchesContext ? operation?.error : null;
  const commentNotice = operationMatchesContext ? operation?.commentNotice : null;

  const runReview = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedPullNumber || !selectedOpenPull || reviewRunning) return;
    await onReviewPr(selectedPullNumber, postComment);
  };

  return (
    <div className="rounded-xl mb-6 overflow-hidden" style={{ border: "1px solid var(--border)" }}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="w-full px-5 py-4 flex items-center gap-3 text-left"
        style={{ background: "var(--surface-navy)", border: "none", borderBottom: open ? "1px solid var(--sidebar-border)" : "none", cursor: "pointer" }}
      >
        <MessageSquareCode size={18} color="#58a6ff" />
        <div className="flex-1">
          <span className="inline-flex items-center gap-1.5 font-semibold" style={{ color: "#e6edf3", fontSize: "14px" }}>
            AI PR Review
            <span className="group relative inline-flex" tabIndex={0} aria-label="AI PR review limits">
              <Info size={13} color="#8b949e" />
              <span role="tooltip" className="pointer-events-none absolute left-1/2 top-5 z-20 hidden w-64 -translate-x-1/2 rounded-md bg-slate-950 px-3 py-2 text-xs font-normal leading-5 text-slate-100 shadow-lg group-hover:block group-focus:block">
                Reviews up to 200 changed files and the first 20,000 diff characters.
              </span>
            </span>
          </span>
          <span style={{ color: "#57606a", fontSize: "11px", marginLeft: "8px" }}>Backed by current reviewer API</span>
        </div>
        {open ? <ChevronDown size={16} color="#8b949e" /> : <ChevronRight size={16} color="#8b949e" />}
      </button>
      {open && <form onSubmit={runReview} className="p-5 grid gap-3" style={{ background: "var(--card)" }}>
        {storedFeedback && <MarkdownFeedback text={storedFeedback} />}
        {!storedFeedback && (storedSummary || storedSecurityFinding) && (
          <div className="grid gap-2" style={{ padding: "14px", borderRadius: "8px", background: "#f6f8fa", border: "1px solid #d0d7de", color: "#24292f", fontSize: "12px", lineHeight: 1.6 }}>
            {storedSummary && (
              <div>
                <div style={{ fontSize: "13px", fontWeight: 700, marginBottom: "2px" }}>Summary of Changes</div>
                <div>{storedSummary}</div>
              </div>
            )}
            {storedSecurityFinding && (
              <div>
                <div style={{ fontSize: "13px", fontWeight: 700, marginBottom: "2px" }}>Security Vulnerabilities to Look Out For</div>
                <div>{storedSecurityFinding}</div>
              </div>
            )}
          </div>
        )}
        {!storedFeedback && !storedSummary && !storedSecurityFinding && (
          <div style={{ color: "var(--muted-foreground)", fontSize: "12px" }}>Not reviewed for selected branch.</div>
        )}
        {stale && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            New scan results are available for this PR. Run the AI review again to update it.
          </div>
        )}
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[220px]">
            <label style={{ display: "block", fontSize: "12px", color: "var(--muted-foreground)", marginBottom: "6px" }}>Pull request</label>
            <input
              value={selectedPullLabel}
              readOnly
              style={{ width: "100%", background: "var(--muted)", border: "1px solid var(--border)", borderRadius: "8px", padding: "10px 12px", fontSize: "14px", outline: "none", color: "var(--foreground)" }}
            />
            <div style={{ color: "var(--muted-foreground)", fontSize: "11px", marginTop: "6px" }}>
              {selectedPull ? `${selectedPull.source_branch} -> ${selectedPull.target_branch}` : "Select an open PR in the security context above."}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3" style={{ paddingBottom: "23px" }}>
            <label className="flex items-center gap-2" style={{ color: "var(--muted-foreground)", fontSize: "12px" }}>
              <input type="checkbox" checked={postComment} onChange={(event) => setPostComment(event.target.checked)} style={{ accentColor: "var(--primary)" }} />
              Post comment to GitHub
            </label>
            <button type="submit" disabled={reviewRunning || !selectedOpenPull} className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-500 disabled:shadow-none">
              {busy ? <RefreshCw size={14} className="animate-spin" /> : <GitPullRequest size={14} />}
              {busy ? "Running review" : reviewRunning ? "Another review is running" : "Run review"}
            </button>
          </div>
        </div>
        {error && <div style={{ color: "var(--status-fail)", fontSize: "12px" }}>{error}</div>}
        {commentNotice && <div style={{ color: commentNotice.includes("not posted") ? "#9a6700" : "var(--status-pass)", fontSize: "12px" }}>{commentNotice}</div>}
      </form>}
    </div>
  );
}

export function RepoOverview({ repo, scans, pullRequests, selectedPullNumber, reviewOperation, onSelectPullNumber, onRefresh, onStatusChange, onReviewPr, onRemediateFinding, onRemediateAll, onNavigate }: RepoOverviewProps) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [findingsOpen, setFindingsOpen] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [toolFilter, setToolFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState<Severity | "ALL">("ALL");
  const [statusFilter, setStatusFilter] = useState<FindingStatus | "ALL">("ALL");
  const [keywordInput, setKeywordInput] = useState("");
  const [keywordFilter, setKeywordFilter] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [devNotes, setDevNotes] = useState("");
  const [statusError, setStatusError] = useState<string | null>(null);
  const [findingsPage, setFindingsPage] = useState<FindingsPage>(EMPTY_FINDINGS_PAGE);
  const [findingsLoading, setFindingsLoading] = useState(false);
  const [findingsError, setFindingsError] = useState<string | null>(null);
  const [findingsReload, setFindingsReload] = useState(0);
  const [readyContextKey, setReadyContextKey] = useState<string | null>(null);

  const scanContexts = useMemo(() => {
    const byPull = new Map<number, ScanRun>();
    scans.forEach((scan) => {
      if (scan.pull_number && !byPull.has(scan.pull_number)) byPull.set(scan.pull_number, scan);
    });
    return Array.from(byPull.values()).sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
  }, [scans]);

  const effectivePullNumber = selectedPullNumber ?? (scanContexts.length === 1 ? scanContexts[0].pull_number : null);
  const selectedContext = scanContexts.find((scan) => scan.pull_number === effectivePullNumber) ?? null;
  const contextKey = `${repo.id}:${effectivePullNumber ?? "default"}`;
  const contextLoading = readyContextKey !== contextKey;

  useEffect(() => {
    const timer = window.setTimeout(() => setKeywordFilter(keywordInput.trim()), 800);
    return () => window.clearTimeout(timer);
  }, [keywordInput]);

  useEffect(() => {
    if (scanContexts.length > 1 && !effectivePullNumber) {
      setFindingsPage(EMPTY_FINDINGS_PAGE);
      setReadyContextKey(contextKey);
      return;
    }
    let active = true;
    setFindingsLoading(true);
    setFindingsError(null);
    setFindingsPage(EMPTY_FINDINGS_PAGE);
    api.findings(repo.id, effectivePullNumber, {
      tool: toolFilter === "ALL" ? undefined : toolFilter,
      severity: severityFilter === "ALL" ? undefined : severityFilter,
      status: statusFilter === "ALL" ? undefined : statusFilter,
      keyword: keywordFilter || undefined,
      limit: 100,
      offset: 0,
    })
      .then((page) => { if (active) setFindingsPage(page); })
      .catch((err) => { if (active) setFindingsError(err instanceof Error ? err.message : "Could not load findings"); })
      .finally(() => {
        if (active) {
          setFindingsLoading(false);
          setReadyContextKey(contextKey);
        }
      });
    return () => { active = false; };
  }, [effectivePullNumber, findingsReload, keywordFilter, repo.id, scanContexts.length, severityFilter, statusFilter, toolFilter]);

  const counts = findingsPage.severity_breakdown;
  const contextFindingsCount = counts.critical + counts.high + counts.medium + counts.low;
  const toolOptions = findingsPage.available_tools;

  const groupedFindings = useMemo(() => {
    const byTool = new Map<string, Finding[]>();
    [...findingsPage.items]
      .sort((a, b) => (
        a.tool.localeCompare(b.tool)
        || SEV_CONFIG[a.severity].order - SEV_CONFIG[b.severity].order
        || a.id - b.id
      ))
      .forEach((finding) => {
        byTool.set(finding.tool, [...(byTool.get(finding.tool) ?? []), finding]);
      });
    return Array.from(byTool, ([tool, items]) => ({ tool, findings: items }));
  }, [findingsPage.items]);

  const filteredFindingsCount = groupedFindings.reduce((count, group) => count + group.findings.length, 0);

  const verdict = counts.critical > 0
    ? { label: "Do Not Merge", detail: `${counts.critical} critical findings require review`, color: "#cf222e", bg: "#ffebe9", icon: <Ban size={20} color="#fff" /> }
    : counts.high > 0
      ? { label: "Do Not Merge", detail: `${counts.high} high-severity findings require review`, color: "#bf8700", bg: "#fff8c5", icon: <AlertTriangle size={20} color="#fff" /> }
      : counts.medium > 0
        ? { label: "Review Recommended", detail: `${counts.medium} medium-severity findings require review`, color: "#0969da", bg: "#dbeafe", icon: <AlertCircle size={20} color="#fff" /> }
        : counts.low > 0
          ? { label: "Review Recommended", detail: `${counts.low} low-severity findings require review`, color: "#1a7f37", bg: "#dafbe1", icon: <AlertCircle size={20} color="#fff" /> }
          : { label: "No Findings Stored", detail: "No ingested findings are currently stored for this repo", color: "#1a7f37", bg: "#dafbe1", icon: <CheckCircle2 size={20} color="#fff" /> };
  const severityItems = [
    { count: counts.critical, label: "Critical", key: "CRITICAL" as Severity },
    { count: counts.high, label: "High", key: "HIGH" as Severity },
    { count: counts.medium, label: "Medium", key: "MEDIUM" as Severity },
    { count: counts.low, label: "Low", key: "LOW" as Severity },
  ];
  const highlightedSeverity = severityItems.find((item) => item.count > 0)?.key;

  const refresh = async () => {
    setReadyContextKey(null);
    setRefreshing(true);
    try {
      await onRefresh();
      setFindingsReload((value) => value + 1);
    } catch (error) {
      setReadyContextKey(contextKey);
      throw error;
    } finally {
      setRefreshing(false);
    }
  };

  const updateStatus = async (findingId: number, status: Finding["status"]) => {
    setStatusError(null);
    try {
      await onStatusChange(findingId, status);
      setFindingsReload((value) => value + 1);
    } catch (err) {
      setStatusError(err instanceof Error ? err.message : "Could not update finding status");
    }
  };

  const loadMoreFindings = async () => {
    setFindingsLoading(true);
    setFindingsError(null);
    try {
      const page = await api.findings(repo.id, effectivePullNumber, {
        tool: toolFilter === "ALL" ? undefined : toolFilter,
        severity: severityFilter === "ALL" ? undefined : severityFilter,
        status: statusFilter === "ALL" ? undefined : statusFilter,
        keyword: keywordFilter || undefined,
        limit: 100,
        offset: findingsPage.items.length,
      });
      setFindingsPage((current) => {
        const items = [...current.items, ...page.items];
        return { ...page, items: Array.from(new Map(items.map((finding) => [finding.id, finding])).values()) };
      });
    } catch (err) {
      setFindingsError(err instanceof Error ? err.message : "Could not load more findings");
    } finally {
      setFindingsLoading(false);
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
            <span style={{ color: "#8b949e", fontSize: "14px" }}>Security Overview</span>
          </div>
          <button onClick={() => onNavigate("dashboard")} style={{ color: "#58a6ff", background: "none", border: "none", cursor: "pointer", fontSize: "13px" }}>
            Back to Dashboard
          </button>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-6 py-6">
        <div className="mb-6">
          <h1 className="font-semibold mb-1" style={{ fontSize: "22px", color: "var(--foreground)" }}>Security Overview</h1>
          <p style={{ color: "var(--muted-foreground)", fontSize: "14px" }}>
            Review stored scanner findings, branch context, and AI-assisted PR feedback for the selected repository.
          </p>
        </div>

        {contextLoading ? (
          <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
            <RefreshCw size={18} className="mx-auto mb-3 animate-spin text-blue-600" />
            Loading security context...
          </div>
        ) : (
        <>
        <div className="rounded-xl p-4 mb-5 flex flex-wrap items-center justify-between gap-4" style={{ background: verdict.bg, border: `1px solid ${verdict.color}44` }}>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0" style={{ background: verdict.color }}>
              {verdict.icon}
            </div>
            <div>
              <div className="font-bold" style={{ fontSize: "16px", color: verdict.color }}>{verdict.label}</div>
              <div style={{ fontSize: "13px", color: verdict.color }}>{verdict.detail}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {severityItems.map((item) => {
              const highlighted = item.key === highlightedSeverity;
              const colors = SEV_CONFIG[item.key];
              return (
                <div key={item.label} className="flex h-[52px] w-16 flex-col items-center justify-center rounded-lg bg-white text-center" style={{ border: "1px solid var(--border)" }}>
                  <div style={{ fontSize: "18px", fontWeight: 800, color: highlighted ? colors.color : "var(--foreground)", lineHeight: 1 }}>{item.count}</div>
                  <div style={{ fontSize: "10px", color: highlighted ? colors.color : "var(--muted-foreground)", fontWeight: 600 }}>{item.label}</div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl p-5 mb-6 flex flex-wrap items-center justify-between gap-4" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
          <div>
            <div className="flex items-center gap-2 mb-1">
              <h1 className="font-semibold" style={{ fontSize: "20px" }}>{repo.name}</h1>
              <span className="px-2 py-0.5 rounded-full" style={{ background: "var(--secondary)", color: "var(--primary)", fontSize: "11px", fontWeight: 600 }}>{repo.default_branch ?? "branch n/a"}</span>
            </div>
            <div style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
              {repo.github_url} · {repo.scan_count} scans · {repo.finding_count} findings
            </div>
            <div style={{ color: "var(--muted-foreground)", fontSize: "12px", marginTop: "6px", fontFamily: "var(--font-mono)" }}>
              {selectedContext ? scanContextLabel(selectedContext) : repo.default_branch ? `Default branch: ${repo.default_branch}` : "No branch context selected"}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={refresh} disabled={refreshing} className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-wait disabled:opacity-50">
              <RefreshCw size={14} className={refreshing ? "animate-spin" : ""} />
              Refresh
            </button>
            <button onClick={onRemediateAll} className="flex items-center gap-2 rounded-lg transition-all hover:opacity-90" style={{ background: "var(--surface-navy)", color: "#e6edf3", border: "1px solid var(--sidebar-border)", padding: "9px 16px", fontSize: "13px", fontWeight: 500, cursor: "pointer" }}>
              <Play size={14} />
              Remediate all findings
            </button>
          </div>
        </div>

        {scanContexts.length > 0 && (
          <div className="rounded-xl p-5 mb-6" style={{ background: "var(--card)", border: "1px solid var(--border)" }}>
            <label style={{ display: "block", fontSize: "12px", color: "var(--muted-foreground)", marginBottom: "6px" }}>Security context</label>
            <select
              value={effectivePullNumber ?? ""}
              onChange={(event) => onSelectPullNumber(event.target.value ? Number(event.target.value) : null)}
              style={{ width: "100%", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "10px 12px", fontSize: "14px", outline: "none" }}
            >
              <option value="">Select a stored PR context</option>
              {scanContexts.map((scan) => <option key={scan.pull_number ?? scan.id} value={scan.pull_number ?? ""}>{scanContextLabel(scan)}</option>)}
            </select>
          </div>
        )}

        <div className="rounded-xl mb-6 overflow-hidden" style={{ border: "1px solid var(--border)" }}>
          <button
            type="button"
            onClick={() => setFindingsOpen((open) => !open)}
            className="w-full px-5 py-4 flex items-center gap-3 text-left"
            style={{ background: "var(--surface-navy)", border: "none", borderBottom: findingsOpen ? "1px solid var(--sidebar-border)" : "none", cursor: "pointer" }}
          >
            <Shield size={18} color="#58a6ff" />
            <div className="flex-1">
              <span className="font-semibold" style={{ color: "#e6edf3", fontSize: "14px" }}>Stored Findings</span>
              <span style={{ color: "#57606a", fontSize: "11px", marginLeft: "8px" }}>
                {filteredFindingsCount} of {findingsPage.total} matching shown · latest ingested workflow · grouped by tool
              </span>
            </div>
            {findingsOpen ? <ChevronDown size={16} color="#8b949e" /> : <ChevronRight size={16} color="#8b949e" />}
          </button>
          {findingsOpen && (
          <div className="p-5 space-y-4" style={{ background: "var(--card)" }}>
            {statusError && (
              <div className="flex items-start gap-2 p-3 rounded-lg" style={{ background: "#ffebe9", border: "1px solid #cf222e33", color: "#86181d", fontSize: "12px" }}>
                <AlertCircle size={13} />
                {statusError}
              </div>
            )}
            {findingsError && (
              <div className="flex items-start gap-2 p-3 rounded-lg" style={{ background: "#ffebe9", border: "1px solid #cf222e33", color: "#86181d", fontSize: "12px" }}>
                <AlertCircle size={13} />
                {findingsError}
              </div>
            )}
            {contextFindingsCount > 0 && (
              <div className="space-y-3">
                <div className="grid gap-3 md:grid-cols-3">
                  <label style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                    Tool
                    <select value={toolFilter} disabled={findingsLoading} onChange={(event) => setToolFilter(event.target.value)} style={{ display: "block", width: "100%", marginTop: "6px", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "9px 10px", fontSize: "13px", color: "var(--foreground)" }}>
                      <option value="ALL">All tools</option>
                      {toolOptions.map((tool) => <option key={tool} value={tool}>{tool}</option>)}
                    </select>
                  </label>
                  <label style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                    Severity
                    <select value={severityFilter} disabled={findingsLoading} onChange={(event) => setSeverityFilter(event.target.value as Severity | "ALL")} style={{ display: "block", width: "100%", marginTop: "6px", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "9px 10px", fontSize: "13px", color: "var(--foreground)" }}>
                      <option value="ALL">All severities</option>
                      {(Object.keys(SEV_CONFIG) as Severity[]).map((severity) => <option key={severity} value={severity}>{SEV_CONFIG[severity].label}</option>)}
                    </select>
                  </label>
                  <label style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                    Status
                    <select value={statusFilter} disabled={findingsLoading} onChange={(event) => setStatusFilter(event.target.value as FindingStatus | "ALL")} style={{ display: "block", width: "100%", marginTop: "6px", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "9px 10px", fontSize: "13px", color: "var(--foreground)" }}>
                      <option value="ALL">All statuses</option>
                      {STATUS_OPTIONS.map((status) => <option key={status} value={status}>{status.toLowerCase().replace("_", " ")}</option>)}
                    </select>
                  </label>
                </div>
                <label style={{ display: "block", fontSize: "12px", color: "var(--muted-foreground)" }}>
                  Keyword search
                  <input
                    type="search"
                    value={keywordInput}
                    onChange={(event) => setKeywordInput(event.target.value)}
                    placeholder="Search descriptions, paths, URLs, CWE, evidence, solutions..."
                    style={{ display: "block", width: "100%", marginTop: "6px", background: "var(--input-background)", border: "1px solid var(--border)", borderRadius: "8px", padding: "9px 10px", fontSize: "13px", color: "var(--foreground)" }}
                  />
                </label>
              </div>
            )}
            {scanContexts.length > 1 && !effectivePullNumber ? (
              <div className="p-8 text-center" style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
                Select a stored PR context to view findings for one branch.
              </div>
            ) : findingsLoading && findingsPage.items.length === 0 ? (
              <div className="p-8 text-center" style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
                Loading stored findings...
              </div>
            ) : contextFindingsCount === 0 ? (
              <div className="p-8 text-center" style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
                No findings are stored for this repository yet. Ingest a completed PR scan to populate this view.
              </div>
            ) : groupedFindings.length === 0 ? (
              <div className="p-8 text-center" style={{ color: "var(--muted-foreground)", fontSize: "13px" }}>
                No findings match the selected filters.
              </div>
            ) : (
              <>
                {groupedFindings.map((group) => (
                  <div key={group.tool} className="space-y-2">
                    <div className="flex items-center justify-between" style={{ color: "var(--muted-foreground)", fontSize: "11px", fontFamily: "var(--font-mono)", fontWeight: 700 }}>
                      <span>{group.tool}</span>
                      <span>{group.findings.length} loaded finding{group.findings.length === 1 ? "" : "s"}</span>
                    </div>
                    {group.findings.map((finding) => (
                      <FindingRow
                        key={finding.id}
                        finding={finding}
                        expanded={expanded === finding.id}
                        onToggle={() => setExpanded(expanded === finding.id ? null : finding.id)}
                        onStatusChange={(status) => updateStatus(finding.id, status)}
                        onRemediate={() => onRemediateFinding(finding)}
                      />
                    ))}
                  </div>
                ))}
                {findingsPage.has_more && (
                  <div className="flex justify-center pt-2">
                    <button
                      type="button"
                      onClick={loadMoreFindings}
                      disabled={findingsLoading}
                      className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-wait disabled:opacity-50"
                    >
                      {findingsLoading ? "Loading..." : `Load more findings (${findingsPage.items.length} of ${findingsPage.total})`}
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
          )}
        </div>

        <ReviewPanel
          repositoryId={repo.id}
          pullRequests={pullRequests}
          selectedPullNumber={selectedPullNumber}
          storedFeedback={repo.latest_pr_review_feedback}
          storedSummary={repo.latest_pr_review_summary}
          storedSecurityFinding={repo.latest_pr_review_security_finding}
          stale={repo.latest_pr_review_stale}
          operation={reviewOperation}
          onReviewPr={onReviewPr}
        />

        <div className="rounded-xl overflow-hidden mb-6" style={{ border: "1px solid var(--border)" }}>
          <button
            type="button"
            onClick={() => setNotesOpen((open) => !open)}
            className="w-full px-5 py-4 flex items-center gap-3 text-left"
            style={{ background: "var(--muted)", border: "none", borderBottom: notesOpen ? "1px solid var(--border)" : "none", cursor: "pointer" }}
          >
            <FileText size={18} color="var(--muted-foreground)" />
            <div className="flex-1">
              <span className="font-semibold" style={{ color: "var(--foreground)", fontSize: "14px" }}>Local Developer Notes</span>
              <span style={{ color: "var(--muted-foreground)", fontSize: "11px", marginLeft: "8px" }}>not persisted</span>
            </div>
            {notesOpen ? <ChevronDown size={16} color="var(--muted-foreground)" /> : <ChevronRight size={16} color="var(--muted-foreground)" />}
          </button>
          {notesOpen && <div style={{ background: "var(--card)" }}>
            <textarea
              value={devNotes}
              onChange={(event) => setDevNotes(event.target.value)}
              placeholder="Add temporary implementation notes or ticket references here."
              style={{ width: "100%", minHeight: "110px", border: "none", outline: "none", padding: "16px", fontSize: "13px", color: "var(--foreground)", background: "transparent", resize: "vertical", fontFamily: "var(--font-mono)", boxSizing: "border-box" }}
            />
          </div>}
        </div>
        </>
        )}
      </div>
    </div>
  );
}
