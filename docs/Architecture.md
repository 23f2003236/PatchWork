# Architecture and workflow

**Local implementation** · [Phase 1](Phase1.md) inspects Python, [Phase 2](Phase2.md) validates proposals and [Phase 3](Phase3.md) checks disposable snapshots. [Phase 4](Phase4.md) adds LangGraph recovery, static review and a [paired pilot](Evaluation.md). [Phase 5](Phase5.md) adds CLI decisions and a draft publisher. GitHub requests use an injected transport in tests. The hosted UI, API, queue and service database remain planned.

```mermaid
flowchart LR
    CLI[Local CLI] --> I[Python inspector]
    CLI --> V[Verification controller]
    CLI --> G
    CLI --> A
    A --> L
    P --> L
    G --> L[(Local SQLite)]
    V --> S
    UI[Vue 3 and TypeScript] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Q[Redis and Celery]
    Q --> W[Worker]
    W --> G[LangGraph workflow]
    G --> I
    G --> M[Provider gateway]
    G --> S[Isolated test runner]
    G --> DB
    G --> R[Evidence and review]
    R --> A{Human approves revision}
    A -->|Yes| P[GitHub App publisher]
    A -->|No| B[Keep evidence and stop]
```

## Ownership

| Component | Input → output | Authority |
| --- | --- | --- |
| Inspector | directory and query → ranked paths and symbols | Read eligible files only |
| Planner and investigator | issue and bounded excerpts → criteria, hypotheses and line references | Request typed read tools |
| Implementer | evidence and allowed file scope → proposed patch | Suggest edits only |
| Patch service | validated operations and base → immutable diff and digest | Write disposable workspace only |
| Runner | snapshot, patch and allowlisted check IDs → structured check outcomes | Run fixed commands in isolated job |
| Reviewer | issue, diff and evidence → findings with severity and file references | Request revision or recommend review |
| Publisher | approved revision and current installation → feature branch and draft PR | Only component with GitHub write capability |

Use Python and typed schemas at service boundaries. LangChain adapters are optional where they simplify model integration. LangGraph owns progression from P4. The runner has no provider credentials. Keep prompts, detailed traces and code excerpts out of analytics by default.

## One run

1. Validate actor, repository, base commit and budgets. Snapshot into a disposable workspace. Capture baseline checks before changing code.
2. Inspect, build a plan and record verifiable acceptance criteria. Request only necessary excerpts. Record evidence locations and concise findings.
3. Prepare a regression test separately. Verify it fails on base for the reported reason. Failure to reproduce blocks the bug-fix path.
4. Generate a small patch. Reject out-of-scope paths, unrelated changes and modified verification fixtures. Store patch digest, attempt number and changed paths.
5. Run checks against a fresh patched snapshot. Retry a fixable failure with concise diagnostics. Count every proposed implementation, including rejected patches. Stop after three attempts. Infrastructure failures never count as passing.
6. Review the diff in a fresh context. Blocking findings use the same attempt budget. Record unresolved concerns and request human approval only after verification.
7. Pause with the evidence digest. On resume, authorize again, verify the base and approved patch, then publish exactly one draft. Changed evidence requires another review. Preserve failure evidence after cleanup.

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> INSPECTING
    INSPECTING --> PLANNING
    PLANNING --> REPRODUCING
    REPRODUCING --> IMPLEMENTING
    IMPLEMENTING --> TESTING
    TESTING --> IMPLEMENTING: retry within budget
    TESTING --> REVIEWING: checks pass
    REVIEWING --> IMPLEMENTING: revision within budget
    REVIEWING --> WAITING_APPROVAL
    WAITING_APPROVAL --> REJECTED
    WAITING_APPROVAL --> PUBLISHING: valid approval
    PUBLISHING --> COMPLETED: draft confirmed
```

Any active step may end in `BLOCKED` for a policy, verification or budget stop, or `FAILED` for an unrecoverable system error. Honor `CANCELLED` at safe boundaries before publication. After a remote write starts, reconcile GitHub state before reporting the outcome. All terminal states are immutable. A new attempt after a terminal state starts a new run.

## Persistence and recovery

Use a unique thread per run. Checkpoint only IDs, typed summaries, attempt counters, remaining budgets, current revision and evidence references. Store approval before resuming. Isolate effectful nodes from approval interrupts to handle replay. See [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts).

Locally, the caller supplies a plan and regression. The graph stores a receipt at `WAITING_APPROVAL`. The separate publisher reads that terminal checkpoint without resuming unfinished checks. Under the same exclusive lease it reconstructs the candidate, verifies the receipt and freezes the destination. A maintainer approves one revision. Only a separate publish action may request write access. The simulator and live adapter use separate destination identities. The graph remains a verification record. Publication state lives in SQLite alongside it.

In the planned service, [PostgreSQL](../Database.md) holds authoritative state. Redis transports IDs. Workers verify a lease and state version before updating. On restart reconcile the last durable checkpoint with committed effects before issuing a new request. If a PR response was lost, look up the recorded branch and commit before retrying. Never let a model infer publication success.

[API](API.md) exposes sanitized progress. A review screen must show which checks ran, failed, were skipped or never started, with the base and patch identity visible.
