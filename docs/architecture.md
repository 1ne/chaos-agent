# chaos-agent — Architecture & Design

> Status: Draft v0.1

## 1. Goals & non-goals

### Goals

- **Run AWS Fault Injection Service (FIS) experiments on a schedule or on-demand** with automated planning, pre-flight checks, baseline capture, observation, recovery wait, and reporting.
- **Measure RTO** (recovery-time objective) for each experiment using CloudWatch alarm OK-transitions.
- **Measure RPO** (recovery-point objective) for stateful tiers (initially Aurora replica lag) when enabled.
- **Detect cascading failures** by correlating alarm transitions across services within the experiment window.
- **Generate human-readable reports** that combine the agent's analysis with the FIS-native PDF output written to S3.
- **Provide a UI** where non-AWS users can trigger experiments, approve mutating actions, watch live progress, and review reports.

### Non-goals (for v1)

- Authoring net-new FIS experiment templates from natural language. (We invoke existing templates only.)
- Closed-loop auto-remediation. (We measure and report; humans act.)
- Multi-account orchestration. (Single account/region in v1.)
- Production-grade compliance reporting (CJIS, FERPA, etc.). The vendored skills support this but it's out of scope.

## 2. Context

`chaos-agent` is the **active** counterpart to a reactive SRE/incident-investigation agent: it causes failures and quantifies the system's response, while the SRE agent root-causes alerts. The two are complementary; pairing them lets you measure MTTD + MTTR alongside RTO/RPO from the same experiment.

For development we point the agent at a small Terraform-provisioned target — EC2 web servers, a Lambda order processor, DynamoDB, SQS, six CloudWatch alarms (prefixed `sre-chaos-`), and four FIS templates (`cpu_stress`, `instance_stop`, `network_disruption`, `memory_stress`).

## 3. High-level architecture

```mermaid
flowchart LR
    User([SRE / on-call])
    UI[React + Vite UI<br/>localhost:5173]
    API[FastAPI<br/>api/main.py<br/>REST + SSE]

    subgraph LG[LangGraph orchestrator agent/graph.py]
        direction LR
        Plan[plan<br/>Opus 4.7]
        Pre[preflight]
        Base[baseline]
        Gate{{approval_gate<br/>HITL halt}}
        Inject[[inject<br/>fis:StartExperiment]]
        Obs[observe<br/>Haiku 4.5]
        Rec[recover]
        An[analyze<br/>Opus 4.7]
        Rep[report]
        Plan --> Pre --> Base --> Gate -.approve.-> Inject
        Inject --> Obs --> Rec --> An --> Rep
    end

    Store[(ExperimentState store<br/>SQLite → DynamoDB)]
    Bus((EventBus / SSE))

    subgraph AWS[AWS · us-east-1]
        Bedrock[Amazon Bedrock<br/>Opus 4.7 + Haiku 4.5]
        FIS[AWS Fault Injection Service]
        CW[Amazon CloudWatch<br/>Alarms · Metrics]
        RDS[Amazon RDS / Aurora<br/>replica lag → RPO]
        S3[Amazon S3<br/>FIS-native PDF reports]
        AC[Bedrock AgentCore Runtime<br/>target hosting]
    end

    subgraph Target[Target under test]
        EC2[EC2 web fleet]
        Lambda[Lambda]
        DDB[DynamoDB]
        SQS[SQS + DLQ]
    end

    User --> UI <--> API
    API <--> Store
    API --> LG
    Bus -. SSE .-> UI
    LG -. invokeModel .-> Bedrock
    LG --> FIS
    LG --> CW
    LG -. RPO enabled .-> RDS
    FIS -. writes PDF .-> S3
    FIS --> Target
    Target --> CW
```

**Skills loaded as system context per node:** `chaos-engineering-on-aws`, `eks-resilience-checker`, `aws-resilience-modeling`, `mastering-langgraph`.

### LangGraph state machine — split across the HITL boundary

```mermaid
stateDiagram-v2
    [*] --> plan
    plan --> preflight
    preflight --> baseline
    preflight --> failed: any alarm not in OK
    baseline --> awaiting_approval
    awaiting_approval --> awaiting_approval: thread parks here
    awaiting_approval --> inject: POST /approve
    awaiting_approval --> cancelled: POST /cancel
    inject --> observe
    observe --> recover
    recover --> analyze
    recover --> analyze: timeout (RTO unknown)
    analyze --> report
    report --> done
    failed --> [*]
    cancelled --> [*]
    done --> [*]
```

The pre-approval graph (`plan → preflight → baseline → approval_gate`) and the post-approval graph (`inject → observe → recover → analyze → report`) are **two separately compiled graphs**. State is persisted between them so an API restart does not lose the experiment.

