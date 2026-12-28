# Task ledger

- **Current** · Phase 0 foundation
- **Next** · P1-01, in the next owner-requested session
- **Product status** · no application code, credentials, database, deployments or benchmark results yet

Use this file as the shared checkpoint. Read [AGENTS.md](AGENTS.md) first. A checkbox means its exit check has evidence. Keep incomplete work open and identify the smallest remaining step.

## Phase 0 · Specifications and continuity

- [x] P0-01 · Confirm repository identity, initialize `main` and configure `origin` for [23f2003236/PatchWork](https://github.com/23f2003236/PatchWork).
- [x] P0-02 · Define V1 scope, PR approval rules, architecture, persistence, API and provider policy.
- [x] P0-03 · Write a portable handoff, concrete Phase 1 contract and acceptance matrix.
- [x] P0-04 · Provide offline documentation checks, automated tests, a reproducible archive and a GitHub Actions delivery workflow. See [delivery](docs/Delivery.md) for run evidence.

## Phase 1 · Inspect a local Python project

**Prerequisite** · owner starts Phase 1. [Implementation brief](docs/Phase1.md) governs R1.

- [ ] P1-01 · Add Python packaging, `src/patchwork/` and an installable `patchwork inspect` command. Confirm help and invalid arguments. Add the offline CLI test job to CI alongside handoff checks.
- [ ] P1-02 · Build the tiny fixture and safe file inventory. Test exclusions, links, Windows junctions, oversized inputs and unchanged target contents.
- [ ] P1-03 · Parse modules, imports, classes, sync and async functions with line spans. A broken file must leave usable neighbors visible.
- [ ] P1-04 · Implement the fixed lexical scoring rules, test classification and stable tie breaks. Check the golden example.
- [ ] P1-05 · Add text and JSON rendering, limits, failure codes and integration tests on Linux and Windows.
- [ ] P1-06 · Run the acceptance matrix, capture a real example in README, document limitations and update this checkpoint. Stop before provider work.

## Remaining milestones

| Phase | Depends on | Deliverables | Exit evidence |
| --- | --- | --- | --- |
| P2 · Plan and propose | P1 | Provider adapters for all four services, fake adapter, bounded context, typed plan and diff validator | Mocked failure matrix, patch applies only to disposable copy, no target execution |
| P3 · Verify | P2 | Restricted runner, reproduction, pytest, Ruff, mypy where configured, bounded repairs | Before/after evidence, timeout cleanup, blocked third failure |
| P4 · Orchestrate | P3 | LangGraph state, durable checkpoints, independent review, offline benchmark runner | Restart without duplicated effects, initial five tasks compared with baseline |
| P5 · Publish | P4 | GitHub App, scoped install, revision-bound approval and draft creation | Authorized demo PR, duplicate and stale approval tests |
| P6 · Operate | P5 | FastAPI, PostgreSQL, Redis/Celery, SSE, Vue 3/TypeScript and diff UI | Reconnect timeline, reject a run, cross-user denial, retry after worker loss |
| P7 · Evaluate | P6 | 30-task benchmark, docs, threat review, demo and product delivery plan | Publish raw counts, limitations and evidence for both PRD scenarios |

P4 may use a local durable checkpointer. P5 can exercise approval via the CLI. The service and database rollout follows in P6. Split each row into testable IDs as its phase opens.

## Latest handoff

- Phase 0 added root specifications, `docs/`, `.github/`, `scripts/handoff.py` and `tests/test_handoff.py`. The [four local checks](CONTRIBUTING.md) passed on Windows with Python 3.13.1. Six tests passed and the 21-file bundle verified.
- Decision record [D01–D05](docs/Decisions.md) explains the local-first sequence. No API key, cloud host or Docker installation is needed for P1.
- First action in P1-01: create a failing CLI help test and choose a minimal packaging backend. Keep the runtime standard-library-only for inspection.
- Remote evidence belongs to the [workflow history](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml). Check the run for the exact commit before relying on any bundle.

## Handoff template

```text
Phase and completed IDs
Changed files and observable behavior
Commands run and outcomes, including skipped checks
Decisions or deviations with rationale
Blockers and unverified assumptions
Next ID and first action
```
