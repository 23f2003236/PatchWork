# Contributing to PATCHWORK

Read [AGENTS.md](AGENTS.md) and choose an open [task](Task.md). Start from a clean understanding of local changes. Keep changes small enough to review and identify their acceptance case in the PR.

## Phase 0 setup

Git and Python 3.12+ are sufficient. No package install, Docker daemon or credentials are required to verify a checkout. On Windows use `py -3.13` if `python` does not select a suitable interpreter.

```sh
git clone https://github.com/23f2003236/PatchWork.git
cd PatchWork
python scripts/handoff.py check
python -m unittest discover -s tests -v
python scripts/handoff.py build
python scripts/handoff.py verify
```

Skip clone and change-directory steps in an existing checkout. See [delivery](docs/Delivery.md) for CI triggers and outputs.

## Review checklist

- Link the task ID, describe observed behavior and include exact check results. Distinguish skipped checks from passed checks.
- Update the ledger and affected contracts. Keep Markdown links relative, case-correct and file-based. Use fenced JSON for examples that should parse.
- The handoff archive uses an explicit allowlist in `scripts/handoff.py`. Add new handoff documents there and link them from the README map. Never bundle an entire working tree.
- Keep workflow permissions minimal and actions pinned to reviewed commits. Never add real API keys to examples, fixtures or CI.
- Preserve existing work. Review `git diff --cached` before publishing. Use a topic branch and PR for subsequent changes.