## 4. Component-level design

### 4.1 LangGraph orchestrator (`agent/graph.py`)

We use **two compiled graphs** rather than one with a real `interrupt()` because the API is multi-process: a worker thread runs the pre-approval graph, persists state, and exits. The UI later POSTs `/approve`, which kicks off a fresh thread running the post-approval graph from the persisted state. This is simpler than wiring the LangGraph checkpointer through SQLite-as-checkpoint-DB and survives process restarts cleanly.

**Pre-approval graph**: `plan → preflight → baseline → approval_gate → END`
**Post-approval graph**: `inject → observe → recover → analyze → report → END`

Each node is wrapped to (a) persist `ExperimentState`, (b) emit a phase event onto the in-process EventBus for SSE consumers.

### 4.2 Nodes

| Node | Responsibility | LLM | Mutating? |
|---|---|---|---|
| `plan` | Read FIS template + alarm catalog → produce hypothesis, expected alarms, metric watchlist | Opus 4.7 | no |
| `preflight` | Verify all target alarms in OK state — block if not | none | no |
| `baseline` | Capture last 20 min of selected metrics | none | no |
| `approval_gate` | Halt; the API resumes when user approves | none | no |
| `inject` | `fis:StartExperiment` (the only mutating call) | none | **yes** |
| `observe` | Poll FIS until terminal state | Haiku 4.5 (future: anomaly hints) | no |
| `recover` | Poll alarms until all OK or timeout | none | no |
| `analyze` | Pull alarm history, run RTO/cascade/RPO modules | Opus 4.7 (future: explanation) | no |
| `report` | Render HTML; store path | none | no |

### 4.3 Tool surface (`agent/tools/`)

Direct boto3 — chosen over MCP at runtime to keep state transitions clean and avoid `--allow-writes` flag management. MCP servers (`aws-fis-mcp`, `chaos-mesh-mcp`) are still configured in `.mcp.json` for ad-hoc use during development.

### 4.4 Analysis modules (`agent/analysis/`)

#### RTO (`rto.py`)

```
RTO = sustained_recovery_at − inject_ended_at
```

`sustained_recovery_at` is the first OK transition after the experiment ends that holds for `healthy_window_seconds` (default 300s) without flipping back to ALARM. This avoids declaring recovery during transient OK blips.

#### Cascade (`cascade.py`)

For each pair of distinct ALARM transitions within `max_lag_seconds` (default 180s), record a candidate edge `(upstream → downstream, lag)`. We do **not** claim causation — these are temporal co-incidences a human reviews in the report.

#### RPO (`rpo.py`)

When `ENABLE_AURORA_RPO=true` and an Aurora cluster ID is provided, peak `AuroraReplicaLag` (in seconds) over the experiment window is recorded as the worst-case RPO bound. This is a conservative upper bound: a write committed at the primary that hadn't yet replicated when the fault hit could be lost during failover.

For application-level RPO (e.g., custom `last_committed_event_ts` metric), the same module can be extended; v1 stubs out this path.

### 4.5 Persistence

`agent/store.py` exposes `save(state)`, `load(run_id)`, `list_runs()`. SQLite-backed locally; the same interface is implemented over DynamoDB for AgentCore (single table with `run_id` PK, `phase` GSI). State is serialized as Pydantic JSON in a single column — schema evolution stays trivial.

### 4.6 Frontend

React + Vite + react-router. Two routes: `/` (templates + recent runs) and `/runs/:id` (live timeline + report link). EventSource on `/api/experiments/{id}/events` for live SSE.

The approval gate is visually prominent — a yellow card with **Approve & inject** vs **Cancel**. This is the only mutating click in the app.

## 5. Sequence — happy path

```mermaid
sequenceDiagram
    autonumber
    actor U as SRE
    participant UI as React UI
    participant API as FastAPI
    participant LG as LangGraph
    participant B as Bedrock
    participant FIS as AWS FIS
    participant CW as CloudWatch
    participant DB as State store

    U->>UI: pick template, click "Plan & approve"
    UI->>API: POST /experiments {template_id}
    API->>DB: save ExperimentState{phase=PLAN}
    API-)LG: run pre-approval graph (background)
    LG->>B: plan (Opus 4.7) — hypothesis, expected alarms, metrics
    LG->>CW: preflight — all alarms OK?
    LG->>CW: baseline — 20 min metric window
    LG->>DB: phase=AWAITING_APPROVAL
    API--)UI: SSE phase ticks
    Note over UI,U: yellow card: Approve & inject

    U->>UI: click "Approve & inject"
    UI->>API: POST /experiments/{id}/approve
    API->>DB: approval_granted=true
    API-)LG: run post-approval graph (background)
    LG->>FIS: StartExperiment (only mutating call)
    loop until terminal
        LG->>FIS: GetExperiment
    end
    loop until all OK or timeout
        LG->>CW: DescribeAlarms
    end
    LG->>CW: DescribeAlarmHistory (RTO + cascade)
    LG->>B: analyze (Opus 4.7) — narrative
    LG->>DB: phase=DONE, report path
    API--)UI: SSE phase=done
    UI->>API: GET /runs/{id}/report
    API-->>UI: HTML report + S3 PDF link
```

