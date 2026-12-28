"""One immutable decision and a crash-recoverable draft per reviewed local run."""

import json
import time

from .contract import Blocked, digest
from .review import review
from .verification import fingerprint
from .workflow import execution, identity

APPROVAL_SECONDS = 900
REVIEW_SECONDS = 86400


def require_fresh(record):
    now = int(time.time())
    if not 0 <= now - record["reviewed_at"] < REVIEW_SECONDS:
        raise Blocked("REVIEW_EXPIRED")
    if "decided_at" in record and not 0 <= now - record["decided_at"] < APPROVAL_SECONDS:
        raise Blocked("APPROVAL_EXPIRED")


class Offline:
    """A deterministic repository simulator. It retains only the ref and draft number."""

    def __init__(self, conn):
        self.conn = conn
        conn.execute(
            "CREATE TABLE IF NOT EXISTS demo (branch TEXT PRIMARY KEY, sha TEXT, number INTEGER)"
        )

    def inspect(self, files, write=False):
        sha = fingerprint(files)[:40]
        self.base = sha
        return {
            "mode": "offline",
            "repository": "demo/fixture",
            "repository_id": 1,
            "installation_id": 1,
            "actor": "local-demo",
            "actor_id": 1,
            "base": "main",
            "base_sha": sha,
            "tree": sha,
            "prefix": "",
            "default_branch": "main",
        }

    def ref(self, branch):
        if branch == "main":
            return self.base
        row = self.conn.execute("SELECT sha FROM demo WHERE branch=?", (branch,)).fetchone()
        return row[0] if row else None

    def commit(self, changes, target, revision):
        return identity([revision, fingerprint(changes)])[:40]

    def branch(self, name, sha):
        with self.conn:
            self.conn.execute("INSERT INTO demo VALUES(?,?,NULL)", (name, sha))

    def find(self, branch, sha, revision):
        row = self.conn.execute(
            "SELECT number FROM demo WHERE branch=? AND sha=?", (branch, sha)
        ).fetchone()
        if row and row[0]:
            return {"number": row[0], "url": "offline://demo/fixture/pull/1"}
        return None

    def draft(self, branch, body):
        with self.conn:
            self.conn.execute("UPDATE demo SET number=1 WHERE branch=?", (branch,))


def checked_changes(report, session):
    if report["status"] != "WAITING_APPROVAL" or not report["verified"]:
        raise Blocked("WORKFLOW_INCOMPLETE")
    attempts = report["attempts"]
    attempt = attempts[-1]
    plan, patch, patched = session.candidate(attempts, len(attempts))
    assessment = review(
        session.root,
        session.files,
        session.excerpts,
        plan,
        patch,
        session.checks,
        report["baseline"],
        attempt,
    )
    if (
        not assessment["passed"]
        or assessment != attempt.get("review")
        or assessment != report["review"]
        or report["candidate"]["diff"] != patch["diff"]
        or report["candidate"]["patch_sha256"] != assessment["patch_sha256"]
        or attempt["number"] != len(attempts)
        or not 1 <= len(attempts) <= 3
        or report["evidence_sha256"]
        != identity({k: v for k, v in report.items() if k != "evidence_sha256"})
    ):
        raise Blocked("INVALID_REVIEW")
    return {e.path: patched[e.path] for e in plan.edits}


def draft_body(report, revision):
    checks = ", ".join(c["check"] for c in report["attempts"][-1]["checks"])
    return (
        f"<!-- patchwork:{revision} -->\n"
        "## Verification\n\n"
        f"- Base regression reproduced at `{report['snapshot_sha256']}`\n"
        f"- Attempt {len(report['attempts'])} passed {checks} and static review\n"
        f"- Patch SHA-256 `{report['candidate']['patch_sha256']}`\n"
        f"- Evidence SHA-256 `{report['evidence_sha256']}`\n\n"
        "The external regression was checked in Docker and is excluded from this diff. "
        "Please review the behavior and CI before merging."
    )


