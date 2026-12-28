# Evaluation protocol

**Status** · Phase 4 pilot measured on five owned fixtures. Phase 7 still needs a held-out 30-case comparison.

## Reproduce the local pilot

After [setup](../CONTRIBUTING.md) and building the Phase 3 image, run `patchwork evaluate --json`. The [runner](../src/patchwork/evaluation.py) creates temporary projects from [fixed cases](../src/patchwork/pilot.py). No credentials are required. Keep the JSON for per-run IDs, attempt evidence, timings, fixture hashes and configuration. Exit 3 indicates blocked preflight. A completed experiment exits 0 even when individual cases fail.

Each base must pass its existing tests and Ruff, fail its named regression and fail the hidden assertion. Its reference must succeed on the first attempt and pass the hidden test. Any invalid preflight stops scheduling. Both arms receive identical visible inputs, replacements, operator search, three attempts and a 30-second per-check limit. The loop runs first on odd cases, the graph first on even cases. Each run uses a fresh snapshot. Only the scorer sees the hidden test, in a separate Docker check on a reconstructed candidate with matching digests. The oracle result never feeds repair.

### Windows Python 3.13.1 with Linux Docker, pilot-v1

One repetition per strategy. All five cases passed preflight. SHA-256 prefixes for this local run were `b777a5a08460` for the suite, `5af6a579f7a0` for installed source, `79932233000f` for the image and `b7279b9e47ea` for configuration. No mypy in the pilot. The Docker restart test includes mypy.

| Fixture | Single loop | Workflow with review |
| --- | --- | --- |
| subtotal | Pass on attempt 2 | Pass on attempt 2 |
| eligible | Pass on attempt 1 | Pass on attempt 1 |
| area | Visible checks pass, hidden assertion fails | Literal return blocked, pass on attempt 2 |
| remaining | Attempt limit reached | Attempt limit reached |
| charge | Existing test fails, pass on attempt 2 | Existing test fails, pass on attempt 2 |

| Measure | Single loop | Workflow with review |
| --- | --- | --- |
| Visible verification | 4/5 | 4/5 |
| Task success including hidden tests | 3/5 | 4/5 |
| First visible or review failures recovered through hidden success | 2/3 | 3/4 |
| Existing test regressions per comparable candidate | 1/5 | 1/6 |
| Runs with 0, 1 and 2 retries | 2, 2, 1 | 1, 3, 1 |
| Blocked by attempt limit | 1/5 | 1/5 |
| Median and nearest-rank p95 seconds | 4.400, 5.886 | 5.022, 5.951 |

Both strategies used zero model calls and tokens. No usage was missing. Human acceptance was unavailable. Shared inspector recall at 1 was 5/5 with one relevant module per project and explicit module names in the issues. Latency includes scoring and excludes setup and reference preflight. With five observations the p95 is the maximum.

The area proposal returned 36 for every rectangle. The visible 12 by 3 example and an integer type check both passed. The loop stopped there and failed on other dimensions. Static review requested revision and consumed the same pre-supplied replacement available to both strategies. For remaining stock, all three proposed expressions failed the oversell example. Both arms stopped without using the reference solution.

These synthetic cases were authored to exercise specific branches. They cannot establish general model accuracy, statistical significance or a speed advantage. The protocol below applies to the larger study.

## Dataset

Use owned Python fixtures with fixed base commits and independent acceptance tests. Target 8 logic bugs, 6 API contract failures, 4 import errors, 4 validation cases, 4 regressions and 4 test-coverage tasks. Keep tuning examples separate from held-out cases. Include the [login scenario](../PRD.md) in development.

Each case needs an ID, issue text, pinned snapshot, allowed edits, relevant files, reproducible environment, expected pre-fix failure, required checks, hidden oracle and cleanup step. For coverage tasks use a faulty variant that the new test must detect. Keep oracle files outside model context and writable workspaces.

## Experiment

1. Preflight each fixture on the base and known-good reference. Exclude invalid fixtures before freezing the suite. Publish reasons for exclusions.
2. Compare a single-loop baseline with the specialized workflow. Hold model ID, tools, token and time limits, environment, case order policy and maximum attempts constant. Disable cross-model fallback in the controlled comparison.
3. Run each strategy on fresh snapshots with the same declared repetitions. Capture run ID, code SHA, suite version, model revision if known, configuration digest and availability. Separate provider outages from patch failures.
4. A bug-fix success needs correct reproduction, passing hidden acceptance tests, no new failures and no policy violation. Human acceptance is a separate outcome. Include blocked, failed and timed-out scheduled runs in the primary denominator.

## Measures

| Measure | Calculation |
| --- | --- |
| Task success | Successful runs divided by all scheduled runs |
| Localization recall at K | Per case, relevant files found in top K divided by labeled relevant files. Average across labeled cases. |
| Regression rate | Evaluated patches introducing a previously passing test failure divided by patches with comparable before/after checks |
| Recovery | First-attempt failures later verified in budget divided by first-attempt failures |
| Human acceptance | Approved revisions divided by revisions with a recorded human decision |
| Usage and latency | Median and p95 wall time, total calls, known token usage and missing-usage count per strategy |

Publish numerator and denominator, sample size, retry distribution, blocked reasons and at least one sanitized failure walkthrough. Use “unavailable” for zero denominators. Report offline fixtures separately from live model runs. Do not extrapolate an internal score to a public benchmark.
