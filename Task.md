# Task ledger

- **Current** · Phase 4 on `phase-4/orchestrate`, based on `phase-3/verify` at `0a2cfcc`. No merge to `main`.
- **Next** · P5-01 only when the owner starts Phase 5
- **Product status** · inspection, bounded proposals, local Docker checks, resumable review and paired offline evaluation. The workflow stops at `WAITING_APPROVAL`.

Use this file as the shared checkpoint. Read [AGENTS.md](AGENTS.md) first. A checkbox means its exit check has evidence. Keep incomplete work open and identify the smallest remaining step.

## Phase 0 · Specifications and continuity

- [x] P0-01 · Confirm repository identity, initialize `main` and configure `origin` for [23f2003236/PatchWork](https://github.com/23f2003236/PatchWork).
- [x] P0-02 · Define V1 scope, PR approval rules, architecture, persistence, API and provider policy.
- [x] P0-03 · Write a portable handoff, concrete Phase 1 contract and acceptance matrix.
- [x] P0-04 · Provide offline documentation checks, automated tests, a reproducible archive and a GitHub Actions delivery workflow. See [delivery](docs/Delivery.md) for run evidence.

## Phase 1 · Inspect a local Python project

**Scope** · [Inspection contract](docs/Phase1.md) governs R1.

- [x] P1-01 · Add Python packaging, `src/patchwork/` and an installable `patchwork inspect` command. Confirm help and invalid arguments. Add the offline CLI test job to CI alongside handoff checks.
- [x] P1-02 · Build the tiny fixture and safe file inventory. Test exclusions, links, Windows junctions, oversized inputs and unchanged target contents.
- [x] P1-03 · Parse modules, imports, classes, sync and async functions with line spans. A broken file must leave usable neighbors visible.
- [x] P1-04 · Implement the fixed lexical scoring rules, test classification and stable tie breaks. Check the golden example.
- [x] P1-05 · Add text and JSON rendering, limits, failure codes and integration tests on Linux and Windows.
- [x] P1-06 · Run the acceptance matrix, capture a real example in README, document limitations and update this checkpoint. Stop before provider work.

## Phase 2 · Plan and propose

**Scope** · [Proposal contract](docs/Phase2.md) governs R2. [Provider policy](docs/Providers.md) applies to every live route.

- [x] P2-01 · Add a replay adapter and prove offline and empty-allowlist configurations make zero requests.
- [x] P2-02 · Add four fixed-destination adapters with synthetic HTTPS responses, review checks, bounded retries and shared budgets.
- [x] P2-03 · Capture selected bytes during inspection, select bounded symbol context, redact common sensitive lines and expose a local prompt preview.
- [x] P2-04 · Validate typed evidence and edits, reject paths outside the selection, overlapping edits and stale text. Generate the diff on disposable copies and return digests.
- [x] P2-05 · Add the proposal CLI, example, CI replay, acceptance tests and handoff. Keep live inference disabled and stop before any runner work.

## Phase 3 · Verify and repair

**Scope** · [Verification contract](docs/Phase3.md) covers R3 and the repair budget in R4. Independent review remains in P4.

- [x] P3-01 · Restrict Docker to fixed checks, a pinned local image ID, unprivileged Linux containers and bounded stdin snapshots. Reject unsafe paths and unsupported environments.
- [x] P3-02 · Bind selected Phase 2 file hashes, validate diff identity, retain independent suite and regression fingerprints and reject incomplete snapshots.
- [x] P3-03 · Require a clean baseline and an exact regression failure. Run pytest, Ruff and optional mypy on fresh copies. Return structured evidence.
- [x] P3-04 · Generate bounded operator alternatives after assertion failures, validate offline repairs and stop after three attempts. Verify timeout cleanup and the blocked path.
- [x] P3-05 · Extend CI, handoff bundle, docs and acceptance tests. Stop before persistent orchestration.

## Phase 4 · Orchestrate

**Scope** · [Workflow contract](docs/Phase4.md) covers R4, R5 and the offline pilot in R9.

- [x] P4-01 · Share the bounded verification steps and run them with typed LangGraph state and synchronous SQLite checkpoints.
- [x] P4-02 · Bind the snapshot, image, candidates and inputs. Reject stale resume, concurrent writers, duplicate starts and ambiguous effects.
- [x] P4-03 · Rebuild the diff and inspect evidence in an independent reviewer. Keep findings on the attempt and share the three-candidate budget.
- [x] P4-04 · Preflight five fixtures, run both strategies and score hidden acceptance separately. Record counts and limitations.
- [x] P4-05 · Test restart across CLI processes, update the handoff and include the workflow and pilot in CI.

## Remaining milestones

| Phase | Depends on | Deliverables | Exit evidence |
| --- | --- | --- | --- |
| P5 · Publish | P4 | GitHub App, scoped install, revision-bound approval and draft creation | Authorized demo PR, duplicate and stale approval tests |
| P6 · Operate | P5 | FastAPI, PostgreSQL, Redis/Celery, SSE, Vue 3/TypeScript and diff UI | Reconnect timeline, reject a run, cross-user denial, retry after worker loss |
| P7 · Evaluate | P6 | 30-task benchmark, docs, threat review, demo and product delivery plan | Publish raw counts, limitations and evidence for both PRD scenarios |

P5 can exercise approval via the CLI. The service and database rollout follows in P6. Split each row into testable IDs as its phase opens.

## Phase 1 evidence

- `pyproject.toml` and `src/patchwork/` provide the installed inspector. `examples/login/` and `tests/cli/` cover the acceptance matrix. [D06](docs/Decisions.md) records the build backend. The handoff now includes source, tests and the demo.
- Windows 3.13.1 · built the wheel with `python -m pip wheel --no-deps --no-index --no-build-isolation --wheel-dir dist .` and installed into `.venv`. [Verification commands](CONTRIBUTING.md) passed. Six handoff tests, 32 files verified, 18 of 19 CLI tests passed locally. Native junction check passed after the restricted sandbox denied setup. Windows lacked local symlink creation privileges, so that case was skipped locally and exercised on Linux.
- `python -m ruff check src tests/cli` passed. `patchwork inspect --repo examples/login --query "login auth"` returned the documented scores of 7 and 6. Inspection of this checkout reported zero warnings.
- Full-size temporary fixtures confirmed deterministic cutoffs. 2,001 small files yielded 2,000 modules. 41 files of 512 KiB yielded 40 modules. Both reports set `truncated`. Rebuilding from the extracted handoff reproduced identical ZIP bytes.
- [Actions run for d52b368](https://github.com/23f2003236/PatchWork/actions/runs/52277800119) passed all four CLI and handoff jobs on Ubuntu 3.12 and Windows 3.13. Delivery only runs on `main`. Check [workflow history](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml) for subsequent commits.

## Phase 2 evidence

- P2-01 through P2-05 implemented in `src/patchwork/`. See `contract.py`, `providers.py`, `proposal.py`, `inventory.py` and `cli.py`. Decisions D07 and D08 document the scope. CI tests installed commands on phase branches. Bundle delivery remains main-only.
- Built `patchwork-inspect` 0.2.0 with the offline wheel command above and installed in `.venv`. Windows Python 3.13.1 passed the [verification commands](CONTRIBUTING.md). Six handoff tests passed. Of 38 CLI tests, 37 passed, including all 19 new cases, and the Windows symlink case skipped for lack of privilege. Native junction handling passed. Ruff passed for `src` and `tests/cli`. The 40-file archive verified.
- `patchwork propose --repo examples/cart --task "Fix item total" --file pricing.py --response examples/cart-response.json --json` returns `PROPOSED` with a replacement on line 3, zero requests and `verified: false`. Tests cover LF and CRLF, multiple files, policy stops and cleanup. The target is unchanged.
- No live keys or model requests were used. Account terms, real quotas and model quality remain unverified. See [branch CI history](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-2%2Fpropose) for hosted results.

## Phase 3 evidence

- Phase 3 added `src/patchwork/sandbox.py`, `verification.py`, snapshot capture, a CLI command, the `sandbox/` image and cart fixtures. See [D09 and D10](docs/Decisions.md) and the [verification guide](docs/Phase3.md).
- Built and installed the 0.3.0 wheel in `.venv`. [Local checks](CONTRIBUTING.md) passed on Windows Python 3.13.1. Six handoff tests passed and 53 files verified. Of 50 CLI tests, 49 passed and local Windows symlink creation skipped for lack of privilege. Ruff checks passed.
- `docker build --tag patchwork-checks:0.3 sandbox` and `python -m unittest discover -s tests/docker -v` passed all three real Docker integration tests, including timeout removal, isolation, tool failures and exhausted repairs. The [branch workflow](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-3%2Fverify) adds an Ubuntu Docker job.
- The cart demo reproduced the intended assertion on the base and failed first proposal. Attempt two generated multiplication and passed regression, both existing tests, Ruff and mypy. Original hashes stayed unchanged. A full Phase 2 JSON replay exposed a missing digest on successful returns. Fixed, regression-tested and verified the saved evidence. No live model was invoked.

## Latest handoff

- P4-01 through P4-05 added `workflow.py`, `review.py`, `evaluation.py` and `pilot.py` in `src/patchwork/`, shared verification steps, CLI commands, tests and delivery changes. Read [D11 and D12](docs/Decisions.md) and the [recovery contract](docs/Phase4.md).
- Installed the 0.4.0 wheel on Windows Python 3.13.1. Dependency checks and Ruff passed. [Local checks](CONTRIBUTING.md) covered six handoff tests and 61 bundled files. Of 62 CLI tests, 61 passed and the Windows symlink privilege test skipped. Four real Docker integration tests passed, including three independent CLI processes and nine recorded effects. Simulated interruptions verified committed results are reused and unknown outcomes stop.
- [Offline pilot](docs/Evaluation.md) completed ten scheduled runs with no exclusions. Hidden successes were 3/5 for the loop and 4/5 for the graph. Each hit one attempt limit. No model calls, publication or human approval. The [branch workflow](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-4%2Forchestrate) checks both platforms and reruns the pilot on Ubuntu.
- P5-01 starts with fake-transport tests for approval bound to the actor, repository, base, patch and evidence. Reject changed and duplicate submissions before any external write. No GitHub App installation or real draft is part of P4.

## Handoff template

```text
Phase and completed IDs
Changed files and observable behavior
Commands run and outcomes, including skipped checks
Decisions or deviations with rationale
Blockers and unverified assumptions
Next ID and first action
```