def deliver(remote, record, save, changes, body):
    target = record["target"]
    branch = record["branch"]
    revision = record["revision"]

    def check_base():
        if remote.ref(target["base"]) != target["base_sha"]:
            raise Blocked("STALE_BASE")

    if record["status"] == "APPROVED":
        if remote.ref(branch) or remote.find(branch, None, revision):
            raise Blocked("BRANCH_CONFLICT")
        check_base()
        require_fresh(record)
        save(status="CREATING_COMMIT")
        sha = remote.commit(changes, target, revision)
        save(status="COMMIT_READY", commit=sha)
    if record["status"] == "CREATING_COMMIT":
        raise Blocked("UNCERTAIN_COMMIT")
    sha = record["commit"]
    if record["status"] == "COMMIT_READY":
        if remote.ref(branch):
            raise Blocked("BRANCH_CONFLICT")
        check_base()
        require_fresh(record)
        save(status="BRANCH_PENDING")
        remote.branch(branch, sha)
    head = remote.ref(branch)
    if head is None:
        raise Blocked("UNCERTAIN_BRANCH")
    if head != sha:
        raise Blocked("BRANCH_CONFLICT")
    found = remote.find(branch, sha, revision)
    if record["status"] == "BRANCH_PENDING":
        if found:
            raise Blocked("DRAFT_CONFLICT")
        check_base()
        if remote.ref(branch) != sha:
            raise Blocked("BRANCH_CONFLICT")
        require_fresh(record)
        save(status="DRAFT_PENDING")
        remote.draft(branch, body)
        found = remote.find(branch, sha, revision)
    if not found:
        raise Blocked("UNCERTAIN_DRAFT")
    check_base()
    if remote.ref(branch) != sha:
        raise Blocked("BRANCH_CONFLICT")
    status = "SIMULATED" if target["mode"] == "offline" else "COMPLETED"
    save(status=status, number=found["number"], url=found["url"])


def publish(*args, action, revision=None, remote=None, **options):
    """Keep the graph's exclusive run lease from reconstruction through reconciliation."""
    with execution(*args, resume=True, completed_only=True, **options) as (
        report,
        session,
        conn,
    ):
        changes = checked_changes(report, session)
        if remote is None:
            remote = Offline(conn)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS publication (id INTEGER PRIMARY KEY CHECK(id=1), record TEXT NOT NULL)"
        )
        row = conn.execute("SELECT record FROM publication WHERE id=1").fetchone()
        record = json.loads(row[0]) if row else {}
        now = int(time.time())

        def save(**updates):
            record.update(updates)
            with conn:
                conn.execute(
                    "INSERT OR REPLACE INTO publication VALUES(1,?)",
                    (json.dumps(record, sort_keys=True),),
                )

        if action != "preview" and (not revision or revision != record.get("revision")):
            raise Blocked("STALE_REVISION")
        target = remote.inspect(session.files)
        binding = {
            "run_id": report["run_id"],
            "reviewed_at": conn.execute(
                "SELECT recorded_at FROM receipt WHERE id=1"
            ).fetchone()[0],
            "target": target,
            "attempt": len(report["attempts"]),
            "patch_sha256": report["candidate"]["patch_sha256"],
            "evidence_sha256": report["evidence_sha256"],
            "files": {target["prefix"] + p: digest(data) for p, data in changes.items()},
        }
        key = identity(binding)
        branch = "patchwork/" + key[:32]
        if branch in {target["base"], target["default_branch"]}:
            raise Blocked("PROTECTED_BRANCH")
        if record and (
            record["revision"] != key
            or record["branch"] != branch
            or any(record[k] != v for k, v in binding.items())
        ):
            raise Blocked("STALE_REVISION")
        if not record:
            save(
                **binding,
                revision=key,
                branch=branch,
                status="WAITING_APPROVAL",
                created_at=now,
            )
        status = record["status"]
        if action == "preview":
            return {
                **record,
                "diff": report["candidate"]["diff"],
                "checks": report["attempts"][-1]["checks"],
                "baseline": report["baseline"],
                "review": report["review"],
                "body": draft_body(report, key),
            }
        if action in {"approve", "reject", "cancel"}:
            decision = {"approve": "APPROVED", "reject": "REJECTED", "cancel": "CANCELLED"}[
                action
            ]
            if status == decision:
                return record
            if action == "cancel" and status in {"WAITING_APPROVAL", "APPROVED"}:
                save(status=decision, cancelled_at=now)
            elif status == "WAITING_APPROVAL":
                if action == "approve":
                    require_fresh(record)
                save(status=decision, decision=action, decided_at=int(time.time()))
            else:
                raise Blocked("DECISION_CONFLICT")
        elif action == "publish":
            if status in {"SIMULATED", "COMPLETED"}:
                return record
            if record.get("decision") != "approve" or status not in {
                "APPROVED",
                "CREATING_COMMIT",
                "COMMIT_READY",
                "BRANCH_PENDING",
                "DRAFT_PENDING",
            }:
                raise Blocked("APPROVAL_REQUIRED")
            if status in {"APPROVED", "COMMIT_READY", "BRANCH_PENDING"}:
                require_fresh(record)
                if remote.inspect(session.files, write=True) != target:
                    raise Blocked("GRANT_CHANGED")
            deliver(remote, record, save, changes, draft_body(report, key))
        else:
            raise Blocked("INVALID_ACTION")
        return record
