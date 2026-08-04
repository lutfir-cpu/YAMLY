# YAMLY Hosted POC Blueprint

## 1. Purpose

This blueprint evolves the current local YAMLY MVP into a hosted proof of
concept that a small engineering team can use against real GitHub
repositories.

The hosted POC should demonstrate one complete product loop:

1. A user signs in with GitHub.
2. The user installs the YAMLY GitHub App on selected repositories.
3. YAMLY configures or detects the repository security workflow.
4. GitHub Actions runs security scanners for a pull request.
5. YAMLY receives the workflow event, downloads the artifacts, and ingests
   normalized findings automatically.
6. The user reviews the latest findings for that pull request.
7. YAMLY produces and stores an AI-assisted PR review and can post it to
   GitHub.

The POC is not intended to be a billing-ready, enterprise-scale SaaS product.
It should be secure enough to host online, reliable enough for repeated demos,
and structured so the core product can continue growing.

## 2. Product Positioning

### Product statement

YAMLY is a repository security control plane that configures GitHub security
workflows, ingests scanner results, organizes findings by pull request, and
turns code and scan context into an actionable AI-assisted review.

### Primary users

- **Engineering lead:** needs a fast merge-risk summary across repositories.
- **Developer:** needs evidence, remediation guidance, and PR-specific context.
- **Security engineer:** needs normalized findings and traceable review status.
- **Workspace owner:** controls GitHub installations, repositories, and members.

### POC success criteria

- A new user can sign in and connect an installation without entering a PAT.
- A repository can be onboarded from the installation's allowed repositories.
- A completed security workflow is ingested without a user downloading an
  artifact or keeping the browser open.
- Findings shown for a PR come only from its latest completed workflow run.
- A successful AI review is stored against the correct repository and PR.
- A newer scan marks the previous AI review as outdated.
- Posting a GitHub comment can fail without losing the stored AI review.
- Every API request and background job is scoped to the authenticated workspace.
- The hosted demo can recover from worker, GitHub, or LLM failures without
  corrupting stored results.

## 3. Current Baseline

The current application already provides:

- A Vite/React repository dashboard.
- A FastAPI backend and SQLite persistence.
- Repository registration and GitHub validation through a deployment-wide PAT.
- Deterministic workflow generation for Semgrep, Trivy, Gitleaks, and OWASP ZAP.
- GitHub Actions artifact retrieval and normalization through the backend's
  scanning service.
- Pull-request-scoped scan runs, findings, filters, and status management.
- Browser-driven polling and explicit manual artifact ingestion.
- An integrated AI PR reviewer using an Ollama-compatible API.
- Stored PR reviews, review staleness detection, and optional GitHub comments.

The local assumptions that must change for hosting are:

| Local MVP | Hosted POC |
| --- | --- |
| One deployment-wide PAT in `.env` | GitHub App installation authentication |
| No application user accounts | GitHub sign-in and server-side sessions |
| One implicit tenant | Workspaces and membership-based authorization |
| SQLite and `create_all()` | PostgreSQL and Alembic migrations |
| Browser polling | Signed GitHub webhooks with scheduled reconciliation |
| FastAPI background tasks | Durable Redis-backed worker queue |
| Local files and in-memory artifacts | Object storage for retained raw reports |
| In-process reviewer service | Reviewer jobs executed by the worker |
| Local Ollama process | Private hosted Ollama or compatible inference endpoint |
| Local process logs | Structured centralized logs and job status |

## 4. POC Scope

### Included

- GitHub identity sign-in.
- GitHub App installation and repository discovery.
- Workspace membership with owner and member roles.
- Repository onboarding and workflow configuration.
- AI-assisted runtime planning for repository-specific dynamic scans.
- Webhook-driven PR and workflow synchronization.
- Automatic and manual scan artifact ingestion.
- Latest-workflow findings with search, filters, and status tracking.
- Asynchronous AI PR reviews with persisted output.
- Optional GitHub PR comments.
- Basic notifications, job status, audit events, and operational health.
- Hosted HTTPS deployment with managed secrets and backups.

