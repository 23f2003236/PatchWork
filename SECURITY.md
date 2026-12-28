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

Begin P3 with owned fixtures and pinned, prebuilt dependencies. Use an unprivileged identity, read-only base image, disposable writable scratch space, dropped capabilities, resource and wall-time limits and bounded output. Require a separate host or stronger isolation review before accepting hostile workloads. The Docker daemon is privileged infrastructure. See [Docker Engine security](https://docs.docker.com/engine/security/).

Only the publisher may obtain write access. Restrict the future GitHub App to selected repositories and grant permissions incrementally. Keep its credentials separate from this project's GitHub Actions token. No product workflow may merge or push directly to the default branch.

## Handling secrets and incidents

- Keep real keys in local ignored settings or a secret manager. Never put them in screenshots, issues, prompts, PRs, logs, fixtures or Actions artifacts. [The example](.env.example) must stay blank for every key.
- If a secret appears, revoke or rotate it immediately, stop affected jobs, review access and remove exposed artifacts. Deleting a file does not revoke its value.
- For a sensitive report use GitHub private vulnerability reporting if enabled, or arrange a private channel with the maintainer. Public issues should contain only a sanitized description. Include version, impact and safe reproduction context.
