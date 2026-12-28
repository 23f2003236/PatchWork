# Contributing to PATCHWORK

Read [AGENTS.md](AGENTS.md) and choose an open [task](Task.md). Start from a clean understanding of local changes. Keep changes small enough to review and identify their acceptance case in the PR.

## Install the CLI

Use Git and Python 3.12+. Work from a trusted checkout. For a fresh clone, select the Phase 4 branch before installation.

```sh
git clone https://github.com/23f2003236/PatchWork.git
cd PatchWork
git switch phase-4/orchestrate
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

Install the package and check the entry point. Repeat the install after source changes. Setup downloads the pinned build backend, LangGraph, SQLite checkpointer, LangSmith and their dependencies. Offline builds require a populated wheelhouse.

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

For verification or workflow changes run the separate container suite on a trusted Docker Linux engine with cgroup v2. Build only from the tracked `sandbox` directory. The tests execute controlled fixtures in containers and include a deliberate timeout. Never run the fixture tests directly on the host.

```sh
docker build --tag patchwork-checks:0.3 sandbox
python -m unittest discover -s tests/docker -v
patchwork evaluate --json
```

See [verification](docs/Phase3.md), [restart and review](docs/Phase4.md), [pilot scoring](docs/Evaluation.md) and [CI triggers](docs/Delivery.md).

## Review checklist

- Link the task ID, describe observed behavior and include exact check results. Distinguish skipped checks from passed checks.
- Update the ledger and affected contracts. Keep Markdown links relative, case-correct and file-based. Use fenced JSON for examples that should parse.
- The handoff archive uses an explicit allowlist in `scripts/handoff.py`. Add new handoff documents there and link them from the README map. Never bundle an entire working tree.
- Keep workflow permissions minimal and actions pinned to reviewed commits. Never add real API keys to examples, fixtures or CI.
- Preserve existing work. Review `git diff --cached` before publishing. Use a topic branch and PR for subsequent changes.