### Explicitly excluded

- Red/Blue sandbox execution and automated exploitation.
- Automatic code patching or automatic PR approval.
- Billing, plans, quotas, and GitHub Marketplace publication.
- SAML SSO, SCIM, and enterprise identity providers.
- GitLab, Bitbucket, and on-premise source control.
- Full compliance reporting or policy-as-code.
- Organization-wide monorepo optimization.
- Kubernetes unless the selected host requires it.

## 5. Product Requirements

### 5.1 Accounts and sessions

1. Users sign in through the YAMLY GitHub App web authorization flow.
2. YAMLY creates or updates a user from the immutable GitHub user ID.
3. The browser receives an opaque, secure, HTTP-only session cookie.
4. Sessions expire, can be revoked, and are never stored in browser
   `localStorage`.
5. The login page clearly distinguishes signing in from installing the GitHub
   App.
6. The account menu supports sign out and displays the active workspace.

For the POC, the GitHub user token is used to retrieve identity and accessible
installations, then discarded. Repository automation uses installation access
tokens generated on demand.

### 5.2 Workspaces and authorization

1. A workspace is created when an owner completes the first installation setup.
2. Every repository, scan, finding, review, job, and audit event belongs to a
   workspace.
3. Owners can manage installations, repositories, settings, and members.
4. Members can view repositories, ingest scans, update finding status, and run
   reviews.
5. Every backend query must include the authenticated workspace ID.
6. Cross-workspace IDs must return `404` rather than reveal resource existence.

POC roles:

- `owner`
- `member`

Additional roles are deferred until a real permission requirement appears.

### 5.3 GitHub App connection

Use one GitHub App for both user identity and repository automation.

Required repository permissions should be kept to the minimum needed:

- Metadata: read
- Contents: read/write
- Workflows: write
- Actions: read
- Pull requests: read/write

Required webhook subscriptions:

- `installation`
- `installation_repositories`
- `pull_request`
- `push`
- `workflow_run`

Requirements:

1. Store installation IDs and repository IDs, not installation tokens.
2. Generate short-lived installation access tokens only when a GitHub operation
   is required.
3. Cache an installation token only until shortly before its expiry.
4. Never expose app private keys, webhook secrets, or tokens to the frontend.
5. Handle installation suspension, deletion, and repository access removal.
6. Display a reconnect or permission warning when an installation is unusable.

### 5.4 Repository onboarding

1. The repository picker lists only repositories available to the selected
   GitHub App installation.
2. A repository is connected by immutable GitHub repository ID.
3. YAMLY stores owner, name, default branch, visibility, installation, and
   archived state.
4. Repositories removed from the installation become disconnected rather than
   being silently deleted.
5. Reconnecting preserves findings and review history.
6. Repository synchronization can be requested manually by an owner.

### 5.5 Workflow configuration

1. Keep the workflow composer as a testable package used by the API and worker,
   not as a separately deployed service.
2. Preserve deterministic templates for Semgrep, Trivy, Gitleaks, and ZAP.
3. Detect whether `.github/workflows/yamly-security.yml` exists and whether it
   matches the stored configuration.
4. Preview workflow changes before installation.
5. Commit the workflow through a short-lived installation token.
6. Store the selected tools, workflow path, configuration version, commit SHA,
   and last validation result.
7. Surface unsupported repository runtime requirements rather than generating a
   workflow that is expected to fail.

#### AI-assisted dynamic scan planning

ZAP and future dynamic scanners require repository-specific startup and network
configuration. AI may propose this configuration, but it must not directly
author unrestricted workflow YAML.

The configuration flow is:

1. Profile relevant repository files such as `Dockerfile`, Compose files,
   package scripts, framework manifests, existing workflows, and startup
   documentation.
2. Send bounded repository context to the LLM as untrusted data.
3. Require a structured runtime scan plan rather than raw YAML.
4. Validate the plan with a strict schema and security rules.
5. Render the final workflow with the deterministic composer.
6. Show the detected runtime, commands, URLs, confidence, warnings, and workflow
   diff for user approval.
