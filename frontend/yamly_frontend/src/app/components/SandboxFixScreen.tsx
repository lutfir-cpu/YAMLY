import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Clock3,
  Code2,
  FileWarning,
  Loader2,
  ShieldAlert,
  Wrench,
  XCircle,
} from "lucide-react";
import { Finding } from "../api";
import sandboxFixture from "../fixtures/sandbox-results.json";
import yamlyLogo from "../../imports/yamly_transparent_background.png";

interface SandboxFixScreenProps {
  repositoryName: string | null;
  selectedPullNumber: number | null;
  selectedFinding: Finding | null;
  onNavigate: (screen: string) => void;
}

type SandboxResult = (typeof sandboxFixture.results)[number];

interface Milestone {
  label: string;
  at: string;
}

const RESULTS = sandboxFixture.results;
const SUPPORTED_REPOSITORY = "yamly-cwe78-demo";
const SUPPORTED_PULL = 3;

if (RESULTS.length !== 2 || RESULTS.some((result) => result.repository_context.pull_request.number !== SUPPORTED_PULL)) {
  throw new Error("Sandbox fixture must contain two PR #3 results");
}

function resultFor(finding: Finding) {
  return RESULTS.find((result) => (
    result.selected_vulnerability.cwe === finding.cwe?.split(":", 1)[0].trim()
    && result.selected_vulnerability.location.file === finding.file_path
    && result.selected_vulnerability.location.line === finding.line
  ));
}

function eventAt(result: SandboxResult, code: string, attempt?: number) {
  return result.run_lifecycle.progress_events.find(
    (event) => event.code === code && (attempt === undefined || ("attempt" in event && event.attempt === attempt)),
  )?.at ?? result.run_lifecycle.timestamps.completed_at;
}

function milestonesFor(result: SandboxResult): Milestone[] {
  return [
    {
      label: "Loading vulnerability context",
      at: result.run_lifecycle.timestamps.started_at,
    },
    {
      label: "Preparing isolated target",
      at: eventAt(result, "VULNERABLE_TARGET_START"),
    },
    {
      label: "Confirming the initial exploit",
      at: eventAt(result, "PERSIST_RED_ATTEMPT", 1),
    },
    ...[1, 2, 3].map((attempt) => ({
      label: `Remediation cycle ${attempt}`,
      at: eventAt(result, "PERSIST_PATCH_ATTEMPT", attempt),
    })),
    {
      label: "Finalizing outcome",
      at: eventAt(result, "RUN_FINISHED"),
    },
  ];
}

