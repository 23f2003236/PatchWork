# PATCHWORK

**From issue to tested pull request.**

[![PATCHWORK CI and delivery](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml/badge.svg)](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml)

A developer reports a bug. PATCHWORK will find the relevant Python code, reproduce the failure, propose a small change and show the test results next to the diff. The developer decides whether to open a draft pull request.

**Phase 2 · Propose a patch** — Find relevant modules, preview bounded context and review a candidate diff. The CLI runs offline by default. It applies edits only to temporary copies. Execution, regression checks and PR creation are future milestones.

[Start the next session](AGENTS.md) · [Pick a task](Task.md) · [Inspect CI runs](https://github.com/23f2003236/PatchWork/actions)

## Try it on the included example

Use Python 3.12+ in an activated virtual environment from this checkout. [Setup instructions](CONTRIBUTING.md) include PowerShell and POSIX commands. Installation may fetch the pinned build backend. Inspection runs offline with no third-party dependencies or API keys.

```sh
python -m pip install --no-deps .
patchwork inspect --repo examples/login --query "login auth"
```

```text
Python files: 2 | Test files: 1 | Symbols: 2 | Warnings: 0
Matches shown: 2
    7  tests/test_login.py  (import:auth, path:login, symbol:login)
    6  app/auth.py  (path:auth, symbol:login)
```

The test scores seven because `login` occurs in a symbol (+4) and path (+2), and `auth` occurs in an import (+1). Scores describe lexical overlap. They do not establish the cause of a bug.

```sh
patchwork inspect --repo src
patchwork inspect --repo examples/login --query "login auth" --top-k 1 --json
```

Omit the query for an inventory. JSON includes qualified symbols, line spans, imports, test flags and warnings. `--top-k` limits matches only. Check `truncated` and `warnings` before relying on coverage. Limits are 2,000 candidates, 512 KiB per file and 20 MiB total. Links and generated directories are skipped. Use a stable local tree. [Read the output contract and limitations](docs/Phase1.md).

## Preview a fix offline

The cart fixture adds unit price and quantity. Replay a saved response against that file to inspect the proposed correction.

```sh
patchwork propose --repo examples/cart --task "Fix item total" --file pricing.py --response examples/cart-response.json
```

```diff
-    return unit_price + quantity
+    return unit_price * quantity
```

The command prints a plan, acceptance criteria, line reference and diff digest. This example uses a synthetic response and makes zero network calls. The original file stays unchanged. A proposal is unverified until tested. Use `--preview` instead of `--response ...` to inspect the context locally. [Proposal guide](docs/Phase2.md)

## What a successful fix will look like

| Evidence | Example for a login failure |
| --- | --- |
| Reproduction | A new test fails on the original commit for the reported reason. |
| Change | A small diff fixes the login path and includes the regression test. |
| Verification | Valid input succeeds, invalid credentials yield 401 and missing fields yield 422. Existing tests still pass. |
| Decision | A reviewer sees the exact diff, test output and remaining uncertainty. Only approval of that revision unlocks a draft PR. |

This is the demo specification. Results will be published after reproducible runs.

## Verify this checkout

Run from the project root with the package installed in the active environment. The two test suites run offline.

```sh
python scripts/handoff.py check
python -m unittest discover -s tests -v
python -m unittest discover -s tests/cli -v
python scripts/handoff.py build
python scripts/handoff.py verify
```

The build writes a portable handoff and SHA-256 checksum to `dist/`. [Delivery guide](docs/Delivery.md) covers downloads and recovery.

## Project map

| Need | Read |
| --- | --- |
| User goals, release criteria and scope | [Product requirements](PRD.md) |
| Current work, dependencies and completion checks | [Task ledger](Task.md) · [Agent instructions](AGENTS.md) |
| CLI and ranking rules | [Inspection guide](docs/Phase1.md) |
| Components, agent loop and design decisions | [Architecture](docs/Architecture.md) · [Decisions](docs/Decisions.md) |
| Persistence, permissions and resumability | [Database](Database.md) · [API contracts](docs/API.md) |
| Free-tier routing and data controls | [Providers](docs/Providers.md) · [Security](SECURITY.md) |
| Benchmarks and failure analysis | [Evaluation](docs/Evaluation.md) |
| Local checks, reviews and CI/CD | [Contributing](CONTRIBUTING.md) · [Delivery](docs/Delivery.md) |

OpenRouter, NVIDIA, Groq and Gemini adapters are covered by mocked contract tests. Live inference is disabled by default. No provider account or live model has been verified.