## 6. Data model

```python
class ExperimentState(BaseModel):
    run_id: str
    template_id: str
    phase: Phase
    fis_experiment_id: str | None
    fis_state: str | None

    # phase timestamps (8)
    requested_at, plan_completed_at, preflight_completed_at, baseline_completed_at,
    inject_started_at, inject_ended_at, analyze_completed_at: datetime | None

    # planning output
    hypothesis: str | None
    expected_alarms: list[str]
    related_metrics: list[dict]

    # results
    alarm_transitions: list[AlarmTransition]
    cascade_edges: list[CascadeEdge]
    rto: RTOResult | None
    rpo: RPOResult | None
    report_html_path: str | None

    approval_granted: bool   # HITL flag
```

## 7. Security & safety

- **No mutating call without explicit user approval.** The only AWS-mutating action is `fis:StartExperiment`, gated by the UI approval click. `fis:StopExperiment` is also mutating — wired but only triggered by FIS itself based on stop-conditions in v1.
- **Least-privilege IAM** (`infra/iam-policy.json`): no `Delete*`, no `iam:*` (except `PassRole` to `fis.amazonaws.com`), no general `*:Modify*`.
- **Audit trail**: every save() writes to SQLite; production swap adds CloudTrail Lake correlation by tagging experiments with `RunId`.
- **CORS**: API only accepts `FRONTEND_ORIGIN` (default `http://localhost:5173`).

## 8. Observability of the agent itself

- Per-node phase events on the EventBus → SSE → UI timeline.
- All node side-effects logged via structlog (TODO: wire to CloudWatch Logs in AgentCore deployment).
- Bedrock invocation traces available in CloudWatch when AgentCore observability is enabled.

## 9. Cost

Per experiment (us-east-1, MVP target):

| Item | Estimate |
|---|---|
| FIS action minutes (cpu_stress 6 min) | ~$0.10 |
| Bedrock Opus 4.7 (planner + analyzer, ~5k tokens) | ~$0.30 |
| Bedrock Haiku 4.5 (observer poll loop, ~2k tokens) | ~$0.01 |
| CloudWatch GetMetricStatistics + DescribeAlarmHistory | <$0.05 |
| **Total per run** | **~$0.45** |

AgentCore Runtime hosting adds compute time; for low-volume usage (a few runs/week) total monthly cost is dominated by Bedrock and stays under $50/mo before any experiment-side AWS spend.

## 10. Open questions

1. **Stop-conditions on FIS templates.** Templates that use `stop_condition { source = "none" }` rely solely on the `duration` parameter. Propose adding CloudWatch alarm-based stop conditions so FIS itself halts on egregious blast radius.
2. **Experiment-report-configuration.** FIS itself can produce a PDF + S3 dashboard snapshot. Setting `experimentReportConfiguration` on each template (one-time terraform change) lets us link the resulting S3 URI directly from our HTML report.
3. **Application-level RPO.** Aurora replica lag bounds the worst-case data loss but doesn't tell us about uncommitted writes in flight. A custom `last_committed_event_ts` metric emitted by the application would give a tighter bound.
4. **Multi-region failover scenarios.** Once an Aurora Global cluster is in scope, an FIS-driven failover scenario yields interesting RTO + RPO interplay.
5. **Closed-loop integration with an SRE agent.** Each chaos run could publish an EventBridge event the SRE agent picks up and investigates as a synthetic incident — useful for measuring MTTD alongside RTO.

## 11. Glossary

- **RTO** — Recovery Time Objective. How long until the system is healthy after a fault.
- **RPO** — Recovery Point Objective. How much data could be lost if a fault triggers failover/restore.
- **Cascading failure** — failure in one component triggers degradations in dependent components (the system you didn't expect to break breaks first).
- **Steady state** — agreed-upon healthy operating envelope, expressed here as "all chaos-target alarms are OK".
- **HITL** — Human-in-the-loop. Manual approval gate before a mutating action.
