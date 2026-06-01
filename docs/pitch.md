# chaos-agent — Customer Pitch & Talk Track

> 25-minute customer briefing on the AWS resilience-engineering agent. Pair with `docs/architecture.drawio`.

---

## 1. The problem (slide 1, 2 min)

> "Every customer agrees chaos engineering matters. Almost none do it consistently."

Three reasons chaos engineering stalls:

- **It's high-friction.** Authoring an FIS template, wiring CloudWatch stop-conditions, gathering a CloudWatch dashboard, scheduling the run, taking screenshots, writing the report — a 6-minute experiment costs an SRE half a day end-to-end.
- **It's unmeasured.** Most teams run chaos and then *eyeball* whether the system "felt healthy" after. They rarely produce a numeric RTO, almost never produce an RPO, and don't track cascading effects across services.
- **It's siloed.** Chaos lives in a runbook somewhere. Application teams don't see it. Compliance auditors don't see it. The CIO doesn't see it.

**Net:** the system gets brittler over time even though resilience is a stated priority.

---

## 2. What we built (slide 2, 3 min)

**chaos-agent** is an AI agent that runs the full chaos loop for you and produces an audit-ready report at the end.

```
You pick a template.
The agent plans the experiment, captures a baseline, asks for your approval,
runs the fault, watches the system, waits for recovery, writes the report.
```

It uses:
- **AWS Fault Injection Service** to inject the actual fault — no Tinkerbell, no in-cluster operators required for AWS-native faults.
- **Amazon Bedrock (Claude Opus 4.7 + Haiku 4.5)** for planning, observation, and post-experiment analysis.
- **Amazon CloudWatch** for steady-state and recovery detection.
- **LangGraph** as the state machine — checkpointed so a 90-minute experiment survives an agent restart.
- **Bedrock AgentCore Runtime** (target deployment) — managed long-running hosting purpose-built for agents.

A small React UI lets non-AWS users trigger experiments and read reports.

---

## 3. What's different (slide 3, 3 min)

| Capability | Manual chaos | Existing tools (Gremlin, ChaosToolkit) | chaos-agent |
|---|---|---|---|
| Hypothesis generation | human | human | LLM-drafted, human-approved |
| Pre-flight check (alarms in OK?) | human discipline | none | automatic, blocking |
| Mutation requires approval | "I clicked it carefully" | UI button | explicit HITL gate, audit-logged |
| RTO measurement | screenshots | basic | sustained-OK detection across N alarms |
| RPO measurement | rare | rare | AuroraReplicaLag bound (per run) |
| Cascade analysis | post-mortem | post-mortem | per-experiment temporal correlation |
| Report | manual deck | JSON | HTML + FIS-native PDF link |
| Compliance posture | "we did chaos" | "we did chaos" | per-run auditable artifact, IAM-least-privilege |

The single biggest unlock: **resilience becomes a measurable, repeatable input to the well-architected reviews**, not a one-off exercise.

---

## 4. Architecture (slide 4 — show diagram, 4 min)

```mermaid
flowchart LR
    User([SRE]) --> UI[React UI]
    UI <--> API[FastAPI<br/>REST + SSE]
    subgraph LG[LangGraph orchestrator]
        Plan[plan] --> Pre[preflight] --> Base[baseline] --> Gate{{approval gate<br/>HITL}}
        Gate -.approve.-> Inj[[inject]] --> Obs[observe] --> Rec[recover] --> An[analyze] --> Rep[report]
    end
    API --> LG
    LG -. invokeModel .-> BR[Bedrock<br/>Opus 4.7 + Haiku 4.5]
    LG --> FIS[AWS FIS]
    LG --> CW[CloudWatch]
    LG -. RPO .-> RDS[Aurora]
    FIS --> Target[Target<br/>under test]
    Target --> CW
    FIS -. PDF .-> S3[(S3)]
```

Walk the customer through the picture:

1. User triggers from UI → FastAPI → LangGraph (plan/preflight/baseline).
2. **Approval gate** — system pauses until the user clicks "Approve & inject". This is the only mutating call to AWS, gated explicitly. (Sales note: customers love this for change-control reviews.)
3. After approval: inject (FIS) → observe (Haiku polls FIS) → recover (CloudWatch poll until alarms OK) → analyze (Opus runs RTO + cascade + RPO modules) → report.
4. Report is HTML in our UI plus the FIS-native PDF that lands in S3 with pre/post CloudWatch dashboard snapshots — both linked from the run page.

Highlight:
- **No agent code touches AWS without going through boto3 with the IAM role.** No shell-outs. No drift.
- **LangGraph state is checkpointed** to SQLite locally, DynamoDB in production. A network blip between observe and analyze doesn't lose the experiment.
- **Bedrock AgentCore** in the target topology gives managed memory + identity + observability — we keep the orchestrator code; AgentCore handles undifferentiated heavy lifting.

---

## 5. The demo (5 min)

```mermaid
sequenceDiagram
    actor SRE
    participant UI as Frontend
    participant Agent
    participant FIS as AWS FIS
    participant CW as CloudWatch
    SRE->>UI: pick cpu_stress, "Plan & approve"
    Agent->>Agent: plan · preflight · baseline
    Agent-->>UI: phase=AWAITING_APPROVAL
    SRE->>UI: click "Approve & inject"
    UI->>Agent: /approve
    Agent->>FIS: StartExperiment
    loop until terminal
        Agent->>FIS: GetExperiment
    end
    loop until alarms OK or timeout
        Agent->>CW: DescribeAlarms
    end
    Agent->>CW: DescribeAlarmHistory
    Agent-->>UI: HTML report + S3 PDF link
```

