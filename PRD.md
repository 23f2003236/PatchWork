# Product requirements

- **Owner** · repository maintainer
- **Stage** · Phase 5 local revision-bound decisions and draft simulation. GitHub App integration has offline coverage. The owner deferred a real demonstration.
- **Primary user** · a developer with a reproducible issue in an authorized Python repository

## User outcome

The developer needs enough evidence to accept or reject a proposed fix without reconstructing the agent's investigation. The smallest useful outcome is a list of relevant locations with an explanation. The release outcome is a tested patch and an optional draft pull request.

## Milestones and acceptance

| ID | Capability | Observable pass condition | Delivery |
| --- | --- | --- | --- |
| R1 | Find relevant code | Local CLI lists deterministic, explained matches and skipped files without modifying or executing the target. | P1 |
| R2 | Propose a bounded fix | A structured plan cites inspected ranges. A validated patch targets a disposable copy and preserves the base revision. | P2 |
| R3 | Reproduce and verify | The regression test fails for the intended reason before the fix and passes afterward. Existing checks run with recorded outcomes. | P3 |
| R4 | Recover and review | At most three implementation attempts. A separate review receives the diff and evidence. Exhaustion produces a visible blocked result. | P3–4 |
| R5 | Resume safely | A stopped worker resumes the correct run without replaying completed external effects. | P4 |
| R6 | Let the developer decide | Approval is tied to the exact revision. Rejection, cancellation or stale approval prevents publication. | P5 |
| R7 | Deliver a draft | One authorized action creates at most one draft PR with evidence, never a merge. | P5 |
| R8 | Inspect progress | A task view shows timeline, diff, test output, reviewer findings, usage and reason for any stop. | P6 |
| R9 | Measure reliability | A repeatable evaluation reports successes, failures, blocked runs, time and token use with sample size. | P4–7 |

## Reference scenario

In a controlled FastAPI demo, valid credentials unexpectedly produce HTTP 500. The developer requests a fix and regression coverage. The contract requires success for valid credentials, 401 for invalid credentials, 422 for missing input and unchanged response shape. Preserve unrelated behavior. The agent must discover the cause from code and evidence.

**Negative demo** — introduce a failing check that the agent cannot resolve within budget. Preserve the best diff and diagnostics, flag the run as blocked and demonstrate that no remote branch was created.

## Product rules

- V1 focuses on Python repositories, small bug fixes, tests and limited multi-file edits. Small features follow reliable bug fixes. Local inspection remains usable without accounts.
- Default to offline. Remote inference requires an explicitly enabled free route and permission to send the selected code. No paid fallback. See [provider policy](docs/Providers.md).
- Every success claim must link to a check or observation. An unavailable test environment means unverified. A passing test alone cannot authorize publication.
- V1 excludes automatic merges, production execution, broad rewrites, arbitrary shell access, cross-repository edits and a public multi-tenant sandbox.

## Release decision

Walk through both demos from fixed revisions. Verify access isolation, cancellation, stale-approval rejection, retry bounds and duplicate-delivery handling. Publish [evaluation results](docs/Evaluation.md) with limitations. Release remains pending until the maintainer reviews those artifacts. See the [task ledger](Task.md) for implementation order.
