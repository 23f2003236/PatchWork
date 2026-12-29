# Phase 5 · Review and publish a draft

The [publisher](../src/patchwork/publication.py) loads a completed local graph under its exclusive run lock. The default destination is a local SQLite simulation. The [GitHub App adapter](../src/patchwork/github.py) has been exercised with a fake transport. [Phase 8](Phase8.md) completed one owner-authorized installation and draft. The prior approval cannot authorize a new draft.

## Offline walkthrough

[Install the current package](../CONTRIBUTING.md) and build the Docker image. Run the following in PowerShell from the checkout root. Use a new ID for every new review. The installed source is part of the binding, so older 0.4.0 checkpoints require a fresh workflow. Docker must still resolve the same image when reading a finished run.

```powershell
$run = "cart-" + [guid]::NewGuid().ToString("N")
$inputs = @("--repo", "examples/cart", "--task", "Fix item total",
    "--file", "pricing.py", "--proposal", "examples/cart-first.json",
    "--regression", "examples/cart-regression.py", "--expect", "quantity total",
    "--mypy", "--run-id", $run)
patchwork workflow @inputs
patchwork publish @inputs --action preview
```

Inspect the target, actor, base, paths, diff, check results and evidence. The workflow repairs subtraction with multiplication. The draft describes the checks and links them to digests. The external regression stays outside the published files. Copy the full `Revision` digest from the preview only after review.

```powershell
$revision = Read-Host "Reviewed revision digest"
patchwork publish @inputs --action approve --revision $revision
```

Approval records a decision. Run the next command separately when ready to simulate publication.

```powershell
patchwork publish @inputs --action publish --revision $revision
```

Expect `OFFLINE SIMULATED` and `offline://demo/fixture/pull/1`. Repeating the last command returns the same receipt. No GitHub installation, network request, repository mutation or notification occurs in the simulator. Add `--json` to any command for structured output. Treat previews as private since they contain a diff. The Linux [restart test](../tests/docker/test_workflow_restart.py) exercises this path in separate processes.

| Action | Required state | Outcome |
| --- | --- | --- |
| preview | Completed review or a matching prior record | Freeze the destination on first preview and show the exact revision |
| approve | Waiting, same digest, actor and current target | Record approval once. Identical retry preserves the timestamp. |
| reject | Waiting | Final `REJECTED` |
| cancel | Waiting or approved, before publication starts | Final `CANCELLED` |
| publish | Approved or reconciling the same operation | `SIMULATED` offline or `COMPLETED` with a confirmed live draft |

Every action except preview requires `--revision`. Choose `--action reject` instead of approve to decline. Use `--action cancel` before publishing to withdraw approval. Conflicting decisions fail. The CLI returns 0 for a recorded outcome including rejection, 2 for usage errors, 3 for a block and 1 for an unexpected failure. Check the status before reporting success.

## Live setup for a separately authorized demo

Use only a reviewed, owned fixture and a trusted host. The CLI has no sign-in wizard or webhook service. Keep App credentials separate from provider keys, the checkout, the inspected tree and Actions. Never send secrets through chat or place them in command arguments. The environment template stays offline.

1. Register a dedicated GitHub App with repository Contents and Pull requests read/write and Metadata read. Install it on selected repositories only. The adapter rejects all-repository installations and requires a single repository in each [installation grant](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app).
2. Set `PATCHWORK_APP_ID` and `PATCHWORK_INSTALLATION_ID` to numeric IDs. Set `PATCHWORK_APP_KEY_FILE` to an absolute, private PEM file outside the target. The client signs a short-lived [App JWT](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/obtaining-a-json-web-token-jwt-for-a-github-app) with PyJWT.
3. Set `PATCHWORK_GITHUB_REPO` to the exact canonical `OWNER/REPO`. Supply `PATCHWORK_USER_TOKEN` through a protected environment for the approving maintainer. Use a user token able to read their authenticated profile and the chosen repository's metadata. The installation separately checks the [maintainer role](https://docs.github.com/en/rest/collaborators/collaborators#get-repository-permissions-for-a-user). Only standard `admin` or `maintain` is accepted. The user token never publishes.
4. Start a fresh reviewed workflow. On **every** publish subcommand including the first preview add `--live --github OWNER/REPO --base BRANCH`. If the local target represents a subdirectory, add `--prefix examples/cart` or the matching remote directory. Do not mix live and simulated destinations on one run. Live preview contacts GitHub and obtains read access. Only the publish action can request a write token.
5. The base must exist. The entire scoped Python file set, including tests, must match Git blob IDs byte for byte. Line-ending conversion, symlinks, extra Python files and truncated trees can block. The verifier covers the Python snapshot only. Protect other build inputs and inspect repository Actions before authorizing a branch, since a push or draft may trigger them.

The adapter uses GitHub.com REST over HTTPS with [API version 2026-03-10](https://docs.github.com/en/rest/about-the-rest-api/api-versions). It rejects redirects, bounds response size and omits remote error bodies. GitHub Enterprise Server, organization-specific custom roles and untrusted public projects are outside this CLI profile.

## Binding and recovery

The local graph receipt records the original evidence digest and time. The publisher reconstructs the candidate, reruns static review, validates the receipt and binds the run, attempt, actor and repository IDs, installation, base branch and commit, prefix, file hashes, patch and evidence. A review lasts 24 hours and approval lasts 15 minutes. These local limits use the host clock. A new approval after expiry requires a new workflow. A changed binding requires new review. A local digest identifies content. It does not prove a person's intent. Protect the host, user token, private key and state directory.

The [Git database operations](https://docs.github.com/en/rest/guides/using-the-rest-api-to-interact-with-your-git-database) create a tree on the pinned base, a single-parent commit and one new `patchwork/<revision-prefix>` ref. No existing ref is updated. The [draft request](https://docs.github.com/en/rest/pulls/pulls#create-a-pull-request) uses `draft=true`. The CLI checks the branch and searches all PR states, including closed ones. Confirmation requires the expected repository IDs, branch names, head and base SHAs, open draft status, revision marker, number and URL. The run stores the confirmed result. Completion is historical evidence at confirmation time.

| Stop | Safe next action |
| --- | --- |
| `RUN_BUSY` | Let the active invocation finish. Do not remove its lock. |
| `INPUT_CHANGED`, `STALE_REVISION`, `REVIEW_EXPIRED`, `APPROVAL_EXPIRED` | Inspect the discrepancy. Start a fresh run for new work. |
| `UNCERTAIN_COMMIT` | Inspect the operation. A remote object may exist without a branch. The CLI will not recreate it automatically. |
| `UNCERTAIN_BRANCH` or `UNCERTAIN_DRAFT` | Repeat the same publish command to reconcile. Pending writes are never blindly resubmitted. |
| `BRANCH_CONFLICT`, `DRAFT_CONFLICT` or `STALE_BASE` | Inspect GitHub manually, including closed PRs, before starting another run. No force push or cleanup occurs. |

GitHub writes and SQLite commits cannot be atomic together. A crash can leave an unreferenced object or an orphan branch. A concurrent upstream change can leave a draft needing manual inspection. The journal prevents a second creation request for a pending draft in the same trusted run. It cannot coordinate independent state copies. The offline harness covers the [decision and replay cases](../tests/cli/test_publication.py) and [GitHub request contracts](../tests/cli/test_github.py). [Live draft #1](https://github.com/23f2003236/PatchWork/pull/1) was confirmed and replayed once.