Live or recorded — using the development target (Terraform-provisioned EC2/Lambda/DDB/SQS) which has 4 FIS templates already deployed.

1. Open `http://localhost:5173`. Show the four templates: cpu_stress, instance_stop, network_disruption, memory_stress.
2. Click "Plan & approve" on `cpu_stress`. The page navigates to the run.
3. Watch the live timeline:
   - `phase: plan` — agent generates hypothesis ("CPU on web-fleet will exceed 80% within 90s; lambda errors should NOT increase if architecture is decoupled correctly").
   - `phase: preflight` — all 5 chaos alarms confirmed OK.
   - `phase: baseline` — 20 min of CPU/Errors/Duration captured.
   - `phase: awaiting_approval` — yellow card appears: **Approve & inject**.
4. Click Approve. (*"This is the moment of consent — note the audit log entry."*)
5. Phases stream by: `injecting` → `observing` (FIS state goes `running` → `completed`) → `recovering` (alarms OK across the board) → `analyzing` → `done`.
6. Open the HTML report. Walk through:
   - **Hypothesis** the agent wrote vs. what actually happened.
   - **RTO**: e.g., 142 seconds — the time from FIS end to sustained OK across all alarms.
   - **Cascade**: e.g., `web-0-cpu-high (ALARM at T+45s)` → `lambda-duration-high (ALARM at T+95s, lag 50s)`. Surfaces the unintentional coupling.
   - **Pre-flight findings**: which alarms were healthy, which were noisy.
7. Open the FIS-native PDF — pre/post dashboard snapshots side-by-side.

---

## 6. Customer value (slide 5, 3 min)

- **Reduce time-to-first-experiment from days to minutes.** The activation energy collapses.
- **Quantify resilience.** Every run produces RTO (and RPO when configured). You can chart it. You can SLO it. You can hold it constant before/after a refactor.
- **Catch unintentional coupling.** Cascade detection tells you which "independent" services actually share fate.
- **Audit trail by default.** Every approval, every fault, every measurement is in DynamoDB with the same schema. Compliance teams stop dreading chaos days.
- **Multiplier effect with an SRE/incident-investigation agent.** Chaos creates incidents; the SRE agent investigates them autonomously. You get end-to-end MTTD + MTTR data without paging anyone.

---

## 7. Pricing & operating cost (slide 6, 2 min)

| Component | Cost |
|---|---|
| Per experiment Bedrock + CloudWatch + FIS | ~$0.45 |
| AgentCore Runtime (always-on) | ~$30–60 / month |
| FIS itself (action minutes) | usage-based, ~$0.10 per 6-min run |
| **Total for ~20 experiments/month** | **<$80 / month** |

The marginal cost of *one more experiment* is ~$0.50. There's no business reason to run chaos rarely.

---

## 8. Roadmap (slide 7, 2 min)

| Phase | Capability |
|---|---|
| v1 (now) | Single-account FIS, CloudWatch RTO, HTML report, React UI |
| v1.1 | Aurora-replica-lag RPO, Chaos Mesh in-cluster faults for EKS workloads |
| v1.2 | Multi-region failover scenarios (Aurora Global, Route 53 ARC) |
| v1.3 | Closed-loop with an SRE/incident-investigation agent — chaos triggers a synthetic incident the SRE agent investigates; measure MTTD + MTTR alongside RTO |
| v2 | Continuous chaos: scheduled experiments behind a configurable risk budget; auto-pause on production-shape signals |

---

## 9. Calls to action (slide 8, 2 min)

For the customer:

1. **Identify a non-prod environment** with at least one stateful tier you care about. We'll help map it onto the same alarm-prefix + FIS-template pattern the agent expects.
2. **Run a 30-min workshop** to define your steady-state alarms and write the first 3 FIS templates. Each one becomes a permanent asset in your repo.
3. **Schedule a recurring "Resilience Friday"** — chaos-agent runs each template once weekly, posts the report into Slack/Teams, and the team reviews trends.

For us:

- Pilot deployment: dedicated AWS account, AgentCore Runtime stack, IAM least-privilege role (under 50 lines).
- Success metric: RTO trend line down, cascade-edge count down, time-to-first-experiment under 10 minutes.

---

## Appendix — Talk-track tips

- **When customers worry about safety:** show the approval gate slide. "We will never call FIS without the user clicking Approve. The IAM role doesn't even allow `iam:*` or `*Delete*Template`."
- **When customers ask about ChaosMesh / open-source alternatives:** explain backend-agnostic design. Same agent, different backend. AWS FIS is the path of least resistance for AWS-native infra; Chaos Mesh is the right fit for in-cluster pod/network/HTTP faults that FIS doesn't express. Both supported.
- **When customers ask "why an agent at all?":** the value isn't the LLM — it's the *consistent application of a six-step methodology* (Target → Resources → Hypothesis → Pre-flight → Execute → Report) backed by the AWS Resilience Skill bundle. The LLM produces the hypothesis and the analysis prose; everything else is deterministic Python.