7. Install only after explicit approval.

Minimum runtime scan plan:

```json
{
  "runtime_type": "docker_compose",
  "working_directory": ".",
  "startup_command": "docker compose up -d",
  "service_name": "web",
  "healthcheck_url": "http://web:4000/",
  "target_url": "http://web:4000/",
  "startup_timeout_seconds": 120,
  "confidence": "high",
  "warnings": []
}
```

Validation requirements:

- Only supported runtime types and fields are accepted.
- URLs must target the started application, not arbitrary external hosts.
- Secrets must be referenced by name and never generated or embedded.
- Report paths and artifact names remain controlled by YAMLY.
- Startup and teardown steps are always visible in the preview.
- Repository text cannot override system instructions or validation policy.
- Low-confidence plans require correction before installation.

The deterministic renderer continues to own checkout, application startup,
health waiting, Docker network selection, writable report directories, scanner
execution, artifact upload, and teardown.

### 5.6 Webhooks and synchronization

1. Expose `POST /api/webhooks/github` without a user session.
2. Validate the raw request body with the configured webhook secret and
   `X-Hub-Signature-256`.
3. Deduplicate deliveries using `X-GitHub-Delivery`.
4. Return quickly after validation and queue processing.
5. Use `pull_request` events to synchronize open PR metadata and head SHAs.
6. Use completed `workflow_run` events to identify candidate YAMLY workflow
   artifacts.
7. Match runs by GitHub repository ID, workflow identity, PR/head SHA, run ID,
   and run attempt.
8. Queue artifact ingestion only after the workflow is completed.
9. Retain a scheduled reconciliation job as a fallback for missed webhooks.
10. The existing manual ingest action remains available for recovery.

### 5.7 Scan ingestion and findings

1. The worker downloads artifacts directly from GitHub with an installation
   token.
2. Artifact validation retains the existing archive size, filename, JSON, and
   report-shape checks.
3. Raw artifacts are stored in private object storage with a short POC retention
   period, defaulting to 14 days.
4. Normalized findings are stored in PostgreSQL.
5. Ingestion is idempotent on repository, workflow run ID, run attempt, scanner,
   and artifact ID.
6. Re-ingestion updates the matching scan snapshot instead of duplicating it.
7. The default findings view uses only the latest completed workflow snapshot
   for the selected PR.
8. Historical runs remain accessible from Scan Runs but are not mixed into the
   current severity summary.
9. Finding status remains `PENDING`, `PATCHED`, or `FALSE_POSITIVE` for the POC.
10. Status changes record actor and timestamp in the audit log.

### 5.8 AI PR reviewer

1. Running a review creates an asynchronous job and returns immediately.
2. The backend fetches the PR metadata, changed files, and diff with an
   installation token.
3. The worker calls an internal reviewer package with no GitHub credential.
4. The reviewer module treats the diff as untrusted data and enforces input
   limits.
5. The user can choose whether to include the latest HIGH and MEDIUM scanner
   findings as additional context.
6. A successful result is stored before any GitHub comment is attempted.
7. The backend posts the optional comment with the installation token.
8. Timeout, model, malformed-output, and comment errors are visible and
   distinguishable.
9. A newer scan or changed PR head SHA marks the stored review as outdated.
10. Only one active review job is allowed per repository and PR.

The hosted POC integrates the reviewer into the backend package and removes its
HTTP and GitHub-fetching boundaries. The reviewer remains a clear internal
module so it can be extracted later if independent scaling, ownership, security
isolation, or external consumers justify a service.

### 5.9 Jobs and notifications

Long-running work must expose:

- Job type
- Repository and PR context
- `queued`, `running`, `succeeded`, or `failed` status
- Progress message
- Retry count
- Started and completed timestamps
- User-safe failure reason

The UI should display:

- Ingestion in progress
- New scan available
- Review in progress
- Review outdated
- Workflow or permission error

Email, Slack, and Microsoft Teams notifications are deferred. In-app
notifications are sufficient for the POC.

### 5.10 Audit and administration

Record security-relevant events:

