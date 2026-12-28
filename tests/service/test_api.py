"""Integration contracts. Each test class owns a unique temporary PostgreSQL schema."""

import hmac
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from patchwork.workflow import orchestrate
from service import db
from service.api import app
from service.worker import claim, execute, options


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = "test_" + uuid.uuid4().hex
        cls.env = patch.dict(os.environ, PW_SCHEMA=cls.schema, PW_LOCAL_DEMO="0")
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)
        with db.connect() as con:
            con.execute("CREATE SCHEMA " + cls.schema)
        cls.addClassCleanup(cls.drop)
        db.migrate("001")
        with db.connect() as con:
            con.execute("INSERT INTO users(login,token_hash) VALUES ('prior','prior')")
        db.migrate()
        cls.a = db.seed("tester")
        cls.b = db.seed("neighbor")
        cls.client = TestClient(app)

    @classmethod
    def drop(cls):
        with db.connect() as con:
            con.execute("DROP SCHEMA " + cls.schema + " CASCADE")

    def setUp(self):
        self.headers = {"Authorization": "Bearer " + self.a}
        self.other = {"Authorization": "Bearer " + self.b}
        self.repo = self.client.get("/api/v1/repositories", headers=self.headers).json()[
            "items"
        ][0]
        self.body = {
            "repository_id": self.repo["id"],
            "base_ref": "main",
            "issue": "Repair the cart total",
        }

    def create(self):
        key = str(uuid.uuid4())
        self.headers["Idempotency-Key"] = key
        response = self.client.post("/api/v1/tasks", headers=self.headers, json=self.body)
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def test_upgrade_seed_and_authorization(self):
        with db.connect() as con:
            self.assertEqual(
                con.execute("SELECT login FROM users WHERE token_hash='prior'").fetchone()[
                    "login"
                ],
                "prior",
            )
        self.assertEqual(self.client.get("/api/v1/repositories").status_code, 401)
        task = self.create()
        root = "/api/v1/runs/" + task["run_id"]
        for path in (
            "/api/v1/tasks/" + task["task_id"],
            root + "/events",
            root + "/revisions/1",
        ):
            self.assertEqual(self.client.get(path, headers=self.other).status_code, 404)
        self.assertEqual(
            self.client.post(root + "/cancel", headers=self.other).status_code, 404
        )
        self.assertEqual(
            self.client.post(root + "/cancel", headers=self.headers).json()["status"],
            "CANCELLED",
        )
        execute(task["run_id"])
        self.assertEqual(
            self.client.get("/api/v1/tasks/" + task["task_id"], headers=self.headers).json()[
                "status"
            ],
            "CANCELLED",
        )

    def review(self):
        created = self.create()
        with db.connect() as con:
            r = db.lock(con, created["run_id"])
            db.artifact(
                con,
                r,
                {
                    "candidate": {"attempt": 1, "patch_sha256": "p", "diff": "test"},
                    "evidence_sha256": "e",
                    "baseline": [],
                    "attempts": [],
                    "review": {},
                },
            )
            r = db.transition(con, r, "VERIFYING", "verifying")
            db.transition(con, r, "WAITING_APPROVAL", "review.ready", attempt=1)
        return "/api/v1/runs/" + created["run_id"], {
            "revision": 1,
            "base_sha": r["base_sha"],
            "patch_digest": "p",
            "evidence_digest": "e",
            "decision": "reject",
        }

    def test_concurrent_decisions_and_stale_evidence(self):
        url, payload = self.review()

        def send(data):
            return self.client.post(url + "/decision", headers=self.headers, json=data)

        self.assertEqual(send(payload | {"evidence_digest": "wrong"}).status_code, 409)
        self.assertEqual(
            self.client.post(url + "/decision", headers=self.other, json=payload).status_code,
            404,
        )
        choices = [payload, payload | {"decision": "approve"}]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(send, choices))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        accepted = choices[next(i for i, r in enumerate(results) if r.status_code == 200)]
        self.assertEqual(send(accepted).status_code, 200)

    def test_reject_and_resume_sse(self):
        url, payload = self.review()
        result = self.client.post(url + "/decision", headers=self.headers, json=payload)
        self.assertEqual(result.json()["status"], "REJECTED")
        stream = self.client.get(url + "/events", headers=self.headers | {"Last-Event-ID": "1"})
        self.assertEqual(stream.status_code, 200)
        self.assertNotIn("id: 1", stream.text)
        self.assertEqual(stream.text.count("id: "), 3)
        self.assertIn("event: rejected", stream.text)
        self.assertEqual(
            self.client.get(url + "/events?after=8", headers=self.headers).status_code, 409
        )
        self.assertEqual(
            self.client.get(url + "/events?after=4", headers=self.headers).text, ""
        )

    def test_worker_loss_after_one_real_docker_check(self):
        from patchwork.contract import Blocked
        from service.worker import owned

        repos = self.client.get("/api/v1/repositories", headers=self.headers).json()["items"]
        self.body["repository_id"] = next(r["id"] for r in repos if r["fixture"] == "cart")
        run_id = self.create()["run_id"]
        old = claim(run_id)
        self.assertIsNone(claim(run_id))
        paused = orchestrate(**options(old), pause_after="baseline")
        self.assertEqual(paused["status"], "PAUSED")
        with db.connect() as con:
            con.execute(
                "UPDATE runs SET lease_until=now()-interval '1 second' WHERE id=%s", (run_id,)
            )
        execute(run_id)
        with db.connect() as con:
            with self.assertRaisesRegex(Blocked, "LEASE_LOST"):
                owned(con, old)
            r = db.lock(con, run_id)
            self.assertEqual(r["status"], "WAITING_APPROVAL")
            self.assertEqual(
                con.execute(
                    "SELECT count(*) AS n FROM invocations WHERE run_id=%s", (run_id,)
                ).fetchone()["n"],
                9,
            )
            self.assertEqual(
                con.execute(
                    "SELECT count(*) AS n FROM events WHERE run_id=%s", (run_id,)
                ).fetchone()["n"],
                r["version"],
            )
        path = "/api/v1/runs/" + run_id
        revision = self.client.get(path + "/revisions/2", headers=self.headers).json()
        data = {
            k: revision[k] for k in ("revision", "base_sha", "patch_digest", "evidence_digest")
        }
        response = self.client.post(
            path + "/decision", headers=self.headers, json=data | {"decision": "approve"}
        )
        self.assertEqual(response.status_code, 200)
        execute(run_id)
        execute(run_id)
        with db.connect() as con:
            self.assertEqual(db.lock(con, run_id)["status"], "SIMULATED")
            self.assertEqual(
                con.execute(
                    "SELECT count(*) AS n FROM publications WHERE run_id=%s", (run_id,)
                ).fetchone()["n"],
                1,
            )

    def test_rollback_and_revoked_access(self):
        rid = self.create()["run_id"]
        with self.assertRaises(RuntimeError), db.connect() as con:
            db.transition(con, db.lock(con, rid), "VERIFYING", "test", enqueue=True)
            raise RuntimeError()
        with db.connect() as con:
            row = db.lock(con, rid)
            self.assertEqual(row["status"], "QUEUED")
            self.assertEqual(
                con.execute(
                    "SELECT count(*) AS n FROM outbox WHERE run_id=%s", (rid,)
                ).fetchone()["n"],
                1,
            )
            con.execute(
                "DELETE FROM repository_access WHERE repository_id=%s", (row["repository_id"],)
            )
        try:
            self.assertEqual(
                self.client.get(
                    "/api/v1/runs/" + rid + "/events?once=true", headers=self.headers
                ).status_code,
                404,
            )
            self.assertIsNone(claim(rid))
        finally:
            with db.connect() as con:
                con.execute(
                    "INSERT INTO repository_access VALUES (%s,%s)",
                    (row["repository_id"], row["requester_id"]),
                )

    def test_signed_webhook_replay(self):
        url = "/api/v1/webhooks/github"
        headers = {"X-GitHub-Delivery": str(uuid.uuid4()), "X-GitHub-Event": "ping"}
        self.assertEqual(
            self.client.post(url, headers=headers, content=b"invalid").status_code, 403
        )
        with patch.dict(os.environ, PW_WEBHOOK_SECRET="local-test"):
            headers["X-Hub-Signature-256"] = (
                "sha256=" + hmac.digest(b"local-test", b"{}", "sha256").hex()
            )
            for expected in ("accepted", "duplicate"):
                self.assertEqual(
                    self.client.post(url, headers=headers, content=b"{}").json()["status"],
                    expected,
                )

    def test_idempotency(self):
        created = self.create()
        response = self.client.post("/api/v1/tasks", headers=self.headers, json=self.body)
        self.assertEqual(response.json(), created)
        self.assertEqual(
            self.client.post(
                "/api/v1/tasks", headers=self.headers, json=self.body | {"issue": "different"}
            ).status_code,
            409,
        )
