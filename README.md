# PATCHWORK

**From issue to tested pull request.**

[![PATCHWORK CI and delivery](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml/badge.svg)](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml)

A developer reports a bug. PATCHWORK will find the relevant Python code, reproduce the failure, propose a small change and show the test results next to the diff. The developer decides whether to open a draft pull request.

**Phase 8 · Review and live demo** — See [the one-line cart correction](https://github.com/23f2003236/PatchWork/pull/1/files). Three live providers matched the tested reference. An authorized GitHub App created one draft. On a separate 30-patch reviewer study, correct decisions rose from 15 to 22, but incorrect acceptances rose from 2 to 7. [Evidence and trade-offs](docs/Phase8.md)

**Phase 7 · Offline evaluation** — A paired run on 30 synthetic Python tasks recorded 22 successes for the loop and 11 for the review graph. The reviewer rejected 11 identical patches that passed hidden checks in the loop. [Results and limitations](docs/Evaluation.md) · [Release review](docs/Phase7.md)

Run `python scripts/scorecard.py` after [CLI setup](CONTRIBUTING.md). Open `dist/scorecard.html` for a searchable, offline comparison of all 60 results. Use `patchwork evaluate --suite heldout --json` with the Docker image below to repeat the study. The workspace still uses fixed proposals and simulated approvals.

[Start the next session](AGENTS.md) · [Pick a task](Task.md) · [Inspect CI runs](https://github.com/23f2003236/PatchWork/actions)

## Open the workspace

Use a Python 3.13 virtual environment, Node 24 and Docker with Linux containers. From a trusted checkout run the commands below.

```sh
python -m pip install . -r service/requirements.txt
npm ci --prefix dashboard
npm run build --prefix dashboard
docker build --tag patchwork-checks:0.3 sandbox
python -m service.launch --demo
```

Visit [Patchwork on localhost](http://127.0.0.1:8765). Open the cart review, inspect the failed first attempt, then compare the corrected Python line. Use Ctrl+K or Cmd+K to search. The local session is for a trusted single-user workstation only. [Startup, permissions and recovery](docs/Phase6.md)

## Try it on the included example

Use Python 3.12+ in an activated virtual environment. [Setup instructions](CONTRIBUTING.md) include PowerShell and POSIX commands. Installation downloads the build backend and workflow dependencies. The examples run offline without provider keys.

```sh
python -m pip install .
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

## Watch a failed candidate recover

Use the included fixture with Docker running in Linux mode. The build fetches pinned tools. Verification is offline. Only run this profile on owned, reviewed fixtures.

```sh
docker build --tag patchwork-checks:0.3 sandbox
patchwork verify --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --mypy
```

```text
VERIFIED  original unchanged
Base       pytest=PASS  ruff=PASS  mypy=PASS  regression=EXPECTED_FAILURE [test_patchwork_regression.py:5]
Attempt 1  regression=FAIL [test_patchwork_regression.py:5]  (replay)
Attempt 2  regression=PASS  pytest=PASS  ruff=PASS  mypy=PASS  (operator_search)
```

The first proposal deliberately uses subtraction. After the regression fails, the CLI tries another operator on a fresh snapshot. Multiplication passes the checks. Add `--json` to capture evidence and the diff. Automatic repair covers simple arithmetic and comparisons. Other fixes can use saved replacement responses. [Verification guide](docs/Phase3.md)

## Pause, resume and compare

With the same Docker image, pause after the first candidate check. Restart from a new terminal with the same environment and working directory.

```sh
patchwork workflow --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --run-id cart-demo --pause-after test
patchwork workflow --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --run-id cart-demo --resume
patchwork evaluate --json
```

A fresh run needs a unique ID. Keep the private `.patchwork` state outside the target. The second command resumes at repair, then a separate reviewer checks the candidate and its evidence. The last command compares five synthetic tasks against the single-loop baseline using separate acceptance tests. [Recovery guide](docs/Phase4.md) · [Measured results](docs/Evaluation.md)

## Review a draft offline

Use a fresh run created with this version. After the cart workflow reaches `WAITING_APPROVAL`, preview its proposed destination, diff and evidence.

```sh
patchwork publish --repo examples/cart --task "Fix item total" --file pricing.py --proposal examples/cart-first.json --regression examples/cart-regression.py --expect "quantity total" --run-id cart-demo --action preview
```

The first preview freezes the destination. Use the returned revision digest for each decision. Approval and draft creation are separate commands. The default result is `SIMULATED`. [Try the full offline demo and read the GitHub App setup](docs/Phase5.md).

## Login demo

| Evidence | Example for a login failure |
| --- | --- |
| Reproduction | A new test fails on the original commit for the reported reason. |
| Change | A small diff fixes the login path and includes the regression test. |
| Verification | Valid input succeeds, invalid credentials yield 401 and missing fields yield 422. Existing tests still pass. |
| Decision | A reviewer sees the exact diff, test output and remaining uncertainty. Only approval of that revision unlocks a draft PR. |

The [FastAPI walkthrough](docs/Phase7.md) reached human review after one correction. The negative run exhausted three attempts, retained the last diff and blocked preview with zero remote calls.

## Verify this checkout

Run from the project root with the package installed in the active environment. The Docker integration suite requires the image built above.

```sh
python scripts/handoff.py check
python -m unittest discover -s tests -v
python -m unittest discover -s tests/cli -v
python -m unittest discover -s tests/docker -v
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
| Docker setup, limits and self-correction | [Verification guide](docs/Phase3.md) |
| LangGraph, checkpoints and review | [Workflow guide](docs/Phase4.md) |
| Approval, cancellation and draft recovery | [Publication guide](docs/Phase5.md) |
| Dashboard, Celery and service tests | [Local workspace](docs/Phase6.md) |
| Components, agent loop and design decisions | [Architecture](docs/Architecture.md) · [Decisions](docs/Decisions.md) |
| Persistence, permissions and resumability | [Database](Database.md) · [API contracts](docs/API.md) |
| Free-tier routing and data controls | [Providers](docs/Providers.md) · [Security](SECURITY.md) |
| Benchmarks and failure analysis | [Evaluation](docs/Evaluation.md) · [Measured evidence](docs/heldout-v1.json) · [Demo and release plan](docs/Phase7.md) |
| Local checks, reviews and CI/CD | [Contributing](CONTRIBUTING.md) · [Delivery](docs/Delivery.md) |

All provider and App tests run offline. The interactive [cart probe](scripts/live_cart.py) needs explicit consent. Groq, Gemini and NVIDIA returned valid fixes in one controlled exercise. OpenRouter was rate limited. The dashboard cannot publish a real draft.
