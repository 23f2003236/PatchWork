"""A real local graph and a fake repository. These tests never contact GitHub."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.publication import publish
from patchwork.workflow import orchestrate

DEMO = Path(__file__).resolve().parents[2] / "examples"


class Checks:
    image = "pinned"

    def resolve_image(self):
        return self.image

    def check(self, name, files, expected):
        outcome = (
            "EXPECTED_FAILURE"
            if name == "regression" and b" * " not in files["pricing.py"]
            else "PASS"
        )
        return {"check": name, "outcome": outcome, "suite": name, "count": 1}


class Repository:
    def __init__(self):
        self.target = {
            "mode": "offline",
            "repository": "demo/cart",
            "repository_id": 1,
            "actor_id": 2,
            "actor": "tester",
            "installation_id": 3,
            "base": "main",
            "base_sha": "a" * 40,
            "prefix": "",
            "default_branch": "main",
            "tree": "b" * 40,
        }
        self.writes = []
        self.head = None
        self.pr = None

    def inspect(self, files, write=False):
        return self.target.copy()

    def ref(self, branch):
        return self.target["base_sha"] if branch == "main" else self.head

    def commit(self, changes, target, revision):
        self.writes.append("commit")
        self.changes = changes
        return "c" * 40

    def branch(self, name, sha):
        self.writes.append("branch")
        self.head = sha

    def find(self, branch, sha, revision):
        return self.pr

    def draft(self, branch, body):
        self.writes.append("draft")
        self.pr = {"number": 1, "url": "offline://demo/cart/pull/1"}


class PublicationTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.options = {
            "root": DEMO / "cart",
            "task": "Fix item total",
            "paths": ["pricing.py"],
            "regression": DEMO / "cart-regression.py",
            "expected": "quantity total",
            "initial": (DEMO / "cart-first.json").read_text(),
            "repairs": [],
            "mypy": False,
            "run_id": "release",
            "state_dir": folder,
            "runner": Checks(),
        }
        self.remote = Repository()
        self.report = orchestrate(**self.options)
        self.preview = self.act("preview")
        self.revision = self.preview["revision"]

    def act(self, action):
        return publish(
            **self.options,
            action=action,
            revision=getattr(self, "revision", None),
            remote=self.remote,
        )

    def test_explicit_approval_draft_and_replay(self):
        with self.assertRaisesRegex(Blocked, "APPROVAL_REQUIRED"):
            self.act("publish")
        self.assertEqual(self.act("approve")["status"], "APPROVED")
        self.assertEqual(self.act("approve")["status"], "APPROVED")
        self.assertFalse(self.remote.writes)
        result = self.act("publish")
        self.assertEqual(result["status"], "SIMULATED")
        self.assertEqual(result, self.act("publish"))
        self.assertEqual(list(self.remote.changes), ["pricing.py"])
        self.assertIn(b"unit_price * quantity", self.remote.changes["pricing.py"])
        self.assertEqual(self.remote.writes, ["commit", "branch", "draft"])

    def test_actor_repo_installation_and_base_are_bound(self):
        self.act("approve")
        for key, value in (
            ("actor_id", 9),
            ("repository_id", 99),
            ("installation_id", 7),
            ("base_sha", "1" * 40),
            ("prefix", "src/"),
            ("mode", "live"),
        ):
            with patch.dict(self.remote.target, {key: value}), self.assertRaises(Blocked):
                self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_wrong_digest_or_changed_input(self):
        self.revision = "0" * 64
        with self.assertRaises(Blocked):
            self.act("approve")
        self.options["initial"] += " "
        with self.assertRaisesRegex(Blocked, "INPUT_CHANGED"):
            self.act("approve")
        self.assertFalse(self.remote.writes)

    def test_reject_is_final(self):
        self.assertEqual(self.act("reject")["status"], "REJECTED")
        for action in ("approve", "publish"):
            with self.assertRaises(Blocked):
                self.act(action)
        self.assertFalse(self.remote.writes)

    def test_cancel_can_stop_approved_publication(self):
        self.act("approve")
        self.assertEqual(self.act("cancel")["status"], "CANCELLED")
        with self.assertRaises(Blocked):
            self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_lost_draft_response_reconciles(self):
        self.act("approve")
        original = self.remote.draft

        def lost(*args):
            original(*args)
            raise Blocked("GITHUB_UNAVAILABLE")

        with patch.object(self.remote, "draft", lost), self.assertRaises(Blocked):
            self.act("publish")
        self.assertEqual(self.act("publish")["number"], 1)
        self.assertEqual(self.remote.writes, ["commit", "branch", "draft"])

    def test_uncertain_write_does_not_create_a_second_draft(self):
        self.act("approve")
        with (
            patch.object(self.remote, "draft", side_effect=Blocked("LOST")),
            self.assertRaises(Blocked),
        ):
            self.act("publish")
        with self.assertRaisesRegex(Blocked, "UNCERTAIN_DRAFT"):
            self.act("publish")
        self.assertEqual(self.remote.writes, ["commit", "branch"])

    def test_collision_prevents_all_writes(self):
        self.act("approve")
        self.remote.head = "d" * 40
        with self.assertRaises(Blocked):
            self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_paused_run_cannot_be_published_or_resumed_by_preview(self):
        self.options["run_id"] = "incomplete"
        orchestrate(**self.options, pause_after="baseline")
        with (
            patch.object(Checks, "check", side_effect=AssertionError("unexpected check")),
            self.assertRaisesRegex(Blocked, "WORKFLOW_INCOMPLETE"),
        ):
            self.act("preview")

    def test_expired_approval_cannot_be_renewed_by_replay(self):
        decision = self.act("approve")
        with patch(
            "patchwork.publication.time.time", return_value=decision["decided_at"] + 901
        ):
            self.assertEqual(self.act("approve"), decision)
            with self.assertRaisesRegex(Blocked, "APPROVAL_EXPIRED"):
                self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_old_review_cannot_be_approved(self):
        with (
            patch(
                "patchwork.publication.time.time",
                return_value=self.preview["reviewed_at"] + 86401,
            ),
            self.assertRaisesRegex(Blocked, "REVIEW_EXPIRED"),
        ):
            self.act("approve")
        self.assertFalse(self.remote.writes)

    def test_recheck_after_read_preflight(self):
        self.act("approve")
        read = self.remote.inspect

        def revoked(files, write=False):
            if write:
                raise Blocked("GRANT_DENIED")
            return read(files)

        with (
            patch.object(self.remote, "inspect", revoked),
            self.assertRaisesRegex(Blocked, "GRANT_DENIED"),
        ):
            self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_lost_branch_reply_and_moved_head(self):
        self.act("approve")
        original = self.remote.branch

        def lost(*args):
            original(*args)
            raise Blocked("LOST")

        with patch.object(self.remote, "branch", lost), self.assertRaises(Blocked):
            self.act("publish")
        with (
            patch.object(self.remote, "head", "d" * 40),
            self.assertRaisesRegex(Blocked, "BRANCH_CONFLICT"),
        ):
            self.act("publish")
        self.assertEqual(self.act("publish")["status"], "SIMULATED")
        self.assertEqual(self.remote.writes, ["commit", "branch", "draft"])

    def test_uncertain_commit_stops_before_branch(self):
        self.act("approve")
        with (
            patch.object(self.remote, "commit", side_effect=Blocked("LOST")),
            self.assertRaises(Blocked),
        ):
            self.act("publish")
        with self.assertRaisesRegex(Blocked, "UNCERTAIN_COMMIT"):
            self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_base_moves_after_inspection(self):
        self.act("approve")
        with (
            patch.object(self.remote, "ref", side_effect=[None, "e" * 40]),
            self.assertRaisesRegex(Blocked, "STALE_BASE"),
        ):
            self.act("publish")
        self.assertFalse(self.remote.writes)

    def test_changed_evidence_is_rejected_after_approval(self):
        self.act("approve")
        from patchwork.verification import Verification

        original = Verification.report

        def corrupt(session, state):
            result = original(session, state)
            result["candidate"]["diff"] = "replacement"
            return result

        with (
            patch.object(Verification, "report", corrupt),
            self.assertRaisesRegex(Blocked, "INVALID_REVIEW"),
        ):
            self.act("publish")
        self.assertFalse(self.remote.writes)
