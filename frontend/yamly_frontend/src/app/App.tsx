import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, LogOut } from "lucide-react";
import { api, DashboardSummary, Finding, GitHubConnection, PollingCheckResult, PollingSettings, PullRequestSummary, Repository, ScanRun } from "./api";
import { LoginScreen } from "./components/LoginScreen";
import { RepoDashboard } from "./components/RepoDashboard";
import { PipelineScreen } from "./components/PipelineScreen";
import { RepoOverview, ReviewOperation } from "./components/RepoOverview";
import { SandboxFixScreen } from "./components/SandboxFixScreen";
import yamlyLogo from "../imports/yamly_transparent_background.png";

type Screen = "login" | "dashboard" | "pipeline" | "repo-overview" | "sandbox-fix";

const BREADCRUMB_STEPS: { id: Screen; label: string }[] = [
  { id: "dashboard", label: "Repository Dashboard" },
  { id: "pipeline", label: "Scan Runs" },
  { id: "repo-overview", label: "Security Overview" },
  { id: "sandbox-fix", label: "AI Attack & Remediation" },
];

function ScreenFlowBreadcrumb({
  current,
  selectedRepo,
  onNavigate,
  onSignOut,
}: {
  current: Screen;
  selectedRepo: Repository | null;
  onNavigate: (s: Screen) => void;
  onSignOut: () => void;
}) {
  if (current === "login") return null;
  const steps = current === "sandbox-fix"
    ? BREADCRUMB_STEPS
    : BREADCRUMB_STEPS.filter((s) => s.id !== "sandbox-fix");

  return (
    <div
      className="fixed bottom-0 left-0 right-0 z-40 flex items-center gap-2 py-3 px-6"
      style={{ background: "rgba(13,17,23,0.96)", backdropFilter: "blur(8px)", borderTop: "1px solid #21262d" }}
    >
      <div className="flex items-center gap-2 mr-3">
        <div className="h-6 w-6 overflow-hidden">
          <img src={yamlyLogo} alt="" className="h-full w-full scale-[1.3] object-cover brightness-0 invert" />
        </div>
        <span style={{ color: "#e6edf3", fontSize: "12px", fontWeight: 700 }}>YAMLY</span>
        <span style={{ color: "#30363d" }}>|</span>
      </div>
      <span style={{ color: "#57606a", fontSize: "11px", marginRight: "4px" }}>
        {selectedRepo ? selectedRepo.name : "Flow"}:
      </span>
      {steps.map((step, i) => {
        const disabled = step.id !== "dashboard" && !selectedRepo;
        return (
          <div key={step.id} className="flex items-center gap-2">
            <button
              onClick={() => !disabled && onNavigate(step.id)}
              disabled={disabled}
              className="flex items-center gap-1.5 px-3 py-1 rounded-full transition-all"
              style={{
                background: current === step.id ? "var(--blue-600)" : "#21262d",
                color: disabled ? "#3d444d" : current === step.id ? "#fff" : "#8b949e",
                border: `1px solid ${current === step.id ? "var(--blue-600)" : "#30363d"}`,
                fontSize: "11px",
                fontWeight: current === step.id ? 600 : 400,
                cursor: disabled ? "not-allowed" : "pointer",
              }}
            >
              {step.label}
            </button>
            {i < steps.length - 1 && <ArrowRight size={12} style={{ color: "#30363d" }} />}
          </div>
        );
      })}
      <div className="flex-1" />
      <button
        onClick={onSignOut}
        className="flex items-center gap-1.5 px-3 py-1 rounded-full transition-opacity hover:opacity-70"
        style={{ background: "none", color: "#57606a", border: "1px solid #21262d", fontSize: "11px", cursor: "pointer" }}
      >
        <LogOut size={10} />
        Reset connection view
      </button>
    </div>
  );
}

