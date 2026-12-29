# Phase 7 · Evaluation and release review

**Decision** · Ready for maintainer review as a local demonstration. Public deployment and live GitHub acceptance remain pending. Read the [30-task comparison](Evaluation.md) and [per-run results](heldout-v1.json) first.

## Demonstrate both PRD outcomes

Use the [installed CLI](../CONTRIBUTING.md), a trusted checkout and Linux Docker. The second image adds pinned FastAPI dependencies to the existing isolated runner for these demos only. The [script](../scripts/scenarios.py) uses FastAPI TestClient inside Docker. There are no real accounts or external services.

```sh
docker build --tag patchwork-checks:0.3 sandbox
docker build --tag patchwork-login:0.7 --file sandbox/login.Dockerfile sandbox
python scripts/scorecard.py
python scripts/scenarios.py > dist/scenarios.json
```

Inspect the local JSON before closing the demo. It contains diagnostics, patch text and evidence hashes. Keep it out of Git. Both runs use the same [authentication module](../examples/login_demo/auth.py), [existing tests](../examples/login_demo/test_existing.py) and [new regression](../examples/login_regression.py). The base snapshot SHA-256 was `074ae9b775f2c1d42cd57fca1eb8ac52e52d822617ca8dae55002f1ebbafe8a4`. The local demo image ID started with `2727bf91da5b`.

| Observation | Corrected login | Exhausted repair |
| --- | --- | --- |
| Valid login on base | HTTP 500 confirmed, named assertion reproduced | Same base and assertion |
| Candidate | Read the stored user ID and preserve the public field name | Two wrong keys, then an incorrect offset |
| Regression | HTTP 200 and exact id and name for two accounts | Third candidate reaches HTTP 200 and fails the response shape check |
| Existing suite | Invalid credentials 401, missing field 422 and unrelated health route 200. Three tests and Ruff passed | Baseline passed. Post-edit existing suite skipped after each regression failure |
| End state | Independent review passed. Waiting for human approval after one attempt | Blocked at three attempts. Last diff and failure location retained. Publisher preview refused before any remote call |

The script checks for the symptom and uses an AST rule to find the single missing dictionary key in this fixture. It is specific to this example. It does not infer general authentication logic. The negative case withholds the correct solution. Its final candidate progressed furthest, so the saved last diff is the best of these three. A recording fake confirms no publisher interaction. No live GitHub branch or draft was requested by the product.

## Threat review

| Risk | Control and evidence | Remaining limit |
| --- | --- | --- |
| Candidate sees the answer | [Manifest and input tests](../tests/cli/test_heldout.py) check the split and pins. Scorer injects the hidden assertion only in a separate container | Public synthetic fixtures can be memorized. Use a fresh split after tuning |
| Altered results or selective reporting | [Scorecard audit](../scripts/scorecard.py) checks each pair, base, outcomes and counts against scheduled runs. CI repeats the experiment | Hashes support comparison. Trust still depends on review of the code and measurement origin |
| Untrusted execution | [Docker tests](../tests/docker/test_runner.py) verify isolation, cleanup and check failures. Controlled fixtures only | Shared kernel and local Docker privileges preclude hostile workloads |
| Overly restrictive reviewer | Eleven valid patches blocked on an identical hash. Four other stops coincided with hidden failures | Keep the gate until a separate evaluation covers both helpful changes and unsafe operations |
| Wrong user or stale revision | [Service tests](../tests/service/test_api.py) exercise access, revocation, concurrent decisions and stale evidence. [Publication tests](../tests/cli/test_publication.py) exercise cancellation and duplicate delivery | Local demo account is shared by anyone with loopback access. No hosted identity or live App proof |
| Worker crash or data loss | Effect journal, lease recovery and [restart tests](../tests/docker/test_workflow_restart.py) | Checkpoints and artifacts need the same trusted disk. Manual retention and backup remain necessary |

## Delivery plan

1. Review the saved results, both demos and the [local dashboard](Phase6.md) on a trusted machine. Verify the [handoff](Delivery.md) and compare its checksum. Each change requires a clean CI run. Delivery on main is gated separately.
2. Before a release, the maintainer decides license, version, target and whether to proceed with the deferred live App test. P5-06 needs explicit authorization for a named repository, reviewed revision and one draft. No automatic merge.
3. A local release should include a tested wheel, source bundle, image identifiers, checksums, setup instructions and a limitations notice. Test a clean installation and restore of a local backup. On failure, stop the worker and API and restore the matching prior package, database, service settings and private checkpoint directory together. Never resume old threads against changed source.
4. Keep hosting off until identity, stronger execution isolation, durable shared checkpoints, retention and operational recovery have independent evidence. Provider activation is a separate opt-in. The offline scores cannot justify live deployment.