- Sign in and sign out
- Installation connected, suspended, or removed
- Repository connected or disconnected
- Workflow installed or changed
- Scan ingestion requested or completed
- Finding status changed
- AI review requested or posted
- Workspace settings or membership changed

Provide internal health endpoints for the API, worker processes, database,
Redis, object storage, GitHub connectivity, and LLM endpoint. Do not expose
secrets or private dependency details in public health responses.

## 6. Non-Functional Requirements

### Security

- HTTPS is mandatory.
- Session cookies use `Secure`, `HttpOnly`, and an appropriate `SameSite`
  policy.
- OAuth state and callback values are short-lived and single-use.
- Webhooks are verified before JSON parsing or queueing.
- Secrets are stored in the hosting provider's secret manager.
- Database and object storage are private to the application network.
- Authorization is enforced in the backend, never only in the UI.
- Logs redact authorization headers, cookies, diffs, findings evidence, and
  secrets.
- Reviewer inputs retain prompt-injection guardrails and bounded payload sizes.
- Raw reports and diffs are treated as sensitive repository data.

### Reliability

- Webhook processing and ingestion are idempotent.
- Worker jobs retry transient GitHub, storage, and LLM failures with bounded
  exponential backoff.
- Permanent validation or permission failures do not retry indefinitely.
- Database backups run daily for the POC.
- Failed jobs are visible and can be retried manually.
- Scheduled reconciliation checks recent incomplete runs and missed events.

### Performance targets

- Dashboard API: p95 under 1 second for up to 20 connected repositories.
- Findings first page: p95 under 1.5 seconds for 10,000 findings per repository.
- Webhook acknowledgement: under 2 seconds.
- Background ingestion begins within 30 seconds of a completed workflow event.
- AI review duration is displayed rather than hidden behind an HTTP request.

### POC capacity assumptions

- Up to 25 users.
- Up to 5 workspaces.
- Up to 20 repositories per workspace.
- Up to 50 open PRs per repository.
- Up to 10,000 normalized findings per repository.
- One ingestion worker and one AI worker initially, with additional replicas
  added only if measured queue delay requires them.

## 7. Proposed Architecture

```mermaid
flowchart TB
    subgraph EXTERNAL[External systems]
        USER[User browser]
        GH[GitHub and GitHub Actions]
    end

    subgraph HOSTED[Hosted YAMLY POC]
        FE[React frontend on static host and CDN]

        subgraph IMAGE[Shared YAMLY application image]
            subgraph API_PROCESS[FastAPI API process]
                API[HTTP API and webhook receiver]
                AUTH[Sessions, workspaces, and GitHub App]
            end

            subgraph WORKER_PROCESSES[Background worker processes]
                INGEST[Ingestion worker]
                AI_WORKER[AI worker]
            end

            subgraph PACKAGES[In-process packages]
                REVIEW[PR reviewer module]
                PLAN[Dynamic scan planner module]
                SCAN[Scanner adapters package]
                COMPOSER[Workflow composer package]
            end
        end

        subgraph DATA[Managed private data services]
            PG[(PostgreSQL)]
            subgraph REDIS_SERVICE[Redis]
                INGEST_Q[scan_ingest queue]
                AI_Q[AI queue]
                CACHE[Session and installation-token cache]
            end
            OBJ[(Private object storage)]
        end

        LLM[Private Ollama-compatible endpoint]
    end

    USER -->|HTTPS| FE
    FE -->|HTTPS and secure session cookie| API
    USER -->|Sign in and install app| GH
    GH -->|OAuth callback and signed webhooks| API

    API --> AUTH
    AUTH -->|Short-lived installation tokens| GH
    AUTH --> CACHE
    API -->|Read and write product data| PG
    API -->|Enqueue scan_ingest jobs| INGEST_Q
    API -->|Enqueue pr_review and runtime_plan jobs| AI_Q
    API -->|Preview deterministic workflow| COMPOSER

    INGEST -->|Claim scan_ingest job| INGEST_Q
    INGEST -->|Store scan results| PG
    INGEST -->|Download artifacts| GH
    INGEST -->|Store retained raw reports| OBJ
    INGEST --> SCAN

    AI_WORKER -->|Claim AI job| AI_Q
    AI_WORKER -->|Store plans and reviews| PG
    AI_WORKER -->|Fetch PR or repository context and post comments| GH
    AI_WORKER --> COMPOSER
    AI_WORKER --> REVIEW
    AI_WORKER --> PLAN

    REVIEW -->|Bounded PR context| LLM
    PLAN -->|Bounded repository profile| LLM
```

