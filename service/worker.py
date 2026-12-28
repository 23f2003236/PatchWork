"""At-least-once dispatch, leased execution and offline-only draft recovery."""

import os
import time
from urllib.parse import quote
from uuid import UUID, uuid4

from celery import Celery
from redis import Redis

from patchwork.contract import Blocked
from patchwork.pilot import CASES
from patchwork.publication import publish
from patchwork.sandbox import DockerRunner
from patchwork.verification import fingerprint
from patchwork.workflow import orchestrate

from . import db

broker = "redis://:" + quote(os.environ["PW_REDIS_PASSWORD"], safe="") + "@127.0.0.1:56379/0"
app = Celery("patchwork", broker=broker)
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_transport_options={"visibility_timeout": 120, "socket_connect_timeout": 2},
    task_publish_retry=False,
    task_default_queue="patchwork-" + db.schema(),
)


def dispatch():
    """Retry lost deliveries even if the broker previously acknowledged the enqueue."""
    with db.connect() as con:
        rows = con.execute("""SELECT o.id,o.run_id FROM outbox o JOIN runs r ON r.id=o.run_id
            WHERE ((r.status IN ('QUEUED','APPROVED') AND
              (o.delivered_at IS NULL OR o.delivered_at<now()-interval '45 seconds'))
              OR (r.status IN ('VERIFYING','PUBLISHING') AND r.lease_until<now()
              AND (o.delivered_at IS NULL OR o.delivered_at<now()-interval '30 seconds')))
            AND o.kind=CASE WHEN r.status IN ('APPROVED','PUBLISHING') THEN 'approved' ELSE 'queued' END
            ORDER BY o.created_at LIMIT 10 FOR UPDATE OF o SKIP LOCKED""").fetchall()
        for item in rows:
            execute.delay(str(item["run_id"]))
            con.execute("UPDATE outbox SET delivered_at=now() WHERE id=%s", (item["id"],))


def claim(run_id):
    with db.connect() as con:
        r = db.lock(con, run_id)
        if not r or r["role"] != "maintainer" or r["status"] not in db.ACTIVE:
            return None
        owner = uuid4()
        if not con.execute(
            """UPDATE runs SET lease_owner=%s WHERE id=%s AND
           (lease_until IS NULL OR lease_until<now())""",
            (owner, run_id),
        ).rowcount:
            return None
        state = "PUBLISHING" if r["status"] in {"APPROVED", "PUBLISHING"} else "VERIFYING"
        row = db.transition(con, r, state, "recovered" if r["lease_owner"] else state.lower())
        return r | row


def owned(con, claim):
    run = db.lock(con, claim["id"])
    if (
        not run
        or run["lease_owner"] != claim["lease_owner"]
        or run["role"] != "maintainer"
        or not con.execute(
            "SELECT lease_until>clock_timestamp() AS valid FROM runs WHERE id=%s",
            (claim["id"],),
        ).fetchone()["valid"]
    ):
        raise Blocked("LEASE_LOST")
    return run


class Progress(DockerRunner):
    def __init__(self, job):
        super().__init__()
        self.job = job

    def check(self, check, files, expect=""):
        with db.connect() as con:
            run = owned(con, self.job)
            db.transition(con, run, "VERIFYING", "check.started", check=check)
        start = time.monotonic()
        result = super().check(check, files, expect)
        elapsed = int((time.monotonic() - start) * 1000)
        with db.connect() as con:
            run = owned(con, self.job)
            con.execute(
                """INSERT INTO invocations(run_id,stage,tool,latency_ms,outcome)
               VALUES(%s,'verification',%s,%s,%s)""",
                (run["id"], check, elapsed, result["outcome"]),
            )
            db.transition(
                con,
                run,
                "VERIFYING",
                "check.finished",
                check=check,
                outcome=result["outcome"],
                latency_ms=elapsed,
            )
        return result


