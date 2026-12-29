# Security model

Phase 1 provides an offline, read-only inspector for stable, authorized local directories. Do not inspect a tree being concurrently modified. Use the installed console script from a trusted environment outside the target. Python interpreter startup and module search paths are outside the scanner's control. The CLI skips links, checks containment and bounds file reads. It is not a sandbox for hostile inputs. Later phases must satisfy the controls below before enabling execution or publishing.

## Trust boundaries

Phase 2 adds [proposal previews](docs/Phase2.md). Only use operator-controlled review files outside the target. A review is a local assertion of permission and free eligibility. It cannot verify billing or detect every secret. Protect reviews and credentials, keep live mode disabled for private repositories and treat model-generated code as untrusted even after syntax validation.

| Input or effect | Required control | Test before enabling |
| --- | --- | --- |
| Target repository | Treat text as data. Restrict paths, sizes and file types. Reject links and out-of-root reads. | Outside sentinel stays unread. No imported project module executes. |
| Model request | Apply [provider policy](docs/Providers.md), minimize and redact context. Keep telemetry local by default. | Fake transport receives no secrets and no unapproved code. |
| Model output | Validate schema, action, permitted file set and budgets in Python. | Reject arbitrary commands, traversal, binary patches and hidden changes. |
| Applying a patch | Disposable snapshot of a fixed revision. Protect tests, CI, credentials and policy files. Store new regression tests separately. | User checkout remains unchanged. Weakening original tests fails validation. |
| Running checks | Fixed commands, isolated disposable runner, no provider or GitHub tokens. | Confirm no host mounts, daemon socket, external network or inherited credentials. Timeout cleans up the job. |
| Approvals and publishing | Server-side access check, exact base, patch and evidence binding, short-lived installation token. | Changed diff and revoked grant cannot publish. Replays create no extra PR. |
| API, events and artifacts | Authenticate actors, verify webhook signatures before parsing, scope by repository and scrub logs. | Cross-user lookup and replay tests fail safely. |

## Runner boundary

[Phase 3](docs/Phase3.md) is for reviewed, owned fixtures on a trusted local Linux Docker engine. Build the image only from a trusted checkout. The host has Docker privileges and pins the resolved image ID for each run. The CLI streams the Python snapshot over stdin with no project mount. The entry point checks cgroup limits and isolation before unpacking. Its child receives a minimal environment. No application key, provider request or publisher capability is needed.

Do not run hostile public repositories or unreviewed model output through this local profile. The kernel is shared, a test can affect its own instrumentation and a compromised Docker service can violate assumptions. Require stronger isolation and an independent evidence channel before hosting untrusted workloads. See [Docker Engine security](https://docs.docker.com/engine/security/).

[Local workflow state](docs/Phase4.md) requires a trusted, private directory outside the inspected tree. Never deserialize a third-party checkpoint or share SQLite files. State includes diagnostic paths and digests. CLI reports can include the full diff. Keep both out of Git and Actions artifacts. A reviewer passing a revision grants no GitHub capability.

Only the [publisher](docs/Phase5.md) may obtain GitHub write access. It requires an explicit live destination, selected installation, authenticated maintainer and matching approval. Keep the App PEM outside the inspected tree and checkout, and keep user tokens out of CLI arguments, CI and logs. Local state is private and trusted. Anyone controlling the host and its credentials can impersonate a local decision. A multi-user service needs separate authentication and protected decision storage.

The publisher creates a new branch and an open draft only. Never merge or push directly to a default branch. A branch push or PR can trigger downstream automation. Review the destination's workflows before live use. [Phase 8](docs/Phase8.md) used a selected-repository installation for one approved draft. The Windows helper stores credentials outside the checkout under user-scoped DPAPI protection. Treat the signed-in Windows session as privileged. The registration page runs only on a trusted loopback interface for a limited time. Never expose it remotely.

## Local dashboard

The [Phase 6 launcher](docs/Phase6.md) starts a single-user loopback demo. Any user on the machine who can reach the listener can enter the demo account. Never expose this endpoint through a tunnel or reverse proxy. The HTTP API accepts only server-owned fixtures. The dashboard has no live publishing path. All SSE batches, decisions and worker leases require current grants. Browser writes use a same-origin check and custom request header.

Keep `.patchwork/service.env`, session material, broker state, evidence and PostgreSQL data private. The worker has Docker privileges. Redis carries only IDs over an authenticated local broker. The API and worker share one trusted host. Automated deletion of expired files and production identity management are pending. A PostgreSQL backup alone cannot restore SQLite checkpoints or artifact bytes.

## Handling secrets and incidents

- Keep real keys in local ignored settings or a secret manager. Never put them in screenshots, issues, prompts, PRs, logs, fixtures or Actions artifacts. [The example](.env.example) must stay blank for every key.
- If a secret appears, revoke or rotate it immediately, stop affected jobs, review access and remove exposed artifacts. Deleting a file does not revoke its value.
- For a sensitive report use GitHub private vulnerability reporting if enabled, or arrange a private channel with the maintainer. Public issues should contain only a sanitized description. Include version, impact and safe reproduction context.
