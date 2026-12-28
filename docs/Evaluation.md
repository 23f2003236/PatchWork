# Evaluation protocol

**Status** · planned. No accuracy, cost or latency claims have been measured. P1 adds deterministic tests. P4 pilots five cases. P7 freezes 30 cases and publishes a comparison.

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