def options(job):
    name = job["fixture"]
    folder = db.home() / "runs" / str(job["thread_id"])
    root = folder / "repo"
    root.mkdir(parents=True, exist_ok=True)
    files = db.fixture(name)
    if fingerprint(files) != job["base_sha"]:
        raise Blocked("STALE_BASE")
    for path, content in files.items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(content)
    if (
        fingerprint(
            {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.py")}
        )
        != job["base_sha"]
    ):
        raise Blocked("STALE_BASE")
    regression = folder / "regression.py"
    if name == "cart":
        examples = db.ROOT / "examples"
        test = (examples / "cart-regression.py").read_bytes()
        proposals = [(examples / "cart-first.json").read_text()]
        path, expected = "pricing.py", "quantity total"
    else:
        case = next(c for c in CASES if c.name == name)
        test = case.test([case.visible])
        proposals = [case.plan(expr) for expr in case.proposals]
        path, expected = case.path, "behavior"
    if not regression.exists():
        regression.write_bytes(test)
    if regression.read_bytes() != test:
        raise Blocked("STALE_REGRESSION")
    return {
        "root": root,
        "task": job["issue"],
        "paths": [path],
        "regression": regression,
        "expected": expected,
        "initial": proposals[0],
        "repairs": proposals[1:],
        "mypy": name == "cart",
        "runner": Progress(job),
        "run_id": str(job["thread_id"]),
        "state_dir": folder / "state",
    }


def verify_job(job, opts):
    try:
        report = orchestrate(**opts)
    except Blocked as exc:
        if str(exc) != "RUN_EXISTS":
            raise
        report = orchestrate(**opts, resume=True)
    if report["verified"]:
        preview = publish(**opts, action="preview")
        if preview["evidence_sha256"] != report["evidence_sha256"]:
            raise Blocked("STALE_REVISION")
    with db.connect() as con:
        run = owned(con, job)
        if report.get("candidate"):
            db.artifact(con, run, report)
        status = report["status"]
        db.transition(
            con,
            run,
            status,
            "review.ready" if report["verified"] else "blocked",
            attempt=len(report["attempts"]),
            stop=report.get("reason"),
        )


def draft_job(job, opts):
    with db.connect() as con:
        run = owned(con, job)
        row, report = db.revision(con, job["id"], job["attempt"])
        approval = con.execute(
            """SELECT * FROM approvals WHERE revision_id=%s AND user_id=%s
          AND decision='approve' AND decided_at>now()-interval '15 minutes'""",
            (row["id"], run["requester_id"]),
        ).fetchone()
        if (
            not approval
            or approval["base_sha"] != run["base_sha"]
            or any(row[k] != approval[k] for k in ("patch_digest", "evidence_digest"))
        ):
            raise Blocked("INVALID_APPROVAL")
        preview = publish(**opts, action="preview")
        if (
            preview["evidence_sha256"] != row["evidence_digest"]
            or preview["patch_sha256"] != row["patch_digest"]
            or report["snapshot_sha256"] != run["base_sha"]
        ):
            raise Blocked("STALE_REVISION")
        con.execute(
            """INSERT INTO publications(revision_id,run_id,repository_id,branch,state)
          VALUES (%s,%s,%s,%s,'PENDING') ON CONFLICT(revision_id) DO NOTHING""",
            (row["id"], job["id"], job["repository_id"], preview["branch"]),
        )
    # This service never constructs a live adapter. Reuse the Phase 5 journal on redelivery.
    if preview["status"] == "WAITING_APPROVAL":
        publish(**opts, action="approve", revision=preview["revision"])
    result = publish(**opts, action="publish", revision=preview["revision"])
    if result["status"] != "SIMULATED":
        raise Blocked("SIMULATION_REQUIRED")
    with db.connect() as con:
        run = owned(con, job)
        con.execute(
            """UPDATE publications SET commit_sha=%s,url=%s,state='SIMULATED'
                       WHERE run_id=%s""",
            (result["commit"], result["url"], run["id"]),
        )
        db.transition(con, run, "SIMULATED", "draft.simulated")


@app.task(name="patchwork.execute")
def execute(run_id):
    job = claim(UUID(str(run_id)))
    if not job:
        return
    try:
        opts = options(job)
        if job["status"] == "VERIFYING":
            verify_job(job, opts)
        else:
            draft_job(job, opts)
        return
    except Blocked as exc:
        if str(exc) in {"LEASE_LOST", "RUN_BUSY"}:
            return
        status, reason = "BLOCKED", str(exc)
    except Exception:  # noqa: BLE001 - preserve the stop without exposing fixture data
        status, reason = "FAILED", "WORKER_ERROR"
    with db.connect() as con:
        run = db.lock(con, job["id"])
        if run and run["lease_owner"] == job["lease_owner"]:
            db.transition(con, run, status, "stopped", stop=reason)


def broker_available():
    return Redis.from_url(broker, socket_timeout=1, socket_connect_timeout=1).ping()