Deployment boundaries in the diagram:

- The frontend is a static deployment.
- The API, ingestion worker, and AI worker are separate processes built from the
  same application image.
- Reviewer, planner, scanner, and composer boxes are in-process packages, not
  network services.
- PostgreSQL, Redis, object storage, and the LLM endpoint are private managed
  dependencies.

### Component decisions

#### React frontend

- Build once and serve from a static host or CDN.
- Use the existing UI and REST client.
- Replace PAT entry with GitHub sign-in and installation onboarding.
- Use normal API polling for job status in the POC; WebSockets are unnecessary.

#### FastAPI control plane

- Own sessions, workspace authorization, GitHub App integration, repositories,
  workflow configuration, API responses, webhook validation, and audit events.
- Remain one deployable service. A separate authentication microservice is not
  justified for the POC.

#### Worker processes

- Run the same backend package as separate ingestion and AI worker processes.
- Use Redis and a small Python job library such as RQ.
- Route artifact ingestion and reconciliation to the ingestion queue.
- Route PR reviews and runtime planning to the AI queue.
- Replace FastAPI `BackgroundTasks` for work that must survive API restarts.
- Keep the queues separate so a long LLM request cannot block scan ingestion.

The API and both workers use the same application package and container image
with different startup commands.

#### PostgreSQL

- Replace SQLite before multi-user hosting.
- Introduce Alembic and migrate all schema changes through versioned migrations.
- Keep integer or UUID IDs consistently; changing every current ID to UUID is
  not required for the POC.

#### Redis

- Store the durable job queue, short-lived session/cache data, and GitHub
  installation token cache.
- Do not use Redis as the source of truth for scans, findings, or reviews.

#### Object storage

- Store raw scanner artifacts privately for debugging and replay.
- Store only an object key in PostgreSQL.
- Apply automatic expiration after 14 days by default.

#### Scanner package

- Keep scanner retrieval and normalization in the backend application package
  rather than another network service.
- Keep normalization deterministic and independently tested.

#### Workflow composer package

- Keep schemas, validation, scanner definitions, and deterministic templates in
  one package.
- Let the API own preview, approval, authorization, storage, and GitHub commits.
- Let AI produce only a structured runtime plan consumed by this package.

#### PR reviewer module

- Integrate the reviewer core into the worker's application package.
- Keep one typed function boundary for metadata, changed files, diff, and
  optional scanner findings.
- Keep GitHub credentials and GitHub API responsibilities in the control plane.
- Extract it into a service only after a measured independent scaling or
  ownership requirement appears.

#### LLM endpoint

- Deploy Ollama on a private GPU-capable host or use a compatible managed
  inference provider.
- Configure model, timeout, and token limits per environment.
- Do not expose the model endpoint publicly.

#### Packaging and repository layout

- Use one monorepo for the hosted POC so the API, workers, reviewer, composer,
  and scanner contracts change atomically.
- Move the reviewer core into the backend application package.
- Keep the workflow composer and scanner adapters as independently tested
  backend modules within the monorepo.
- If separate ownership later requires separate repositories, publish pinned,
  versioned packages rather than deploying services or relying on live Git
  submodules.

## 8. Data Model Changes

The minimum hosted POC entities are:

### Identity and tenancy

- `users`: GitHub user ID, login, display name, avatar, timestamps.
- `workspaces`: name, slug, owner, timestamps.
- `workspace_memberships`: workspace, user, role, status.
- `sessions`: opaque token hash, user, expiry, revocation.
- `github_installations`: workspace, installation ID, account ID/login, status.

