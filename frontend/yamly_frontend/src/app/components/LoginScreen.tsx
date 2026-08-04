import { useState } from "react";
import { CheckCircle2, Github, KeyRound, Loader2, Lock, ShieldCheck } from "lucide-react";
import { api, GitHubConnection } from "../api";
import yamlyLogo from "../../imports/yamly_updated.png";

interface LoginScreenProps {
  connection: GitHubConnection | null;
  error: string | null;
  onConnected: (connection: GitHubConnection) => void | Promise<void>;
  onContinue: () => void;
}

export function LoginScreen({ connection, error, onConnected, onContinue }: LoginScreenProps) {
  const [pat, setPat] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const connected = Boolean(connection?.connected);

  const handleConnect = async (event: React.FormEvent) => {
    event.preventDefault();
    setLocalError(null);
    setIsSaving(true);
    try {
      const result = await api.connectGitHub(pat);
      setPat("");
      await onConnected(result);
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Could not connect GitHub");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="min-h-screen flex" style={{ background: "var(--surface-navy)" }}>
      <div
        className="hidden lg:flex flex-col justify-between w-[480px] p-12 relative overflow-hidden"
        style={{ background: "#ffffff", borderRight: "1px solid #e2e8f0" }}
      >
        <div
          className="absolute inset-0"
          style={{
            backgroundImage: "linear-gradient(rgba(37,99,235,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(37,99,235,0.05) 1px, transparent 1px)",
            backgroundSize: "32px 32px",
          }}
        />
        <div className="relative z-10">
          <div className="mb-16 inline-flex items-center gap-4">
            <div style={{ height: "180px", width: "180px", overflow: "hidden", background: "#fff", border: "1px solid #dbeafe", borderRadius: "10px", padding: "5px", boxShadow: "0 8px 24px rgba(15,23,42,0.08)" }}>
              <img src={yamlyLogo} alt="" style={{ height: "100%", width: "100%", objectFit: "cover", display: "block", transform: "scale(1.3)" }} />
            </div>
            <div>
              <div style={{ color: "#0f172a", fontSize: "30px", fontWeight: 800, lineHeight: 1 }}>YAMLY</div>
              <div style={{ color: "#2563eb", fontSize: "11px", fontWeight: 700, marginTop: "6px", lineHeight: 1 }}>AI DEVSECOPS MANAGER</div>
            </div>
          </div>
          <div className="space-y-6">
            <h1 className="font-semibold leading-tight" style={{ color: "#0f172a", fontSize: "34px" }}>
              Connect GitHub to
              <br />
              <span style={{ color: "#2563eb" }}>manage repository security</span>
            </h1>
            <p style={{ color: "#475569", fontSize: "15px", lineHeight: "1.6" }}>
              YAMLY configures GitHub Actions security workflows, ingests their reports, tracks findings by pull request, and provides AI-assisted PR security reviews.
            </p>
          </div>
          <div className="mt-12 space-y-4">
            {[
              "Validate and register GitHub repositories",
              "Configure Semgrep, Trivy, Gitleaks, and OWASP ZAP workflows",
              "Automatically or manually ingest GitHub Actions scan reports",
              "Review pull requests with security-focused AI analysis",
            ].map((label) => (
              <div key={label} className="flex items-center gap-3">
                <CheckCircle2 size={16} color="#2563eb" />
                <span style={{ color: "#334155", fontSize: "14px" }}>{label}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="relative z-10 flex items-center gap-2">
          <span style={{ color: "#64748b", fontSize: "12px" }}>Local MVP environment</span>
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center p-8">
        <div className="w-full max-w-[440px]">
          <div className="mb-10 lg:hidden">
            <div style={{ display: "inline-flex", alignItems: "center", gap: "10px" }}>
              <div style={{ height: "88px", width: "88px", overflow: "hidden", background: "#fff", borderRadius: "8px", padding: "3px" }}>
                <img src={yamlyLogo} alt="" style={{ height: "100%", width: "100%", objectFit: "cover", display: "block", transform: "scale(1.3)" }} />
              </div>
              <div>
                <div style={{ color: "#fff", fontSize: "22px", fontWeight: 800, lineHeight: 1 }}>YAMLY</div>
                <div style={{ color: "#58a6ff", fontSize: "9px", fontWeight: 700, marginTop: "6px", lineHeight: 1 }}>AI DEVSECOPS MANAGER</div>
              </div>
            </div>
          </div>

          <div className="mb-8">
            <h2 className="text-white font-semibold mb-1" style={{ fontSize: "24px" }}>
              Connect your GitHub account
            </h2>
            <p style={{ color: "#8b949e", fontSize: "14px" }}>
              Enter a GitHub personal access token so YAMLY can validate repositories, install workflows, read pull requests, and retrieve scan artifacts.
            </p>
          </div>

          {connected && (
            <div className="rounded-xl p-4 mb-5" style={{ background: "#10291a", border: "1px solid #2ea04355" }}>
              <div className="flex items-center gap-3">
                <ShieldCheck size={20} color="#3fb950" />
                <div className="flex-1">
                  <div style={{ color: "#e6edf3", fontSize: "14px", fontWeight: 600 }}>Connected to GitHub</div>
                  <div style={{ color: "#8b949e", fontSize: "12px" }}>
                    Signed in as {connection?.github_login ?? "configured account"}
                  </div>
                </div>
                <button
                  onClick={onContinue}
                  className="rounded-lg"
                  style={{ background: "var(--blue-600)", color: "#fff", border: "none", padding: "8px 14px", fontSize: "13px", fontWeight: 600, cursor: "pointer" }}
                >
                  Open dashboard
                </button>
              </div>
            </div>
          )}

          <form onSubmit={handleConnect} className="space-y-4">
            <label style={{ display: "block", color: "#e6edf3", fontSize: "13px", fontWeight: 500 }}>
              GitHub Personal Access Token
            </label>
            <div className="relative">
              <KeyRound size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "#57606a" }} />
              <input
                type="password"
                value={pat}
                onChange={(event) => setPat(event.target.value)}
                placeholder="github_pat_..."
                style={{
                  width: "100%",
                  background: "#0d1117",
                  border: "1px solid #30363d",
                  borderRadius: "8px",
                  padding: "10px 12px 10px 36px",
                  color: "#e6edf3",
                  fontSize: "14px",
                  outline: "none",
                  boxSizing: "border-box",
                }}
              />
            </div>
            <button
              type="submit"
              disabled={isSaving || pat.trim().length === 0}
              className="w-full flex items-center justify-center gap-2 rounded-lg transition-opacity hover:opacity-90"
              style={{
                background: pat.trim() ? "var(--blue-600)" : "#21262d",
                color: pat.trim() ? "#fff" : "#57606a",
                padding: "11px 16px",
                fontSize: "14px",
                fontWeight: 600,
                border: "none",
                cursor: isSaving ? "wait" : pat.trim() ? "pointer" : "not-allowed",
              }}
            >
              {isSaving ? <Loader2 size={16} className="animate-spin" /> : <Github size={16} />}
              {connected ? "Rotate GitHub PAT" : "Connect GitHub"}
            </button>
          </form>

          {(localError || error) && (
            <div className="mt-4 rounded-lg p-3" style={{ background: "#2a1215", border: "1px solid #cf222e55", color: "#ffb3b8", fontSize: "12px" }}>
              {localError || error}
            </div>
          )}

          <div className="flex items-start gap-2 mt-6 p-3 rounded-lg" style={{ background: "#161b22", border: "1px solid #30363d" }}>
            <Lock size={14} color="#57606a" className="mt-0.5 shrink-0" />
            <p style={{ color: "#57606a", fontSize: "12px", lineHeight: "1.5" }}>
              For this local MVP, the backend stores the token in the root .env file and makes it available to the reviewer service. Run YAMLY only on a trusted machine and keep it bound to localhost.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
