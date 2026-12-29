# Phase 4 · Resume a verified repair

The local workflow runs one reviewed fixture, applies the [Phase 3 gates](Phase3.md) and stops for a human decision. The [Phase 5 publisher](Phase5.md) can consume this evidence in a separate command.

## Try a restart

[Install PATCHWORK](../CONTRIBUTING.md) and build the trusted `patchwork-checks:0.3` image. Use a fresh run ID for the first command and keep both commands in the same directory.

```sh
patchwork workflow --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --mypy --run-id cart-01 --pause-after test --json
patchwork workflow --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --mypy --run-id cart-01 --resume --json
```

The first command finishes the base checks and records the failed subtraction candidate. It returns `PAUSED` with `next=repair`. A new process can run the second command. The operator search tries multiplication on the original bytes, passes four checks and reaches `WAITING_APPROVAL`. Repeating the second command returns the same evidence digest. The [process restart test](../tests/docker/test_workflow_restart.py) checks nine recorded effects and unchanged source.

## Progress and review

[LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence) uses one thread per run, synchronous SQLite checkpoints and conditional edges. Each node returns a new state. A pause occurs after one occurrence of the named node, even if more checks remain in that stage. Omit `--pause-after` when continuing to the end.

| Stage | Work per step | Next |
| --- | --- | --- |
| baseline | One existing check on the frozen base | baseline or reproduce |
| reproduce | Require the named assertion to fail | implement |
| implement | Count and validate one proposal from the original base | test or repair |
| test | One candidate check, starting with the regression | test, repair or review |
| repair | Require remaining budget and an available replacement | implement |
| review | Rebuild the diff, compare evidence and examine changed Python syntax | repair or waiting for a human |

Policy and infrastructure failures stop the run. The [reviewer](../src/patchwork/review.py) checks the complete sequence of outcomes, suite identities, patch and snapshot hashes. It flags function signature changes, added imports or calls outside [narrow Phase 8 exceptions](Phase8.md), new literal returns and common check suppressions. Findings include severity, code and the first edited line in the affected file. Evidence-wide findings have an empty path. A review failure consumes the current attempt. Supply a replacement with `--repair` at initial submission. No automatic operator search runs on a review objection. Three candidates total are available across all failures.

These rules are deliberately conservative. A legitimate API change may be blocked, and a subtle overfit can pass. Review does not establish semantic correctness. The [pilot](Evaluation.md) scores hidden behavior separately.

## Recovery contract

Use a private local `--state-dir` outside the target. It defaults to `.patchwork` under the current directory. IDs must match `[a-z0-9][a-z0-9_-]{0,63}`. A separate SQLite write transaction excludes concurrent owners. The OS releases it when the process dies. Keep the lock file and database together. Never open a checkpoint supplied by another party.

- Resume with the same resolved root, snapshot, ordered editable paths, task, regression bytes, assertion, proposal and replacement contents, type-check flag, image ID, timeout and installed source. The binding covers all of them. Drift blocks before a new test. Recover the exact inputs or choose a fresh ID.
- The checkpoint stores stage, status, binding digest, timeline, attempt records, check summaries and findings. The CLI reconstructs private candidates from caller inputs. Reports can include source, the diff and assertion text. Keep them private. Local tracing is disabled for graph execution.
- Each check reserves a unique attempt and check slot before Docker starts. The [effect ledger](../src/patchwork/workflow.py) commits outcomes independently before the graph advances. Replay after that commit reuses the matching result. A reserved slot without a result blocks with `UNCERTAIN_CHECK`. Inspect leftover jobs using the [runner recovery instructions](Phase3.md), reconcile manually and start a fresh run. A crash during execution cannot guarantee a known outcome.
- `RUN_EXISTS` protects against accidental overwrite. `RUN_NOT_FOUND` means there is no saved state for that ID. `RUN_BUSY` means another writer owns the run. Invalid effects or storage errors block progress. Use a trusted local disk and keep enough free space for SQLite journals.
- Exit 0 covers `PAUSED` and `WAITING_APPROVAL`. Only the latter sets `verified=true`. Exit 3 indicates a block, 2 invalid CLI usage and 1 an unexpected error. Terminal replay needs the original inputs and accessible image. The evidence digest covers sorted JSON before the digest field itself is added. It identifies content without granting authority.

Recovery tests inject interruptions both before and after an effect commit. See the [offline suite](../tests/cli/test_workflow.py) and [durable execution guidance](https://docs.langchain.com/oss/python/langgraph/durable-execution). Phase 5 adds the original report receipt at review completion. After upgrading the installed source, use a fresh run ID.