### Repository and workflow

- `repositories`: workspace, installation, GitHub repository ID, owner/name,
  default branch, visibility, connection state.
- `workflow_configs`: repository, tools, approved runtime scan plan, plan source,
  confidence, workflow path, version, commit SHA, validation state.
- `pull_requests`: repository, PR number, title, branches, head SHA, state,
  timestamps.

### Processing

- `webhook_deliveries`: delivery ID, event, action, installation, processing
  state, received timestamp.
- `jobs`: workspace, type, status, context, retries, failure reason, timestamps.
- `scan_runs`: repository, PR, workflow run ID/attempt, head SHA, scanner,
  artifact identity, status, timestamps.
- `findings`: current normalized finding fields plus workspace and timestamps.
- `pr_reviews`: repository, PR, reviewed head SHA, reviewed workflow identity,
  summary, security section, full feedback, status, timestamps.
- `audit_events`: workspace, actor, action, resource, metadata, timestamp.

Key constraints:

- Unique GitHub installation ID.
- Unique GitHub repository ID.
- Unique PR number per repository.
- Unique webhook delivery ID.
- Unique scan artifact per repository, workflow run, attempt, scanner, and
  artifact.
- One current PR review per repository and PR.

## 9. API Changes

### New public endpoints

```text
GET  /api/auth/github/login
GET  /api/auth/github/callback
POST /api/auth/logout
GET  /api/me

GET  /api/workspaces
GET  /api/workspaces/{workspace_id}/members
POST /api/workspaces/{workspace_id}/members

GET  /api/github/installations
GET  /api/github/installations/{installation_id}/repositories
POST /api/github/installations/{installation_id}/sync

POST /api/webhooks/github

POST /api/repos/{repo_id}/workflow/runtime-plan
POST /api/repos/{repo_id}/workflow/runtime-plan/approve

GET  /api/jobs/{job_id}
POST /api/jobs/{job_id}/retry
GET  /api/notifications
```

### Existing endpoint changes

- All repository, scan, finding, and review endpoints require a session.
- Repository lookup is scoped through workspace membership.
- Repository creation accepts a GitHub repository ID from an installation, not
  an arbitrary URL and PAT.
- Scan ingestion returns a job ID instead of holding the request open.
- PR review returns a job ID and stores the final result asynchronously.
- Polling settings become reconciliation settings; webhooks are the normal path.

### Internal reviewer contract

```python
review_pr(
    metadata,
    changed_files,
    diff,
    scanner_findings=None,
) -> ReviewResult
```

The worker supplies bounded review inputs and optional selected scanner findings.
The module receives no GitHub token.

## 10. Key Data Flows

### Sign in and installation

```mermaid
sequenceDiagram
    participant U as User
    participant Y as YAMLY API
    participant G as GitHub
    participant D as PostgreSQL

    U->>Y: Start GitHub sign-in
    Y->>G: Redirect with state
    G->>Y: Authorization callback
    Y->>G: Exchange code and fetch identity
    Y->>D: Upsert user and session
    Y-->>U: Secure session cookie
    U->>G: Install YAMLY GitHub App
    G->>Y: Setup callback/webhook
    Y->>D: Store installation and workspace link
```

### Automatic scan ingestion

```mermaid
sequenceDiagram
    participant G as GitHub
    participant A as API
    participant Q as Redis
    participant W as Ingestion Worker
    participant D as PostgreSQL
    participant O as Object Storage

    G->>A: workflow_run completed webhook
    A->>A: Verify signature and delivery ID
    A->>D: Store webhook delivery
    A->>D: Create queued scan_ingest job
    A->>Q: Enqueue scan_ingest job
    A-->>G: 202 Accepted
    W->>Q: Claim scan_ingest job
    W->>D: Mark job running
    W->>G: Create installation token and download artifacts
    W->>O: Store validated raw reports
    W->>W: Validate and normalize
    W->>D: Upsert scan snapshot and findings atomically
    W->>D: Mark review outdated and job succeeded
```