export default function App() {
  const [screen, setScreen] = useState<Screen>("login");
  const [connection, setConnection] = useState<GitHubConnection | null>(null);
  const [repos, setRepos] = useState<Repository[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [selectedRepoId, setSelectedRepoId] = useState<number | null>(null);
  const [selectedPullNumber, setSelectedPullNumber] = useState<number | null>(null);
  const [selectedSandboxFinding, setSelectedSandboxFinding] = useState<Finding | null>(null);
  const [pullRequests, setPullRequests] = useState<PullRequestSummary[]>([]);
  const [allScans, setAllScans] = useState<ScanRun[]>([]);
  const [scans, setScans] = useState<ScanRun[]>([]);
  const [pollingSettings, setPollingSettings] = useState<PollingSettings | null>(null);
  const [pollingResult, setPollingResult] = useState<PollingCheckResult | null>(null);
  const [pollingError, setPollingError] = useState<string | null>(null);
  const [newScanPulls, setNewScanPulls] = useState<Record<number, number[]>>({});
  const [reviewOperation, setReviewOperation] = useState<ReviewOperation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const reviewRunningRef = useRef(false);

  const selectedRepo = useMemo(
    () => repos.find((repo) => repo.id === selectedRepoId) ?? null,
    [repos, selectedRepoId],
  );

  const loadConnection = useCallback(async () => {
    const value = await api.connection();
    setConnection(value);
    return value;
  }, []);

  const loadRepos = useCallback(async () => {
    const [repoRows, dashboardSummary] = await Promise.all([
      api.repositories(),
      api.dashboard(),
    ]);
    setRepos(repoRows);
    setDashboard(dashboardSummary);
    setSelectedRepoId((current) => current ?? repoRows[0]?.id ?? null);
    return repoRows;
  }, []);

  const loadRepoDetails = useCallback(async (repoId: number, pullNumber?: number | null) => {
    const [allScanRows, scanRows] = await Promise.all([
      api.scans(repoId),
      api.scans(repoId, pullNumber),
    ]);
    setAllScans(allScanRows);
    setScans(scanRows);
  }, []);

  const loadPullRequests = useCallback(async (repoId: number) => {
    try {
      setPullRequests(await api.pullRequests(repoId));
    } catch {
      setPullRequests([]);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setError(null);
    const [currentConnection, currentPollingSettings] = await Promise.all([
      loadConnection(),
      api.pollingSettings(),
    ]);
    setPollingSettings(currentPollingSettings);
    if (currentConnection.connected) {
      const repoRows = await loadRepos();
      const repoId = selectedRepoId ?? repoRows[0]?.id;
      if (repoId) {
        const repo = repoRows.find((item) => item.id === repoId);
        const pullNumber = selectedPullNumber ?? repo?.last_selected_pull_number ?? null;
        setSelectedPullNumber(pullNumber);
        await loadRepoDetails(repoId, pullNumber);
      }
    }
  }, [loadConnection, loadRepoDetails, loadRepos, selectedPullNumber, selectedRepoId]);

  useEffect(() => {
    refreshAll()
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load YAMLY data"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedRepoId || !connection?.connected) return;
    Promise.all([
      loadRepoDetails(selectedRepoId, selectedPullNumber),
      loadPullRequests(selectedRepoId),
    ]).catch((err) => setError(err instanceof Error ? err.message : "Could not load repository data"));
  }, [connection?.connected, loadPullRequests, loadRepoDetails, selectedPullNumber, selectedRepoId]);

  useEffect(() => {
    if (!connection?.connected || screen === "login" || !pollingSettings?.enabled) return;
    let cancelled = false;
    let timer: number | undefined;

    const poll = async () => {
      try {
        const result = await api.pollScans();
        if (cancelled) return;
        setPollingResult(result);
        setPollingError(null);
        setPollingSettings((current) => current ? { ...current, last_checked_at: result.checked_at } : current);
        if (result.new_results.length > 0) {
          setNewScanPulls((current) => {
            const next = { ...current };
            result.new_results.forEach(({ repository_id, pull_number }) => {
              next[repository_id] = Array.from(new Set([...(next[repository_id] ?? []), pull_number]));
            });
            return next;
          });
        }
        if (result.performed && !reviewRunningRef.current) {
          await loadRepos();
          if (selectedRepoId) {
            await Promise.all([
              loadRepoDetails(selectedRepoId, selectedPullNumber),
              loadPullRequests(selectedRepoId),
            ]);
          }
        }
      } catch (err) {
        if (!cancelled) setPollingError(err instanceof Error ? err.message : "Automatic scan polling failed");
      } finally {
        if (!cancelled) timer = window.setTimeout(poll, pollingSettings.interval_minutes * 60_000);
      }
    };

    poll();
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [connection?.connected, loadPullRequests, loadRepoDetails, loadRepos, pollingSettings?.enabled, pollingSettings?.interval_minutes, screen, selectedPullNumber, selectedRepoId]);

  const navigate = (next: Screen) => {
    setScreen(next);
    window.scrollTo(0, 0);
  };

  const handleConnected = async (value: GitHubConnection) => {
    setConnection(value);
    await loadRepos();
    navigate("dashboard");
  };

  const handleRepoCreated = async (repo: Repository) => {
    await loadRepos();
    setSelectedRepoId(repo.id);
    setSelectedPullNumber(repo.last_selected_pull_number);
    await Promise.all([loadPullRequests(repo.id), loadRepoDetails(repo.id, repo.last_selected_pull_number)]);
  };

  const handleSelectRepo = async (repo: Repository, target: Screen) => {
    const pullNumber = repo.last_selected_pull_number;
    setSelectedRepoId(repo.id);
    setSelectedPullNumber(pullNumber);
    await Promise.all([loadPullRequests(repo.id), loadRepoDetails(repo.id, pullNumber)]);
    navigate(target);
  };

  const handleSelectPullNumber = async (pullNumber: number | null) => {
    if (!selectedRepoId) return;
    setSelectedPullNumber(pullNumber);
    if (pullNumber) {
      await api.updateSelectedContext(selectedRepoId, pullNumber);
      await loadRepos();
    }
    await loadRepoDetails(selectedRepoId, pullNumber);
  };

  const handleDeleteRepo = async (repo: Repository) => {
    await api.deleteRepository(repo.id);
    setSelectedRepoId((current) => (current === repo.id ? null : current));
    await loadRepos();
  };

  const handleReviewPr = useCallback(async (pullNumber: number, postComment: boolean) => {
    const repositoryId = selectedRepoId;
    if (!repositoryId || reviewRunningRef.current) return;

    reviewRunningRef.current = true;
    setReviewOperation({
      repositoryId,
      pullNumber,
      status: "running",
      error: null,
      commentNotice: null,
    });

    try {
      let result: Record<string, unknown>;
      try {
        result = await api.reviewGitHubPr(repositoryId, pullNumber, postComment);
      } catch (err) {
        setReviewOperation({
          repositoryId,
          pullNumber,
          status: "failed",
          error: err instanceof Error ? err.message : "Could not run PR review",
          commentNotice: null,
        });
        return;
      }

      const commentError = typeof result.comment_error === "string" ? result.comment_error : null;
      try {
        await Promise.all([
          loadRepos(),
          loadRepoDetails(repositoryId, pullNumber),
          loadPullRequests(repositoryId),
        ]);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Review completed, but refreshed data could not be loaded");
      }
      setReviewOperation({
        repositoryId,
        pullNumber,
        status: "succeeded",
        error: null,
        commentNotice: postComment
          ? commentError
            ? `Review completed, but the GitHub comment was not posted: ${commentError}`
            : "Review completed and posted to GitHub."
          : null,
      });
    } finally {
      reviewRunningRef.current = false;
    }
  }, [loadPullRequests, loadRepoDetails, loadRepos, selectedRepoId]);

  const markScanViewed = (repoId: number, pullNumber: number) => {
    setNewScanPulls((current) => {
      const remaining = (current[repoId] ?? []).filter((value) => value !== pullNumber);
      if (remaining.length === (current[repoId] ?? []).length) return current;
      const next = { ...current };
      if (remaining.length) next[repoId] = remaining;
      else delete next[repoId];
      return next;
    });
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: "var(--surface-dark)", color: "#e6edf3" }}>
        Loading YAMLY...
      </div>
    );
  }

  return (
    <div className="size-full" style={{ paddingBottom: screen !== "login" ? "52px" : "0" }}>
      {screen === "login" && (
        <LoginScreen
          connection={connection}
          error={error}
          onConnected={handleConnected}
          onContinue={() => navigate("dashboard")}
        />
      )}
      {screen === "dashboard" && (
        <RepoDashboard
          connection={connection}
          repos={repos}
          dashboard={dashboard}
          error={error}
          pollingSettings={pollingSettings}
          pollingResult={pollingResult}
          pollingError={pollingError}
          newScanRepoIds={Object.keys(newScanPulls).map(Number)}
          onUpdatePolling={async (payload) => {
            const updated = await api.updatePollingSettings(payload);
            setPollingSettings(updated);
            setPollingError(null);
          }}
          onRefresh={refreshAll}
          onRepoCreated={handleRepoCreated}
          onDeleteRepo={handleDeleteRepo}
          onOpenRepo={(repo) => handleSelectRepo(repo, "repo-overview")}
          onViewScans={(repo) => handleSelectRepo(repo, "pipeline")}
        />
      )}
      {screen === "pipeline" && selectedRepo && (
        <PipelineScreen
          repo={selectedRepo}
          pullRequests={pullRequests}
          selectedPullNumber={selectedPullNumber}
          scans={allScans}
          newPullNumbers={newScanPulls[selectedRepo.id] ?? []}
          onScanViewed={(pullNumber) => markScanViewed(selectedRepo.id, pullNumber)}
          onSelectPullNumber={handleSelectPullNumber}
          onRefresh={() => Promise.all([
            loadRepoDetails(selectedRepo.id, selectedPullNumber),
            loadPullRequests(selectedRepo.id),
          ]).then(() => undefined)}
          onIngest={async (pullNumber) => {
            const result = await api.ingestScan(selectedRepo.id, pullNumber);
            setSelectedPullNumber(pullNumber);
            await Promise.all([loadRepoDetails(selectedRepo.id, pullNumber), loadRepos()]);
            return result;
          }}
          onNavigate={(s) => navigate(s as Screen)}
        />
      )}
      {screen === "repo-overview" && selectedRepo && (
        <RepoOverview
          repo={selectedRepo}
          scans={allScans}
          pullRequests={pullRequests}
          selectedPullNumber={selectedPullNumber}
          reviewOperation={reviewOperation}
          onSelectPullNumber={handleSelectPullNumber}
          onRefresh={() => loadRepoDetails(selectedRepo.id, selectedPullNumber)}
          onStatusChange={async (findingId, status) => {
            await api.updateFindingStatus(findingId, status);
            await loadRepoDetails(selectedRepo.id, selectedPullNumber);
          }}
          onReviewPr={handleReviewPr}
          onRemediateFinding={(finding) => {
            setSelectedSandboxFinding(finding);
            navigate("sandbox-fix");
          }}
          onRemediateAll={() => {
            setSelectedSandboxFinding(null);
            navigate("sandbox-fix");
          }}
          onNavigate={(s) => navigate(s as Screen)}
        />
      )}
      {screen === "sandbox-fix" && (
        <SandboxFixScreen
          repositoryName={selectedRepo?.name ?? null}
          selectedPullNumber={selectedPullNumber}
          selectedFinding={selectedSandboxFinding}
          onNavigate={(s) => navigate(s as Screen)}
        />
      )}

      <ScreenFlowBreadcrumb
        current={screen}
        selectedRepo={selectedRepo}
        onNavigate={navigate}
        onSignOut={() => navigate("login")}
      />
    </div>
  );
}
