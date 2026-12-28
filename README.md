# PATCHWORK

**From issue to tested pull request.**

[![Phase 0 checks and delivery](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml/badge.svg?branch=main)](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml)

A developer reports a bug. PATCHWORK will find the relevant Python code, reproduce the failure, propose a small change and show the test results next to the diff. The developer decides whether to open a draft pull request.

**Current milestone · Phase 0** — project specifications, handoff and delivery automation. The CLI, model adapters, test sandbox and GitHub App are planned. No product install or API key is needed yet.

[Start the next session](AGENTS.md) · [Pick a task](Task.md) · [Inspect CI runs](https://github.com/23f2003236/PatchWork/actions)

## First target

A local, read-only investigation. The following command illustrates the **planned Phase 1 interface**.

```sh
patchwork inspect --repo ./demo-app --query "valid login returns 500" --json
```

The report should identify candidate files, symbols, imports and nearby tests. Each match should explain why it ranked there. The same input should give the same report offline. [See the sample response and edge cases](docs/Phase1.md).

## What a successful fix will look like

| Evidence | Example for a login failure |
| --- | --- |
| Reproduction | A new test fails on the original commit for the reported reason. |
| Change | A small diff fixes the login path and includes the regression test. |
| Verification | Valid input succeeds, invalid credentials yield 401 and missing fields yield 422. Existing tests still pass. |
| Decision | A reviewer sees the exact diff, test output and remaining uncertainty. Only approval of that revision unlocks a draft PR. |

This is the demo specification. Results will be published after reproducible runs.

## Verify this checkout

Use Python 3.12 or newer and Git. Run from the project root. These checks use the standard library and work without credentials.

```sh
python scripts/handoff.py check
python -m unittest discover -s tests -v
python scripts/handoff.py build
python scripts/handoff.py verify
```

The build writes a portable handoff and SHA-256 checksum to `dist/`. [Delivery guide](docs/Delivery.md) covers downloads and recovery.

## Project map

| Need | Read |
| --- | --- |
| User goals, release criteria and scope | [Product requirements](PRD.md) |
| Current work, dependencies and completion checks | [Task ledger](Task.md) · [Agent instructions](AGENTS.md) |
| First CLI and ranking rules | [Phase 1 brief](docs/Phase1.md) |
| Components, agent loop and design decisions | [Architecture](docs/Architecture.md) · [Decisions](docs/Decisions.md) |
| Persistence, permissions and resumability | [Database](Database.md) · [API contracts](docs/API.md) |
| Free-tier routing and data controls | [Providers](docs/Providers.md) · [Security](SECURITY.md) |
| Benchmarks and failure analysis | [Evaluation](docs/Evaluation.md) |
| Local checks, reviews and CI/CD | [Contributing](CONTRIBUTING.md) · [Delivery](docs/Delivery.md) |

The planned provider pool includes OpenRouter, NVIDIA, Groq and Gemini. All routes start disabled. Offline investigation and CI must stay usable even if every provider is unavailable.
