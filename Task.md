# Task ledger

- **Current** · Phase 8 on `phase-8/reviewer` from `phase-7/evaluate` at `19c2162`. No merge.
- **Next** · Investigate remaining semantic errors on a new split if requested. OpenRouter validation is pending quota recovery and a fresh owner-entered key. The authorization for [draft #1](https://github.com/23f2003236/PatchWork/pull/1) is spent.
- **Product status** · The local Vue workspace runs owned fixtures through FastAPI, PostgreSQL, Redis, Celery and isolated Docker checks. Decisions remain offline.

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

## Phase 5 · Publish

**Scope** · [Approval and draft contract](docs/Phase5.md) covers R6 and R7. The owner selected an offline demo and deferred live installation.

- [x] P5-01 · Bind approval to the checked revision, maintainer, installation, destination, base, output files and original evidence receipt.
- [x] P5-02 · Implement GitHub App signing, single-repository tokens, active role checks and scoped snapshot comparison with fake HTTP tests.
- [x] P5-03 · Require separate preview, decision and publish actions. Reject changed inputs, expired approvals, cancellation and conflicting decisions.
- [x] P5-04 · Journal commit, branch and draft intents. Reconcile lost replies and prevent duplicate submissions. Verify the confirmed draft identity.
- [x] P5-05 · Run an offline CLI demo through Docker and SQLite replay. Extend CI, docs and the portable handoff.
- [x] P5-06 · [Live acceptance](docs/Phase8.md) completed with one owner-approved draft on the selected repository. Replay confirmed the same URL. The base and main branches stayed unchanged.

## Phase 6 · Operate

**Scope** · [Workspace guide](docs/Phase6.md) covers R8, recovery and service access controls.

- [x] P6-01 · Migrate authorization, grants, tasks, runs, events, evidence, approvals and outbox. Verify seeded upgrades and transaction rollback.
- [x] P6-02 · Implement scoped FastAPI endpoints, idempotency, ordered SSE replay, cancellation, revision-bound decisions and webhook deduplication.
- [x] P6-03 · Deliver run IDs through Redis and Celery. Recover an expired worker lease from the graph checkpoint. Simulate publication using the Phase 5 journal.
- [x] P6-04 · Build the responsive Vue workspace with original pixel artwork, metrics, filtering, review queue, live timeline and test evidence.
- [x] P6-05 · Run Chrome and database integration suites, update delivery checks and package the portable handoff.

## Phase 7 · Evaluate

- [x] P7-01 · Freeze a separate 30-case manifest. Verify every existing suite, bug reproduction, reference and hidden assertion before scheduling.
- [x] P7-02 · Run both offline strategies on all 30 cases and publish paired outcomes, counts, timings and limitations.
- [x] P7-03 · Exercise the FastAPI login and exhausted-budget demos. Preserve diagnostics locally and confirm no publisher call.
- [x] P7-04 · Deliver a filterable scorecard, threat review, CI reproduction gate, handoff and product delivery plan.

## Phase 8 · Reviewer and live acceptance

- [x] P8-01 · Bind the new reviewer to checkpoints. Test unsafe changes, shadowing, suppressions and preservation of the original reviewer for historical studies.
- [x] P8-02 · Preflight 30 separate cases and compare both policies with identical evidence. Publish both false acceptance and false rejection counts.
- [x] P8-03 · Run the explicitly approved public cart prompt across four routes. Validate the three matching proposals and record the fourth route's rate limit.
- [ ] P8-04 · Obtain a valid OpenRouter free proposal after cooldown. Require fresh owner input. Do not use paid fallback or switch accounts.
- [x] P8-05 · Complete P5-06 and add the reviewer comparison, offline integration tests, recovery checks and updated handoff.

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

## Phase 4 evidence

- P4-01 through P4-05 added `workflow.py`, `review.py`, `evaluation.py` and `pilot.py` in `src/patchwork/`, shared verification steps, CLI commands, tests and delivery changes. Read [D11 and D12](docs/Decisions.md) and the [recovery contract](docs/Phase4.md).
- Installed the 0.4.0 wheel on Windows Python 3.13.1. Dependency checks and Ruff passed. [Local checks](CONTRIBUTING.md) covered six handoff tests and 61 bundled files. Of 62 CLI tests, 61 passed and the Windows symlink privilege test skipped. Four real Docker integration tests passed, including three independent CLI processes and nine recorded effects. Simulated interruptions verified committed results are reused and unknown outcomes stop.
- [Offline pilot](docs/Evaluation.md) completed ten scheduled runs with no exclusions. Hidden successes were 3/5 for the loop and 4/5 for the graph. Each hit one attempt limit. No model calls, publication or human approval. The [branch workflow](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-4%2Forchestrate) checks both platforms and reruns the pilot on Ubuntu.

## Phase 5 evidence

- Phase 5 added `src/patchwork/github.py`, `publication.py`, a receipt in `workflow.py`, the `publish` CLI, fake transport and decision suites, and cross-process Docker simulation. See [D13 and D14](docs/Decisions.md) and the [offline walkthrough](docs/Phase5.md). Fresh workflow IDs are required after an upgrade.
- Installed 0.5.0 on Windows Python 3.13.1. Dependency and Ruff checks passed. Of 83 CLI tests, 82 passed with one Windows symlink privilege skip. Four Docker integration tests passed. The cart test confirmed the same simulated draft on replay, one demo record and nine original Docker effects. No live App token, model call, PR or merge was used.
- Six handoff tests passed. The archive built and verified all 66 files. The five-case Docker pilot completed all ten runs with 4/5 graph and 3/5 loop successes. The local `dist/phase5-demo.json` contains the simulated preview, approval, result and replay comparison. Keep it out of Git.
- The [Phase 5 branch workflow](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-5%2Fpublish) runs the offline suites and pilot. Delivery remains main-only. P5-06 needs explicit live authorization and a selected installation. A Git push for CI does not authorize the product to publish drafts.

## Phase 6 evidence

- Phase 6 adds `service/`, `dashboard/`, `tests/service/`, `compose.yaml` and `alembic.ini`. See [D15 and D16](docs/Decisions.md), [service contracts](docs/API.md) and [local startup](docs/Phase6.md). Run `python -m service.launch --demo` after setup. The demo remains a trusted local fixture profile.
- Windows Python 3.13.1 · 82 of 83 CLI tests passed with one symlink privilege skip. Four Docker tests and seven service tests passed. A simulated lease loss after the first real Docker check recovered with nine checks total. Cross-user denial, event offsets, conflicting decisions, rejection, rollback, revocation and signed webhook replay passed. Two Chrome workflows passed with the real broker. Checked mobile and desktop layouts. Vue type-check, production build, dependency and Ruff checks passed.
- The five-case pilot completed ten runs. Graph 4/5, loop 3/5, zero model calls. Six archive tests and the 96-file bundle are part of the handoff checks. The [branch CI](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-6%2Foperate) includes a separate service and Chrome job. No live GitHub App setup, external PR or merge.

## Phase 7 evidence

- P7-01 through P7-04 added `src/patchwork/heldout.py`, revised the evaluation CLI, added `tests/cli/test_heldout.py`, `scripts/scorecard.*`, `dashboard/tests/scorecard.mjs`, `scripts/scenarios.py`, the login fixtures, separate Dockerfile and CI gates. See [D17 and D18](docs/Decisions.md).
- Windows Python 3.13.1, installed 0.7.0. Corrected two initial preflight failures before scoring. All 30 bases and references passed final checks. [60 recorded runs](docs/heldout-v1.json) yielded 22/30 loop successes and 11/30 graph successes. No exclusions, calls to models or remote publication. The original pilot remained 3/5 and 4/5. The [FastAPI demo](docs/Phase7.md) reached review on attempt one and refused preview after three failures in the negative case.
- Local checks passed. 91 of 92 CLI tests passed, with one Windows symlink privilege skip. Four Docker tests, seven service integration tests, two Chrome workflows and desktop/mobile scorecard checks passed. Dependency, Ruff, Vue build and type checks passed. Six handoff tests and a 108-file verified bundle. See [branch CI](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-7%2Fevaluate).
- Run `python scripts/scorecard.py` after setup. Review the 11 matching patches blocked by the import and call rule. Keep this baseline fixed. Any future policy change needs a new split. The live App demo, hosting and release are unverified and remain owner decisions.

## Latest handoff

- [Phase 8 evidence](docs/Phase8.md) and [decisions D19–20](docs/Decisions.md). Changes include `review.py`, `workflow.py`, `evaluation.py`, `scripts/review_cases.py`, `scripts/reviewer_study.py`, `scripts/live_cart.py`, `scripts/github_demo.py`, Vue read recovery, tests, CI and the portable bundle.
- Windows Python 3.13.1 with installed 0.8.0. [Fresh comparison](docs/review-v1.json) scored 15/30 legacy and 22/30 updated. False rejections fell from 13 to 1, false acceptances rose from 2 to 7. One concurrent rerun stopped on three container failures. A complete sequential repeat reproduced every original decision. No skipped cases in the published result.
- Local checks passed. 105 of 106 CLI tests passed with one Windows symlink privilege skip. Four Docker tests, seven PostgreSQL service tests and the ten-run pilot passed (3/5 loop, 4/5 original graph). Chrome initially failed to reconnect after a dropped read. Added one transport retry for reads and a forced-disconnect test. Both Chrome flows and both scorecard widths passed after rebuilding. Ruff, dependency checks, six handoff tests and the 117-file archive check passed. [Branch CI](https://github.com/23f2003236/PatchWork/actions?query=branch%3Aphase-8%2Freviewer) repeats the comparisons without credentials.
- Groq, Gemini and NVIDIA matched the reference cart patch. OpenRouter returned 429. The confirmed draft changed only the example file. No secrets or local session state belong in the bundle. For offline reproduction start with `python -m scripts.reviewer_study --compare docs/review-v1.json` after setup. Do not reuse this split for tuning or publish another demo under the previous approval.

## Handoff template

```text
Phase and completed IDs
Changed files and observable behavior
Commands run and outcomes, including skipped checks
Decisions or deviations with rationale
Blockers and unverified assumptions
Next ID and first action
```
