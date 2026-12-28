"""Exercise the GitHub boundary with an in-memory HTTP transport and throwaway signing key."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from test_publication import DEMO, Checks

from patchwork.contract import Blocked
from patchwork.github import GitHub, blob_id, configured, request, sign, validate_repo
from patchwork.publication import publish
from patchwork.workflow import orchestrate


class Transport:
    def __init__(self):
        self.log = []
        self.base = "a" * 40
        self.branch = None
        self.head = None
        self.pulls = []
        self.repo = {
            "id": 44,
            "full_name": "demo/cart",
            "default_branch": "main",
            "archived": False,
            "disabled": False,
        }
        self.install = {
            "id": 91,
            "app_id": 81,
            "suspended_at": None,
            "repository_selection": "selected",
        }
        self.role = "maintain"
        self.scope = [{"id": 44}]
        self.tree = [
            {
                "path": "src/" + file.relative_to(DEMO / "cart").as_posix(),
                "mode": "100644",
                "type": "blob",
                "sha": blob_id(file.read_bytes()),
            }
            for file in (DEMO / "cart").rglob("*.py")
        ]
        self.clock = "2099-01-01T00:00:00Z"

    def __call__(self, method, path, token, payload=None, *, missing=False):
        self.log.append((method, path, token, payload))
        if path == "/user" and token == "actor":
            return {"id": 24, "login": "developer", "type": "User"}
        if path == "/repos/demo/cart/installation" and token == "app":
            return self.install
        if path == "/app/installations/91/access_tokens" and token == "app":
            return {
                "token": payload["permissions"]["contents"],
                "expires_at": self.clock,
                "repositories": self.scope,
                "permissions": payload["permissions"],
            }
        if path == "/repos/demo/cart":
            return self.repo
        if not path.startswith("/repos/demo/cart/") or token not in {"read", "write"}:
            raise AssertionError("unexpected origin or credential")
        if method == "POST" and token != "write":
            raise AssertionError("write requires scoped token")
        suffix = path.removeprefix("/repos/demo/cart")
        if suffix == "/collaborators/developer/permission":
            return {"role_name": self.role, "user": {"id": 24}}
        if suffix.startswith("/git/ref/heads/"):
            ref = suffix.removeprefix("/git/ref/heads/")
            sha = self.base if ref == "main" else self.head
            if not sha and missing:
                return None
            return {"ref": "refs/heads/" + ref, "object": {"type": "commit", "sha": sha}}
        if suffix == "/git/commits/" + self.base:
            return {"sha": self.base, "tree": {"sha": "b" * 40}}
        if suffix == "/git/trees/" + "b" * 40 + "?recursive=1":
            return {"sha": "b" * 40, "truncated": False, "tree": self.tree}
        if suffix.startswith("/pulls?"):
            return self.pulls
        if suffix == "/git/trees":
            return {"sha": "c" * 40}
        if suffix == "/git/commits":
            return {"sha": "d" * 40, "tree": {"sha": "c" * 40}, "parents": [{"sha": self.base}]}
        if suffix == "/git/refs":
            self.head = payload["sha"]
            self.branch = payload["ref"].removeprefix("refs/heads/")
            return {}
        if suffix == "/pulls":
            result = {
                "number": 42,
                "html_url": "https://github.com/demo/cart/pull/42",
                "draft": payload["draft"],
                "state": "open",
                "body": payload["body"],
                "head": {"repo": self.repo, "ref": payload["head"], "sha": self.head},
                "base": {"repo": self.repo, "ref": payload["base"], "sha": self.base},
            }
            self.pulls.append(result)
            return result
        raise AssertionError("unrecognized endpoint")


class AppTests(unittest.TestCase):
    def setUp(self):
        self.transport = Transport()
        self.remote = GitHub("demo/cart", "main", "src", 81, 91, "actor", "app", self.transport)
        self.files = {
            file.relative_to(DEMO / "cart").as_posix(): file.read_bytes()
            for file in (DEMO / "cart").rglob("*.py")
        }

    def test_complete_transport_with_real_checkpoint_and_no_live_network(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        options = {
            "root": DEMO / "cart",
            "task": "Fix item total",
            "paths": ["pricing.py"],
            "regression": DEMO / "cart-regression.py",
            "expected": "quantity total",
            "initial": (DEMO / "cart-first.json").read_text(),
            "repairs": [],
            "mypy": False,
            "run_id": "test",
            "state_dir": folder,
            "runner": Checks(),
        }
        report = orchestrate(**options)
        preview = publish(**options, remote=self.remote, action="preview")
        options.update(remote=self.remote, revision=preview["revision"])
        publish(**options, action="approve")
        self.assertFalse(any(t == "write" for _, _, t, _ in self.transport.log))
        self.transport.role = "read"
        with self.assertRaisesRegex(Blocked, "MAINTAINER_REQUIRED"):
            publish(**options, action="publish")
        self.transport.role = "admin"
        result = publish(**options, action="publish")
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result, publish(**options, action="publish"))
        writes = [
            (p, body)
            for method, p, t, body in self.transport.log
            if method == "POST" and t == "write"
        ]
        self.assertEqual(
            [p.split("/")[-1] for p, _ in writes], ["trees", "commits", "refs", "pulls"]
        )
        self.assertEqual([i["path"] for i in writes[0][1]["tree"]], ["src/pricing.py"])
        self.assertIn("unit_price * quantity", writes[0][1]["tree"][0]["content"])
        self.assertEqual(writes[1][1]["parents"], [self.transport.base])
        self.assertTrue(writes[2][1]["ref"].startswith("refs/heads/patchwork/"))
        self.assertTrue(writes[3][1]["draft"])
        self.assertIn(report["evidence_sha256"], writes[3][1]["body"])
        self.assertNotIn("unit_price", writes[3][1]["body"])
        grants = [
            body for _, path, _, body in self.transport.log if path.endswith("/access_tokens")
        ]
        self.assertTrue(all(g["repository_ids"] == [44] for g in grants))
        self.assertEqual(sum(g["permissions"]["contents"] == "write" for g in grants), 1)
        for key, value in (
            ("draft", False),
            ("state", "closed"),
            ("body", "another PR"),
            ("html_url", "https://invalid.example/"),
            ("head", {"repo": {"id": 55}}),
        ):
            with (
                patch.dict(self.transport.pulls[0], {key: value}),
                self.assertRaisesRegex(Blocked, "DRAFT_CONFLICT"),
            ):
                self.remote.find(result["branch"], result["commit"], result["revision"])

    def test_invalid_permissions_snapshot_and_token(self):
        for value in ({"suspended_at": "today"}, {"id": 90}, {"repository_selection": "all"}):
            with (
                patch.dict(self.transport.install, value),
                self.assertRaisesRegex(Blocked, "INSTALLATION_DENIED"),
            ):
                self.remote.inspect(self.files)
        with (
            patch.object(self.transport, "role", "write"),
            self.assertRaisesRegex(Blocked, "MAINTAINER_REQUIRED"),
        ):
            self.remote.inspect(self.files)
        for name, value in (
            ("clock", "2000-01-01T00:00:00Z"),
            ("scope", [{"id": 44}, {"id": 45}]),
        ):
            with (
                patch.object(self.transport, name, value),
                self.assertRaisesRegex(Blocked, "GRANT_DENIED"),
            ):
                self.remote.inspect(self.files)
        with self.assertRaisesRegex(Blocked, "SNAPSHOT_MISMATCH"):
            self.remote.inspect(self.files | {"pricing.py": b"changed"})
        with (
            patch.dict(self.transport.tree[0], mode="120000"),
            self.assertRaisesRegex(Blocked, "UNSUPPORTED_TREE"),
        ):
            self.remote.inspect(self.files)

    def test_bad_targets_and_missing_settings(self):
        for target in (
            ("a/b/c", "main", ""),
            ("dev/repo", "../main", ""),
            ("a/b", "main", "../src"),
            ("dev/r", "main", ".github/workflows"),
            ("a/b", "main", "tests"),
        ):
            with self.assertRaises(Blocked):
                validate_repo(*target)
        with (
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(Blocked, "INVALID_GITHUB_CONFIG"),
        ):
            configured("demo/cart", "main", "", DEMO)

    def test_app_assertion_uses_ephemeral_key(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        claims = jwt.decode(sign(81, pem), key.public_key(), algorithms=["RS256"], issuer="81")
        self.assertEqual(claims["exp"] - claims["iat"], 540)
        with self.assertRaisesRegex(Blocked, "INVALID_APP_KEY"):
            sign(81, b"bad key")

    @patch("patchwork.github.http.client.HTTPSConnection")
    def test_http_error_redacts_and_does_not_follow_redirects(self, client):
        connection = client.return_value
        response = connection.getresponse.return_value
        response.status = 302
        response.read.return_value = b"private response"
        with self.assertRaisesRegex(Blocked, "^GITHUB_HTTP_302$"):
            request("GET", "/user", "secret")
        client.assert_called_once_with("api.github.com", timeout=15)
        connection.request.assert_called_once()
        response.status = 200
        response.read.return_value = json.dumps({"id": 12}).encode()
        self.assertEqual(request("GET", "/user", "secret"), {"id": 12})