function offsetSeconds(start: string, current: string) {
  return Math.max(0, Math.round((new Date(current).getTime() - new Date(start).getTime()) / 1000));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-SG", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

function shortSha(value: string) {
  return value.slice(0, 8);
}

function statusTone(status: string) {
  if (["PASSED", "APPROVED", "SUCCEEDED"].includes(status)) {
    return "border-emerald-200 bg-emerald-50 text-emerald-700";
  }
  if (["FAILED", "MALFORMED", "EXPLOIT_REPRODUCED"].includes(status)) {
    return "border-rose-200 bg-rose-50 text-rose-700";
  }
  return "border-amber-200 bg-amber-50 text-amber-700";
}

function retryReason(result: SandboxResult, attempt: number) {
  const policy = result.remediation_result.policy_validation.attempts.find((item) => item.attempt === attempt);
  const tests = result.remediation_result.test_results.find((item) => item.attempt === attempt);
  const replay = result.remediation_result.attack_replay_after_patch;
  const replayed = "attempts_replayed" in replay && replay.attempts_replayed.includes(attempt);

  const reason = policy?.decision === "MALFORMED"
    ? "The generated diff was malformed and could not be tested."
    : tests?.overall === "FAILED"
      ? "A required verification check failed."
      : replayed
        ? "The vulnerability remained reproducible after patching."
        : "The patch did not satisfy every required acceptance check.";
  return attempt === 3
    ? `${reason} Automatic remediation was exhausted; human review is required.`
    : reason;
}

function PageHeader({ repositoryName, onNavigate }: Pick<SandboxFixScreenProps, "repositoryName" | "onNavigate">) {
  return (
    <header className="sticky top-0 z-30 border-b border-[#21262d] bg-[#0d1117]">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <div className="h-8 w-8 shrink-0 overflow-hidden">
            <img src={yamlyLogo} alt="" className="h-full w-full scale-[1.3] object-cover brightness-0 invert" />
          </div>
          <span className="text-[15px] font-bold text-[#e6edf3]">YAMLY</span>
          <span className="hidden text-[#30363d] sm:inline">/</span>
          <span className="hidden truncate text-sm text-[#8b949e] sm:inline">{repositoryName ?? "Repository"}</span>
          <span className="hidden text-[#30363d] md:inline">/</span>
          <span className="hidden text-sm font-medium text-[#58a6ff] md:inline">AI Attack &amp; Remediation</span>
        </div>
        <button
          onClick={() => onNavigate("repo-overview")}
          className="flex shrink-0 items-center gap-1.5 text-xs text-[#8b949e] transition-opacity hover:opacity-70 sm:text-sm"
        >
          <ArrowLeft size={14} />
          <span className="hidden sm:inline">Back to Security Overview</span>
          <span className="sm:hidden">Back</span>
        </button>
      </div>
    </header>
  );
}

function EmptyState({
  repositoryName,
  title,
  description,
  onNavigate,
}: Pick<SandboxFixScreenProps, "repositoryName" | "onNavigate"> & { title: string; description: string }) {
  return (
    <div className="min-h-screen bg-slate-50">
      <PageHeader repositoryName={repositoryName} onNavigate={onNavigate} />
      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
        <h1 className="text-xl font-semibold text-slate-900 sm:text-2xl">AI Attack &amp; Remediation</h1>
        <section className="mt-6 rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
            <ShieldAlert size={22} />
          </div>
          <h2 className="mt-4 text-base font-semibold text-slate-900">{title}</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-slate-500">{description}</p>
          <button
            onClick={() => onNavigate("repo-overview")}
            className="mt-5 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
          >
            <ArrowLeft size={14} />
            Back to Security Overview
          </button>
        </section>
      </main>
    </div>
  );
}

function RunProgress({
  milestones,
  completed,
}: {
  milestones: Milestone[];
  completed: number;
}) {
  const [open, setOpen] = useState(false);
  const active = Math.min(completed, milestones.length - 1);
  const progress = completed >= milestones.length ? 100 : Math.round((completed / milestones.length) * 100);

  return (
    <section className="mb-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="w-full px-5 py-4 text-left hover:bg-slate-50"
        aria-expanded={open}
      >
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            {completed >= milestones.length ? (
              <CheckCircle2 size={17} className="shrink-0 text-emerald-600" />
            ) : (
              <Loader2 size={17} className="shrink-0 animate-spin text-blue-600" />
            )}
            <div className="min-w-0">
              <h2 className="text-xs font-medium text-slate-500">Run progress</h2>
              <p className="truncate text-sm font-semibold text-slate-900">
                {completed >= milestones.length ? "Run complete" : milestones[active].label}
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-3">
            <span className="text-xs font-semibold text-slate-500">{progress}%</span>
            {open ? <ChevronDown size={16} className="text-slate-500" /> : <ChevronRight size={16} className="text-slate-500" />}
          </div>
        </div>
        <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-slate-100">
          <div
            className={`h-full rounded-full bg-blue-600 transition-[width] duration-500 ${completed < milestones.length ? "animate-pulse" : ""}`}
            style={{ width: `${progress}%` }}
          />
        </div>
      </button>
      {open && (
        <div className="divide-y divide-slate-100 border-t border-slate-200">
          {milestones.map((milestone, index) => {
            const done = index < completed;
            const current = index === completed && completed < milestones.length;
            return (
              <div key={milestone.label} className={`flex items-center gap-3 px-5 py-3 ${current ? "bg-blue-50/60" : ""}`}>
                {done ? (
                  <CheckCircle2 size={15} className="shrink-0 text-emerald-600" />
                ) : current ? (
                  <Loader2 size={15} className="shrink-0 animate-spin text-blue-600" />
                ) : (
                  <Circle size={15} className="shrink-0 text-slate-300" />
                )}
                <span className={`min-w-0 flex-1 text-xs font-semibold ${current ? "text-blue-800" : done ? "text-slate-800" : "text-slate-400"}`}>
                  {milestone.label}
                </span>
                <span className="shrink-0 font-mono text-[10px] text-slate-400">
                  {new Date(milestone.at).toLocaleTimeString("en-SG", { hour12: false })}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

function AttackResult({ result }: { result: SandboxResult }) {
  const finding = result.selected_vulnerability;
  const attack = result.attack_result;
  return (
    <section className="mb-6 overflow-hidden rounded-xl border border-rose-200 bg-white shadow-sm">
      <div className="flex items-start gap-3 border-b border-rose-100 bg-rose-50 px-5 py-4">
        <ShieldAlert size={18} className="mt-0.5 shrink-0 text-rose-700" />
        <div>
          <h2 className="text-sm font-semibold text-rose-900">Initial Red verification: Exploit confirmed</h2>
          <p className="mt-1 text-xs leading-5 text-rose-800">{attack.summary}</p>
        </div>
      </div>
      <div className="grid gap-4 p-5 sm:grid-cols-2">
        <div>
          <div className="text-xs font-medium text-slate-500">Finding</div>
          <div className="mt-1 text-sm font-semibold text-slate-900">{finding.cwe}: {finding.cwe_name}</div>
          <div className="mt-1 font-mono text-xs text-slate-500">{finding.location.file}:{finding.location.line}</div>
        </div>
        <div>
          <div className="text-xs font-medium text-slate-500">Verification evidence</div>
          <div className="mt-1 text-sm font-semibold text-rose-700">Canary observed</div>
          <div className="mt-1 text-xs text-slate-500">{attack.evidence.duration_ms} ms · exit {attack.evidence.exit_code}</div>
        </div>
        <details className="sm:col-span-2 rounded-lg border border-slate-200 bg-slate-50">
          <summary className="cursor-pointer px-4 py-3 text-xs font-semibold text-slate-700">View sanitized attack evidence</summary>
          <div className="space-y-3 border-t border-slate-200 p-4">
            <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-md bg-slate-950 p-3 text-[11px] leading-5 text-slate-100">{attack.sanitized_payload_or_command}</pre>
            <p className="text-xs leading-5 text-slate-600">{attack.evidence.sanitized_output}</p>
          </div>
        </details>
      </div>
    </section>
  );
}

function AIFixStrategy({ result }: { result: SandboxResult }) {
  const remediation = result.remediation_result;
  const changesByFile = remediation.proposed_code_changes.reduce<Record<string, string[]>>((files, change) => {
    files[change.file] = [...(files[change.file] ?? []), change.summary];
    return files;
  }, {});

  return (
    <section className="mb-4 overflow-hidden rounded-xl border border-blue-200 bg-white shadow-sm">
      <div className="flex items-start gap-3 border-b border-blue-100 bg-blue-50 px-5 py-4">
        <Wrench size={17} className="mt-0.5 shrink-0 text-blue-700" />
        <div>
          <h2 className="text-sm font-semibold text-blue-950">AI fix strategy</h2>
          <p className="mt-1 text-xs leading-5 text-blue-800">{remediation.plain_language_patch_summary}</p>
        </div>
      </div>
      <div className="grid gap-3 p-5">
        {Object.entries(changesByFile).map(([file, changes]) => (
          <div key={file} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center gap-2 font-mono text-xs font-semibold text-slate-800">
              <Code2 size={14} className="text-slate-500" />
              {file}
            </div>
            <ul className="mt-2 grid gap-1.5 pl-5 text-xs leading-5 text-slate-600">
              {changes.map((change) => <li key={change} className="list-disc">{change}</li>)}
            </ul>
          </div>
        ))}
        <details className="overflow-hidden rounded-lg border border-slate-200">
          <summary className="flex cursor-pointer items-center gap-2 px-4 py-3 text-xs font-semibold text-slate-700">
            <FileWarning size={14} className="text-slate-500" />
            Representative proposed patch
          </summary>
          <pre className="overflow-x-auto whitespace-pre-wrap border-t border-slate-200 bg-slate-950 p-4 text-[11px] leading-5 text-slate-100">{remediation.representative_patch}</pre>
        </details>
      </div>
    </section>
  );
}

function RemediationCycle({
  result,
  attempt,
  state,
}: {
  result: SandboxResult;
  attempt: number;
  state: "future" | "active" | "complete";
}) {
  const policy = result.remediation_result.policy_validation.attempts.find((item) => item.attempt === attempt);
  const testResult = result.remediation_result.test_results.find((item) => item.attempt === attempt);
  const replay = result.remediation_result.attack_replay_after_patch;
  const replayed = "attempts_replayed" in replay && replay.attempts_replayed.includes(attempt);
  const resultLabel = policy?.decision === "MALFORMED"
    ? "Malformed patch"
    : testResult?.overall === "FAILED"
      ? "Verification failed"
      : replayed
        ? "Exploit reproduced"
        : testResult?.overall ?? "Not run";

  return (
    <section className={`overflow-hidden rounded-xl border ${
      state === "active" ? "border-blue-500 ring-2 ring-blue-100" : state === "complete" ? "border-slate-200" : "border-slate-200 opacity-60"
    } bg-white shadow-sm`}>
      <div className={`flex flex-wrap items-center gap-3 border-b px-5 py-4 ${state === "active" ? "border-blue-100 bg-blue-50" : "border-slate-200 bg-slate-50"}`}>
        {state === "complete" ? (
          <CheckCircle2 size={17} className="text-slate-600" />
        ) : state === "active" ? (
          <Loader2 size={17} className="animate-spin text-blue-600" />
        ) : (
          <Circle size={17} className="text-slate-300" />
        )}
        <div className="flex-1">
          <h3 className="text-sm font-semibold text-slate-900">Remediation cycle {attempt}</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {state === "active" ? "Generating and verifying the next bounded patch..." : "Blue patch proposal and security verification"}
          </p>
        </div>
        {state === "complete" && (
          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${statusTone(
            replayed ? "EXPLOIT_REPRODUCED" : policy?.decision === "MALFORMED" ? "MALFORMED" : testResult?.overall ?? "NOT_RUN",
          )}`}>
            {resultLabel}
          </span>
        )}
      </div>

      {state === "active" && (
        <div className="p-5">
          <div className="flex items-center gap-3 rounded-lg border border-blue-100 bg-blue-50/50 p-4">
            <div className="flex gap-1">
              {[0, 1, 2].map((index) => (
                <span
                  key={index}
                  className="h-2 w-2 animate-bounce rounded-full bg-blue-500"
                  style={{ animationDelay: `${index * 120}ms` }}
                />
              ))}
            </div>
            <span className="text-xs font-medium text-blue-800">Patch validation is in progress</span>
          </div>
        </div>
      )}

      {state === "complete" && (
        <div className="grid gap-4 p-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="text-[10px] font-semibold uppercase text-slate-500">Blue policy</div>
              <div className="mt-1 text-xs font-semibold text-slate-800">{policy?.decision ?? "NOT RUN"}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="text-[10px] font-semibold uppercase text-slate-500">Test gates</div>
              <div className="mt-1 text-xs font-semibold text-slate-800">{testResult?.overall ?? "NOT RUN"}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="text-[10px] font-semibold uppercase text-slate-500">Red replay</div>
              <div className={`mt-1 text-xs font-semibold ${replayed ? "text-rose-700" : "text-slate-800"}`}>
                {replayed ? "EXPLOIT REPRODUCED" : "NOT RUN"}
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
            <div className="text-[10px] font-semibold uppercase text-amber-700">
              {attempt === 3 ? "Escalation reason" : "Why another cycle ran"}
            </div>
            <p className="mt-1 text-xs leading-5 text-amber-900">{retryReason(result, attempt)}</p>
          </div>

          {testResult && "tests" in testResult && (
            <details className="rounded-lg border border-slate-200">
              <summary className="cursor-pointer px-4 py-3 text-xs font-semibold text-slate-700">View verification checks</summary>
              <div className="divide-y divide-slate-100 border-t border-slate-200">
                {testResult.tests.map((test) => (
                  <div key={test.name} className="flex items-center gap-3 px-4 py-3">
                    {test.status === "PASSED" ? (
                      <CheckCircle2 size={14} className="shrink-0 text-emerald-600" />
                    ) : (
                      <XCircle size={14} className="shrink-0 text-rose-600" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-medium text-slate-800">{test.name}</div>
                      <div className="mt-0.5 text-[10px] text-slate-500">{test.type}</div>
                    </div>
                    <span className="font-mono text-[10px] text-slate-500">{test.duration_ms} ms</span>
                  </div>
                ))}
              </div>
            </details>
          )}

          {policy && "reason" in policy && policy.reason && (
            <p className="text-xs leading-5 text-rose-700">{policy.reason}</p>
          )}
        </div>
      )}
    </section>
  );
}

function FinalOutcome({ result }: { result: SandboxResult }) {
  return (
    <section className="mt-6 overflow-hidden rounded-xl border border-amber-300 bg-white shadow-sm">
      <div className="flex items-start gap-3 bg-amber-50 px-5 py-4">
        <AlertTriangle size={19} className="mt-0.5 shrink-0 text-amber-700" />
        <div>
          <h2 className="text-sm font-semibold text-amber-950">Human intervention required</h2>
          <p className="mt-1 text-xs leading-5 text-amber-900">{result.remediation_result.acceptance.reason}</p>
        </div>
      </div>
      <div className="grid gap-4 border-t border-amber-200 p-5">
        <div>
          <div className="text-xs font-semibold text-slate-900">Recommended next action</div>
          <p className="mt-1 text-sm leading-6 text-slate-700">{result.run_lifecycle.final_recommendation}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <span className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1 font-mono text-[10px] font-semibold text-amber-800">
            {result.run_lifecycle.run_status}
          </span>
          <span className="rounded-md border border-rose-300 bg-rose-50 px-2 py-1 font-mono text-[10px] font-semibold text-rose-700">
            {result.run_lifecycle.security_outcome}
          </span>
        </div>
      </div>
    </section>
  );
}

export function SandboxFixScreen({
  repositoryName,
  selectedPullNumber,
  selectedFinding,
  onNavigate,
}: SandboxFixScreenProps) {
  const supportedRepository = repositoryName?.trim().toLowerCase() === SUPPORTED_REPOSITORY;
  const selected = useMemo(() => selectedFinding ? resultFor(selectedFinding) : undefined, [selectedFinding]);
  const milestones = useMemo(() => selected ? milestonesFor(selected) : [], [selected]);
  const [completedSteps, setCompletedSteps] = useState(0);

  useEffect(() => {
    if (!supportedRepository || selectedPullNumber !== SUPPORTED_PULL || !selected) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      setCompletedSteps(milestones.length);
      return;
    }

    setCompletedSteps(0);
    const replayStartedAt = Date.now();
    const sourceStartedAt = selected.run_lifecycle.timestamps.started_at;
    let timer: number | undefined;
    const update = () => {
      const elapsed = (Date.now() - replayStartedAt) / 1000;
      const completed = milestones.filter((milestone) => offsetSeconds(sourceStartedAt, milestone.at) <= elapsed).length;
      setCompletedSteps(completed);
      if (completed >= milestones.length && timer) window.clearInterval(timer);
    };
    update();
    timer = window.setInterval(update, 250);
    return () => {
      if (timer) window.clearInterval(timer);
    };
  }, [milestones, selected, selectedPullNumber, supportedRepository]);

  if (!selectedFinding) {
    return (
      <EmptyState
        repositoryName={repositoryName}
        onNavigate={onNavigate}
        title="Bulk remediation not configured"
        description="Remediating all stored findings in one run has not been implemented."
      />
    );
  }

  if (!supportedRepository) {
    return (
      <EmptyState
        repositoryName={repositoryName}
        onNavigate={onNavigate}
        title="Sandbox Attack not configured"
        description={`AI attack and remediation has not been configured for ${repositoryName ?? "this repository"}.`}
      />
    );
  }

  if (selectedPullNumber !== SUPPORTED_PULL) {
    return (
      <EmptyState
        repositoryName={repositoryName}
        onNavigate={onNavigate}
        title="No sandbox results for this PR"
        description="Attack and remediation results are available for PR #3."
      />
    );
  }

  if (!selected) {
    return (
      <EmptyState
        repositoryName={repositoryName}
        onNavigate={onNavigate}
        title="AI Attack & Remediation not configured"
        description="An attack and remediation result is not available for this finding."
      />
    );
  }

  const finding = selected.selected_vulnerability;
  const context = selected.repository_context;
  const attackReady = completedSteps >= 3;
  const finished = completedSteps >= milestones.length;

  return (
    <div className="min-h-screen bg-slate-50 pb-16">
      <PageHeader repositoryName={repositoryName} onNavigate={onNavigate} />
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
        <div className="mb-6">
          <h1 className="text-xl font-semibold text-slate-900 sm:text-2xl">AI Attack &amp; Remediation</h1>
          <p className="mt-1 text-sm text-slate-500">Replay of isolated Red verification and Blue remediation results for PR #3.</p>
        </div>

        <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="sm:col-span-2">
              <div className="text-xs font-medium text-slate-500">Selected vulnerability</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{finding.cwe}: {finding.cwe_name}</div>
              <div className="mt-1 font-mono text-xs text-slate-500">{finding.location.file}:{finding.location.line} · {finding.location.method} {finding.location.endpoint}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Pull request</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">PR #{context.pull_request.number}</div>
              <div className="mt-1 truncate text-xs text-slate-500" title={`${context.pull_request.source_branch} -> ${context.pull_request.target_branch}`}>
                {context.pull_request.source_branch} → {context.pull_request.target_branch}
              </div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Run</div>
              <div className="mt-1 font-mono text-sm text-slate-800" title={selected.run_lifecycle.run_id}>
                {selected.run_lifecycle.run_id.slice(0, 8)}…{selected.run_lifecycle.run_id.slice(-8)}
              </div>
              <div className="mt-1 text-xs text-slate-500">{formatDate(selected.run_lifecycle.timestamps.started_at)}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Source scan</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{context.source_scan.scanner}</div>
              <div className="mt-1 text-xs text-slate-500">Run {context.source_scan.workflow_run_id}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Scan commit</div>
              <div className="mt-1 font-mono text-sm text-slate-800" title={context.source_scan_commit_sha}>{shortSha(context.source_scan_commit_sha)}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Pinned sandbox commit</div>
              <div className="mt-1 font-mono text-sm text-slate-800" title={context.sandbox_pinned_commit_sha}>{shortSha(context.sandbox_pinned_commit_sha)}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Security outcome</div>
              <div className={`mt-1 text-sm font-semibold ${attackReady ? "text-rose-700" : "text-slate-500"}`}>
                {attackReady ? selected.run_lifecycle.security_outcome : "Pending verification"}
              </div>
            </div>
          </div>
        </section>

        <RunProgress key={selected.run_lifecycle.run_id} milestones={milestones} completed={completedSteps} />

        {attackReady ? (
          <AttackResult result={selected} />
        ) : (
          <section className="mb-6 flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50 p-5">
            <Loader2 size={18} className="animate-spin text-blue-600" />
            <div>
              <div className="text-sm font-semibold text-blue-900">Preparing attack verification</div>
              <div className="mt-1 text-xs text-blue-700">The isolated target must pass its health gate before Red validation begins.</div>
            </div>
          </section>
        )}

        {attackReady && (
          <>
            {completedSteps >= 4 && <AIFixStrategy result={selected} />}

            <div className="space-y-4">
              {[1, 2, 3].map((attempt) => {
                const milestoneIndex = attempt + 2;
                const state = completedSteps > milestoneIndex
                  ? "complete"
                  : completedSteps === milestoneIndex
                    ? "active"
                    : "future";
                return <RemediationCycle key={attempt} result={selected} attempt={attempt} state={state} />;
              })}
            </div>

          </>
        )}

        {finished && <FinalOutcome result={selected} />}

        {!finished && (
          <div className="mt-6 flex items-center justify-center gap-2 py-3 text-xs text-slate-500" aria-live="polite">
            <Clock3 size={13} />
            Results update as each verification stage completes.
          </div>
        )}
      </main>
    </div>
  );
}
