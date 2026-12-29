# Evaluation protocol

**Phase 7 · heldout-v1** — The loop passed 22 of 30 tasks. The review graph passed 11. All 60 scheduled runs are included. This measures fixed offline repair and review controls on owned Python examples. No live model solved the issues.

[Per-run evidence](heldout-v1.json) · [Frozen cases](../src/patchwork/heldout.py) · [Demo and release review](Phase7.md)

## Reproduce the 30-case comparison

Follow [installation](../CONTRIBUTING.md) first. The first scorecard command checks and displays the saved Windows measurement without Docker. Open `dist/scorecard.html` in a browser to filter cases and inspect attempts. The optional preflight command does no scoring. A full run always repeats preflight.

```sh
python scripts/scorecard.py
docker build --tag patchwork-checks:0.3 sandbox
patchwork evaluate --suite heldout --preflight-only
patchwork evaluate --suite heldout --json > dist/heldout.json
python scripts/scorecard.py --compare dist/heldout.json
```

Use a shell that writes UTF-8, such as PowerShell 7. Keep fresh output separate. The [audit](../scripts/scorecard.py) recalculates counts and compares paired outcomes, patch hashes, review findings and check results. Run IDs, environment identities and elapsed time can vary. CLI exit 0 means scheduling finished. A blocked preflight exits 3. Audit failure or an infrastructure stop warrants investigation even if the CLI completed.

### Study design

- Windows Python 3.13.1 with Linux Docker. One repetition per strategy, four pairs in parallel. The loop starts first on odd positions and graph first on even positions. Both receive the same proposals and replacement budget. Three attempts maximum, 30 seconds per check, no mypy. Each trial uses a fresh temporary directory. Each check gets a disposable container with no host mounts.
- Each base is identified by a snapshot digest within the versioned manifest. One pin covers issues, allowed files, relevant paths, visible and hidden checks, proposed replies and reference plans. Installed source SHA-256 prefix `cc9f9d56a268`, suite `d7d16fffcbef`, image `cc190e3e4aee` and configuration `8d2df6470973`. Full values are in the JSON.
- Cases are separate from pilot and development demos. Existing tests and Ruff must pass on the base. An exact assertion with message `behavior` must fail on the base in both regression and hidden checks. The reference must pass on its first attempt and satisfy hidden acceptance. Initially the hidden checks for port and month passed on broken bases. We broadened the faulty boundaries and added independent boundary inputs before scoring. Final preflight passed all 30 with zero exclusions.
- Coverage tasks edit a predicate that checks a supplied function. It must accept the correct implementation and catch both visible and hidden faulty variants. Existing tests stay unchanged. Import tasks exercise a missing lazy import and preserve the unaffected null path.
- The scorer reconstructs the submitted patch, checks its identity and sends the hidden assertion to a separate Docker run. These checks were withheld from both strategies. The cases are now public and unsuitable for evaluating future tuning as unseen data.

### Measured outcomes

| Measure | Single loop | Graph with review |
| --- | ---: | ---: |
| Success including hidden checks | 22/30 (73.3%) | 11/30 (36.7%) |
| Passed visible gates including review when enabled | 29/30 | 14/30 |
| Hidden failures among scored candidates | 7/29 | 3/14 |
| Initial failures recovered to hidden success | 11/12 | 7/23 |
| Existing regressions per comparable patch | 7/36 | 7/37 |
| Runs with 0, 1 and 2 retries | 18, 11, 1 | 17, 12, 1 |
| No repair available | 0/30 | 15/30 |
| Reached attempt limit | 1/30 | 1/30 |
| Infrastructure failures or timeouts | 0/30 | 0/30 |
| Median and nearest-rank p95 seconds | 7.259, 9.378 | 6.956, 9.681 |
| Model calls, tokens, unknown usage | 0, 0, 0 | 0, 0, 0 |
| Human acceptance | Unavailable (0 decisions) | Unavailable (0 decisions) |

| Category | Loop | Graph |
| --- | ---: | ---: |
| Logic | 5/8 | 4/8 |
| API contract | 5/6 | 3/6 |
| Import | 3/4 | 0/4 |
| Validation | 2/4 | 1/4 |
| Regression | 4/4 | 3/4 |
| Coverage | 3/4 | 0/4 |

Both solved 11 pairs. The loop alone solved 11, the graph alone solved zero and neither solved eight. Shared localization recall was 21/30 at both K=1 and K=3. Each case labels one relevant module alongside two unrelated modules and an existing test. Issues often mention the target symbol. Both strategies receive the allowed path directly, so success does not measure end-to-end discovery.

### What the reviewer stopped

In all 11 loop-only wins the graph rejected the **same patch hash** for `NEW_IMPORT_OR_CALL`. For example, `decode` tried to import a missing JSON parser. Switching to `json.loads` fixed the visible list and hidden boolean inputs. Review treated the new import as a blocking change and no replacement remained. This check also blocks ordinary calls in coverage predicates.

Four other stops coincided with failures the loop missed. In `middle` a constant five satisfied the visible median example. The loop failed hidden duplicate inputs. Review stopped the literal, then rejected the replacement that called `sorted`. Blocked patches never receive a hidden score. Both arms accepted a faulty cursor patch that dropped zero. In `intersection` both exhausted all three attempts.

This study cannot isolate the cost of LangGraph from review policy, checkpoints and stopping points. Latency includes Docker contention and hidden checks where reached, excludes setup and preflight, and comes from one host under load. No provider availability or human preference was measured. Examples, responses and checks were authored together. Results do not estimate general coding accuracy. Evaluate any new review rules on a fresh split with negative controls for unsafe changes.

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