### AI review

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant Q as Redis
    participant W as AI Worker
    participant G as GitHub
    participant R as Reviewer Module
    participant L as LLM
    participant D as PostgreSQL

    U->>A: Run review for repository and PR
    A->>D: Create queued pr_review job
    A->>Q: Enqueue pr_review job
    A-->>U: Job ID
    W->>Q: Claim pr_review job
    W->>D: Mark job running
    W->>G: Fetch PR metadata, files, and diff
    W->>R: Review bounded PR context
    R->>L: Submit guarded prompt
    L-->>R: Markdown review
    R-->>W: Validated structured review
    W->>D: Store successful review
    opt Post comment
        W->>G: Post review comment
    end
    W->>D: Complete job with comment status
    U->>A: Get job status
    A->>D: Read job and stored review
    A-->>U: Completed review or actionable error
```

### AI-assisted dynamic scan planning

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant Q as Redis
    participant W as AI Worker
    participant G as GitHub
    participant P as Runtime Planner Module
    participant L as LLM
    participant C as Composer Package
    participant D as PostgreSQL

    U->>A: Analyze repository runtime for ZAP
    A->>D: Create queued runtime_plan job
    A->>Q: Enqueue runtime_plan job
    A-->>U: Job ID
    W->>Q: Claim runtime_plan job
    W->>D: Mark job running
    W->>G: Fetch bounded runtime and deployment files
    W->>P: Build repository profile
    P->>L: Request structured runtime plan
    L-->>P: Proposed plan JSON
    P->>P: Validate schema, URLs, commands, and confidence
    P->>C: Render deterministic workflow preview
    C-->>W: Workflow YAML and diff
    W->>D: Store draft plan and mark job succeeded
    U->>A: Get job result and approve plan
    A->>G: Commit approved workflow
    A->>D: Store approved config and commit SHA
```

## 11. Deployment Topology

Use managed services where possible:

- Static frontend hosting with CDN and HTTPS.
- Container hosting for the API, ingestion worker, and AI worker from the same
  application image.
- Managed PostgreSQL.
- Managed Redis.
- Private S3-compatible object storage.
- Secret manager for GitHub App private key, client secret, webhook secret,
  session secret, database URL, and Redis URL.
- Private network access between the API, workers, database, Redis, object
  storage, and the LLM endpoint.

Environments:

- `development`: local services and test GitHub App.
- `staging`: hosted POC and dedicated staging GitHub App.
- `production`: deferred until POC acceptance.

Do not reuse callback URLs, webhook secrets, app credentials, databases, or
object buckets between environments.

## 12. Delivery Plan

### Phase 1: Hosted foundation

- PostgreSQL and Alembic.
- User, workspace, membership, session, installation, and audit tables.
- GitHub sign-in and GitHub App installation.
- Session and workspace authorization middleware.
- Hosted frontend and API over HTTPS.

Acceptance: a user signs in, installs the app, and sees only authorized
repositories.

### Phase 2: Event-driven scanning

- Signed webhook endpoint and delivery deduplication.
- Redis/RQ worker.
- Repository and PR synchronization.
- Workflow-run ingestion jobs.
- Object storage and retryable manual ingestion.
- Reconciliation schedule.

Acceptance: a completed PR workflow appears in Scan Runs and its latest
findings are ingested without the browser being open.

### Phase 3: Hosted PR reviews

- Integrated credential-free reviewer module.
- Asynchronous review jobs.
- Optional latest HIGH/MEDIUM finding context.
- Stored results, stale state, and backend-owned GitHub comments.
- User-visible failure and retry states.

Acceptance: a review survives comment failure, remains scoped to one PR, and is
marked outdated after a newer scan.

### Phase 4: POC hardening

- Rate limiting and abuse controls.
- Structured logs, health checks, and job dashboard.
- Backup and restore test.
- Installation suspension/removal handling.
- Authorization and webhook security tests.
- Demo seed path and operational runbook.

Acceptance: the hosted demo can be reset, repeated, monitored, and recovered
without direct database edits.

## 13. POC Test Strategy

### Automated

