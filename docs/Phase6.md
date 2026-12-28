# Phase 6 · Local operations workspace

Use this on a trusted single-user workstation with Docker Desktop in Linux mode or a Linux Docker engine. The implementation runs FastAPI and one Celery worker on the host. PostgreSQL and Redis run in Compose. The worker sends owned fixture code to the restricted [Phase 3 runner](Phase3.md). No live models, GitHub installations, external PRs or arbitrary repositories are available from this service.

## Start

Use Python 3.13, Node 24, npm, Docker with Compose and an activated virtual environment. Run from the trusted repository root. The service uses this checkout for migrations, fixtures and the dashboard, in addition to the installed CLI. Initial setup requires registry access.

```sh
python -m pip install . -r service/requirements.txt
python -m pip check
npm ci --prefix dashboard
npm run build --prefix dashboard
docker build --tag patchwork-checks:0.3 sandbox
python -m service.launch --demo
```

Open [the local dashboard](http://127.0.0.1:8765). The optional `--demo` schedules six real offline scenarios, reusing the same request keys on subsequent launches. Leave it running while the dashboard fills. The demo records two simulated approvals and one rejection. It leaves the cart and rectangle patches waiting, and stock repair deliberately exhausts its attempts. Without `--demo` the launcher keeps existing history and schedules nothing.

The [launcher](../service/launch.py) generates private service values on first use, starts the [containers](../compose.yaml), migrates the database, initializes the local account and starts the API and worker. Use Ctrl+C in the launcher terminal to stop those processes. Stop Compose without deleting data with `docker compose --env-file .patchwork/service.env stop`. Keep the local environment file with its database volume. Regenerating credentials will not update an existing volume.

| Resource | Local address or path |
| --- | --- |
| Vue and HTTP | `127.0.0.1:8765`, [interactive API docs](http://127.0.0.1:8765/docs) |
| PostgreSQL 17 | `127.0.0.1:55432` |
| Redis 7 | `127.0.0.1:56379` |
| Private credentials | `.patchwork/service.env` and `.patchwork/service/public/local.key` |
| Evidence and graph state | `.patchwork/service/public/evidence` and `.patchwork/service/public/runs` |
| Browser test | Isolated schema, queue and `127.0.0.1:8766` |

## Use the dashboard

- Select **New run** and an owned fixture. Edit the task description to identify the run. The selected fixture determines the proposals and regression. Arbitrary issue solving and model calls are disabled.
- Watch the timeline, then compare **Patch**, **Checks** and **Evidence**. Attempt failures are retained. A blocked run can show its last candidate without becoming approvable. Search with Ctrl+K or Cmd+K. Repository shortcuts filter history.
- Review the exact revision. Reject closes it. Approve queues a separate local draft simulation. Cancel before the publication worker acquires its lease. No control merges or publishes to GitHub.
- Overview shows up to 200 recent authorized runs. Trend lines use the last 20 successive observations in this window. Verification rate measures verified snapshots among verified, blocked or failed outcomes. It includes verified patches later rejected by a human. Duration includes queue time through verification or a stop. System status checks the API, database and broker. A connected broker does not prove worker availability.

## Runtime and recovery

[PostgreSQL](../Database.md) owns access, tasks, decisions, ordered events and dispatch. The API periodically claims outbox rows with `SKIP LOCKED`. It retries queued work after 45 seconds and abandoned work after its 90-second lease expires. Redis carries opaque UUIDs. The worker locks each run and fences stale workers by lease owner and version. The [workflow](Phase4.md) uses a separate local SQLite checkpoint per thread. Keeping those files on the same host is essential for replay. This deployment cannot recover from losing its disk.

If a worker stops, restart the local launcher. Wait for the lease to expire. Completed Docker checks are reused and the timeline records recovery. A reserved check without a recorded outcome blocks safely. Preserve the old workspace for investigation. An invalid or missing artifact blocks review. Evidence reads expire after 24 hours and approvals expire after 15 minutes. Local artifacts, fixture copies and checkpoints remain on disk for manual retention management. Never delete active run directories.

The launcher enables a loopback-only browser session for the demo account. Other API identities require separately provisioned bearer tokens. All local users able to reach this listener can enter the demo. Never port-forward it, expose the Docker socket, share state files or deploy this profile publicly. Remote authentication, distributed checkpoint storage, automated artifact cleanup, and the separately deferred live GitHub acceptance are outside this demo.

## Verify

After installation and the Docker build, run the [standard suites](../CONTRIBUTING.md) and these service checks. Chrome must be installed for the Playwright run. The tests create unique PostgreSQL schemas and drop only those schemas on exit. The local browser demo does not need to be open.

```sh
python -c "from service.launch import configure; import unittest, sys; configure(); sys.exit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('tests/service')).wasSuccessful())"
python -m service.launch --test
```

The [integration tests](../tests/service/test_api.py) cover migration from existing identity rows, idempotency, isolation, event cursor replay, concurrent decisions, revocation, webhook authentication, rollback and worker recovery after a real Docker check. [Chrome tests](../dashboard/tests/dashboard.spec.ts) submit new work through the UI, reload a run, inspect checks, reject, search, check mobile width and complete a local approval through the real broker.
