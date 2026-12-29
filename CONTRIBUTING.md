# Contributing to PATCHWORK

Read [AGENTS.md](AGENTS.md) and choose an open [task](Task.md). Start from a clean understanding of local changes. Keep changes small enough to review and identify their acceptance case in the PR.

## Install the CLI

Use Git and Python 3.12+ for the CLI. For the service use Python 3.13, Node 24 and Docker Compose. Work from a trusted checkout of the Phase 8 branch.

```sh
git clone https://github.com/23f2003236/PatchWork.git
cd PatchWork
git switch phase-8/reviewer
```

On Windows in PowerShell, activate a new environment for this terminal.

```powershell
py -3.13 -m venv .venv
$env:Path = "$((Resolve-Path .venv\Scripts).Path);$env:Path"
```

On Linux or macOS use the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
```

Install the package and check the entry point. Repeat the install after source changes. Setup downloads the pinned build backend, LangGraph, SQLite checkpointer, LangSmith, PyJWT with cryptography and their dependencies. Offline builds require a populated wheelhouse.

```sh
python -m pip install .
python -m pip check
patchwork inspect --help
patchwork inspect --repo examples/login --query "login auth" --json
patchwork propose --repo examples/cart --task "Fix item total" --file pricing.py --response examples/cart-response.json --json
```

## Verify changes

Run both suites. The CLI tests invoke the installed executable on PATH and the installed package. The handoff tests and archive commands can run without installation. The junction case is Windows-only and Windows symlink creation may require privileges. Record skips.

```sh
python scripts/handoff.py check
python -m unittest discover -s tests -v
python -m unittest discover -s tests/cli -v
python scripts/handoff.py build
python scripts/handoff.py verify
```

## Docker integration

For verification, workflow or publication changes, run the container suite on a trusted Docker Linux engine with cgroup v2. Build only from the tracked `sandbox` directory. Tests execute controlled fixtures in containers, including a deliberate timeout. Never run the fixture tests directly on the host.

```sh
docker build --tag patchwork-checks:0.3 sandbox
python -m unittest discover -s tests/docker -v
patchwork evaluate --json
```

The CLI suite exercises GitHub contracts with an injected fake transport. The Docker restart test runs preview, approval, simulated draft creation and replay using the installed CLI. No GitHub App secrets or real draft are required. See [verification](docs/Phase3.md), [restart and review](docs/Phase4.md), [publication](docs/Phase5.md), [pilot scoring](docs/Evaluation.md) and [CI triggers](docs/Delivery.md).

## Service and dashboard

Follow [Phase 6 setup and verification](docs/Phase6.md). Run the PostgreSQL integration tests and the Chrome suite on a fresh schema. They require the built Docker image. Run `python -m ruff check service tests/service` with Ruff installed, then `npm run build --prefix dashboard` to type-check and compile the Vue client. Do not expose the demo session outside loopback.

## Benchmark and release review

Run the [held-out comparison](docs/Evaluation.md), the [two login scenarios](docs/Phase7.md) and `node dashboard/tests/scorecard.mjs` after generating the scorecard and installing dashboard dependencies. Use a new version and independent fixtures for any future study. Never tune on the published outcomes and continue describing the same cases as unseen. Run `python -m scripts.reviewer_study --compare docs/review-v1.json` for the [new paired review study](docs/Phase8.md). Run Docker-intensive suites sequentially on a local workstation. Live scripts are owner-operated and excluded from tests.

## Review checklist

- Link the task ID, describe observed behavior and include exact check results. Distinguish skipped checks from passed checks.
- Update the ledger and affected contracts. Keep Markdown links relative, case-correct and file-based. Use fenced JSON for examples that should parse.
- The handoff archive uses an explicit allowlist in `scripts/handoff.py`. Add new handoff documents there and link them from the README map. Never bundle an entire working tree.
- Keep workflow permissions minimal and actions pinned to reviewed commits. Never add real API keys to examples, fixtures or CI.
- Preserve existing work. Review `git diff --cached` before publishing. Use a topic branch and PR for subsequent changes.