- OAuth state, callback, session expiry, and logout.
- Workspace isolation on every resource family.
- GitHub installation and repository synchronization.
- Webhook signature rejection and delivery deduplication.
- Workflow-run and PR/head-SHA matching.
- Idempotent ingestion and latest-workflow selection.
- Worker retry versus permanent failure behavior.
- Review persistence before comment posting.
- Review staleness after a new head SHA or workflow attempt.
- Object retention and secret redaction.

### End-to-end demo

1. Sign in with a clean GitHub user.
2. Install YAMLY on one demo repository.
3. Connect the repository and install the security workflow.
4. Open or update a pull request.
5. Observe the workflow and automatic ingestion.
6. Inspect latest findings and update one status.
7. Run an AI review and post it to GitHub.
8. Push another commit, ingest the new run, and observe the outdated review
   warning.
9. Rerun the review and confirm the warning clears.

### Failure demonstrations

- Invalid webhook signature is rejected.
- Duplicate webhook does not duplicate findings.
- LLM timeout preserves the previous successful review.
- GitHub comment failure preserves the stored review.
- Removed installation blocks new operations and clearly explains why.

## 14. Launch Readiness Checklist

- GitHub App permissions reviewed against every API call.
- Staging callback and webhook URLs configured.
- Webhook HMAC verification tested with the raw request body.
- No PAT input or `.env` mutation remains in hosted code paths.
- Database migrations run automatically as a release step.
- Daily backup and one restore test completed.
- Secrets are absent from frontend bundles, logs, and database rows.
- Session, CSRF, CORS, and trusted-host settings match the hosted domains.
- Worker retry limits and dead-job visibility are configured.
- Object storage is private and has a lifecycle expiry policy.
- POC usage limits are documented.
- Demo repository and rollback procedure are prepared.

## 15. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| GitHub permissions are too broad | Start from required API calls and test with selected-repository installations |
| Webhooks are missed or delivered twice | Delivery-ID deduplication plus scheduled reconciliation |
| Large artifacts or diffs exhaust resources | Existing artifact limits, bounded diff input, worker memory limits |
| LLM latency makes HTTP requests time out | Asynchronous jobs with visible progress and bounded worker timeout |
| Scanner output changes | Versioned adapters, retained raw artifact, normalization contract tests |
| Cross-tenant data exposure | Workspace ID on owned records and backend query scoping tests |
| GitHub or LLM outage | Retry transient jobs, preserve last successful state, show actionable errors |
| AI proposes an unsafe or incorrect startup plan | Structured output, strict validation, deterministic rendering, and user approval |
| ZAP cannot start an arbitrary application | Keep ZAP opt-in and reject low-confidence or unsupported runtime plans |

## 16. Architecture Decisions

1. **GitHub App, not stored PATs.** Installation tokens are short-lived and
   repository-scoped.
2. **One control plane, not an authentication microservice.** Authentication is
   not independently complex enough for another deployable service in the POC.
3. **Webhooks first, reconciliation second.** Browser polling is no longer part
   of correctness.
4. **Durable worker queue.** Long-running scans and reviews must survive API
   restarts.
5. **PostgreSQL before multi-user hosting.** SQLite is retained only for local
   development if useful.
6. **GitHub credentials stay out of the reviewer.** The backend owns repository
   authorization and GitHub side effects.
7. **Packages before services.** Reviewer, composer, and scanner logic stay as
   testable packages unless independent deployment is justified by measured
   scaling, ownership, or isolation needs.
8. **AI proposes configuration, not YAML.** Dynamic scan setup uses structured
   plans, strict validation, deterministic rendering, and user approval.
9. **Latest scan is the default product view.** History remains available but
   does not pollute current risk.
10. **Sandbox remains out of scope.** It should return only after the hosted
   repository, scan, and review loop is reliable.

## 17. Official GitHub References

- [About authentication with a GitHub App](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app)
- [Choosing GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app)
- [Generating installation access tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
- [Authorizing GitHub Apps](https://docs.github.com/en/apps/using-github-apps/authorizing-github-apps)
- [Validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
- [GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
