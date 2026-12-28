# Phase 3 · Reproduce, repair and verify

`patchwork verify` runs a small, authorized Python fixture in disposable Linux containers. It collects evidence for review. It never writes back, connects to an inference service, opens a PR or runs target code on the host.

## Try a real repair

Use [the installed CLI](../CONTRIBUTING.md), a trusted Docker Linux engine with cgroup v2 and a trusted checkout. The commands work in PowerShell or a POSIX shell. Building requires registry and package access. Verification uses the prebuilt local image offline.

```sh
docker build --tag patchwork-checks:0.3 sandbox
patchwork verify --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --mypy
```

The [base](../examples/cart/pricing.py) adds price to quantity. Its [two existing tests](../examples/cart/tests/test_pricing.py) pass. The independent [regression](../examples/cart-regression.py) checks a three-item total and a zero quantity. [Attempt one](../examples/cart-first.json) deliberately subtracts. After the first failure, the CLI generates a multiplication edit locally, rebuilds the candidate from the original bytes and runs the checks again. No second response is supplied in this demo.

## Input contract

- Use a stable, owned fixture with at least one existing pytest test. This release targets small Python-only trees whose dependencies are available in the pinned image. No installation from the inspected project is allowed.
- Repeat `--file` for up to three editable files. `--task` and the selected files reconstruct [Phase 2](Phase2.md) context. `--proposal` accepts the JSON output of `patchwork propose --json` or a synthetic raw response. Save reports as UTF-8 without a BOM. For full reports, selected base fingerprints must match and the regenerated diff and digest must equal the stored values. A raw response is bound at verification time only.
- `--regression` points to one independent Python test outside the target, up to 64 KiB. Its literal assertion message must equal `--expect`. The label uses letters, digits, spaces, dots, hyphens and underscores, up to 100 characters. Use a unique non-sensitive label. The test is injected only for its own check. It must collect exactly one case.
- Every run requires pytest and Ruff. `--mypy` adds a type check on both base and candidate. Tool configuration is fixed by the image. Repository configuration, plugins, conftest hooks, non-Python assets and excluded paths are outside this profile.
- The snapshot contains only successfully inspected Python files. Warnings, truncation, unsafe paths, a collision with `test_patchwork_regression.py` or exceeding 128 files or 2 MiB block the run. Inspection exclusions still apply. Avoid any tree containing secrets.
- `--repair PATH` optionally supplies another offline JSON response against the same base. Repeat at most twice. Every replacement still goes through path, scope, syntax and edit validation.

## Verification gates

| Gate | Evidence | Stop condition |
| --- | --- | --- |
| Base | Original pytest suite, Ruff and optional mypy pass | Any existing failure, empty collection or unsupported environment |
| Reproduction | Exactly one assertion in the independent case fails with the requested message at a line in that file | Pass, wrong message, skip, collection error or unexpected exception |
| Implementation | Candidate checked against the original excerpts and applied to a fresh snapshot | Unauthorized edits or changed Phase 2 fingerprints |
| Candidate | Same regression passes, then existing suite, Ruff and optional mypy pass | Changed test identities, failed check or incomplete result |
| Repair | Failed candidate recorded, next edit revalidated from the base | No supported repair, infrastructure error or three attempted implementations |

The controller tries an explicitly supplied replacement first. Otherwise an assertion failure can trigger a small deterministic search over a single return expression such as `return price + count` or `return quantity > 0`. It avoids the original and previously tried alternatives. Arbitrary program synthesis and live model retries are outside this phase. Invalid edit attempts consume a slot. Transport and isolation failures terminate immediately.

## Evidence and exit codes

Add `--json` for the structured report. It includes image ID, base and regression digests, check outcomes, test counts and collected-ID fingerprints, attempt history, the last valid candidate when available and a digest of the report before adding `evidence_sha256`. Hashes identify content and do not authenticate a result. Failure locations are returned only for snapshot paths. Check order is fail-fast. Missing checks did not run.

- `0 VERIFIED` means all selected checks passed for that snapshot. Review is still required.
- `3 BLOCKED` identifies the stop reason. A retained candidate on a blocked run has no approval.
- `2` indicates invalid CLI input or root. `1` indicates an unexpected error.

## Isolation and recovery

[The runner](../sandbox/runner.py) receives a bounded snapshot on stdin. It checks UID, capabilities, privilege restrictions, seccomp, cgroup limits, tmpfs, root filesystem and network before unpacking code. Each check uses a fresh container with no host project mounts, no Docker socket, no application credentials and no external network. Child output is suppressed or capped. The host reads structured outcomes. Per-check limits are 30 seconds, one CPU, 512 MiB memory, 64 processes and a 64 MiB scratch filesystem. The local image tag is resolved to an immutable image ID once per verification.

Docker errors never trigger host execution. On timeout or interruption the controller targets only its own random container name for forced removal. A cleanup error blocks the run. After a host crash, inspect `docker ps -a --filter name=patchwork-` before removing any confirmed leftover job. Rebuild the trusted image if its tag is missing or its contents are uncertain.

Use only controlled, reviewed fixtures. Containers share a kernel and test code shares a process with pytest instrumentation. These checks cannot certify hostile code or detect a deliberately forged test result. See [security boundaries](../SECURITY.md) and [Docker run options](https://docs.docker.com/reference/cli/docker/container/run/).
