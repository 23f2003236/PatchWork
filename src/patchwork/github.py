"""Narrow GitHub.com App transport for an explicitly selected repository."""

import hashlib
import http.client
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import jwt

from .contract import Blocked, strict_json
from .proposal import allowed

LIMIT = 4 * 1024 * 1024


def request(method, path, token, payload=None, *, missing=False):
    """Single origin, no redirects, automatic retries, cookies or response-body logging."""
    connection = http.client.HTTPSConnection("api.github.com", timeout=15)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "PATCHWORK-publisher",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2026-03-10",
        "Content-Type": "application/json",
    }
    try:
        connection.request(
            method,
            path,
            body=json.dumps(payload).encode() if payload is not None else None,
            headers=headers,
        )
        response = connection.getresponse()
        if response.status == 404 and missing:
            return None
        if response.status not in (200, 201):
            raise Blocked(f"GITHUB_HTTP_{response.status}")
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise Blocked("GITHUB_RESPONSE_LIMIT")
        return strict_json(data.decode())
    except (OSError, http.client.HTTPException, ValueError):
        raise Blocked("GITHUB_UNAVAILABLE") from None
    finally:
        connection.close()


def sign(app_id, key):
    now = int(time.time())
    try:
        return jwt.encode(
            {"iat": now - 60, "exp": now + 480, "iss": str(app_id)}, key, algorithm="RS256"
        )
    except (jwt.PyJWTError, ValueError, TypeError):
        raise Blocked("INVALID_APP_KEY") from None


def oid(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise Blocked("INVALID_GIT_OBJECT")
    return value


def numeric(value):
    if type(value) is not int or value <= 0:
        raise Blocked("INVALID_GITHUB_ID")
    return value


def blob_id(data):
    # Git's blob framing permits comparison with tree entries without downloading source.
    return hashlib.sha1(
        f"blob {len(data)}\0".encode() + data, usedforsecurity=False
    ).hexdigest()


def validate_repo(name, base, prefix):
    if (
        not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", name
        )
        or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]{0,150}", base)
        or ".." in base
        or base.endswith((".", "/"))
        or "//" in base
        or "/." in base
        or (
            prefix
            and (
                not re.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+", prefix)
                or not allowed(prefix + "/module.py")
            )
        )
    ):
        raise Blocked("INVALID_GITHUB_TARGET")


def configured(name, base, prefix, root):
    validate_repo(name, base, prefix)
    env = os.environ
    try:
        if name != env["PATCHWORK_GITHUB_REPO"]:
            raise Blocked("REPOSITORY_NOT_ALLOWED")
        app_id = numeric(int(env["PATCHWORK_APP_ID"]))
        install_id = numeric(int(env["PATCHWORK_INSTALLATION_ID"]))
        user_token = env["PATCHWORK_USER_TOKEN"]
        key = Path(env["PATCHWORK_APP_KEY_FILE"])
        if (
            not key.is_absolute()
            or key.is_symlink()
            or not key.is_file()
            or key.resolve().is_relative_to(root.resolve())
            or key.stat().st_size > 32768
            or not re.fullmatch(r"[A-Za-z0-9_.-]{10,1024}", user_token)
        ):
            raise Blocked("INVALID_GITHUB_CONFIG")
        return GitHub(
            name,
            base,
            prefix,
            app_id,
            install_id,
            user_token,
            sign(app_id, key.read_bytes()),
            request,
        )
    except (KeyError, ValueError, OSError):
        raise Blocked("INVALID_GITHUB_CONFIG") from None


class GitHub:
    def __init__(
        self, name, base, prefix, app_id, installation_id, user_token, app_token, transport
    ):
        validate_repo(name, base, prefix)
        self.name = name
        self.base = base
        self.prefix = prefix + "/" if prefix else ""
        self.app_id = app_id
        self.installation_id = installation_id
        self.user_token = user_token
        self.app_token = app_token
        self.send = transport
        self.path = "/repos/" + name

    def api(self, path, payload=None, *, missing=False):
        return self.send(
            "GET" if payload is None else "POST",
            self.path + path,
            self.token,
            payload,
            missing=missing,
        )

    def inspect(self, files, write=False):
        actor = self.send("GET", "/user", self.user_token)
        login = actor["login"]
        if actor.get("type") != "User" or not re.fullmatch("[A-Za-z0-9-]{1,39}", login):
            raise Blocked("INVALID_ACTOR")
        actor_id = numeric(actor["id"])
        user_repo = self.send("GET", self.path, self.user_token)
        self.repo_id = numeric(user_repo["id"])
        if user_repo["full_name"] != self.name:
            raise Blocked("REPOSITORY_MISMATCH")
        installation = self.send("GET", self.path + "/installation", self.app_token)
        if (
            installation["id"] != self.installation_id
            or installation["app_id"] != self.app_id
            or installation["suspended_at"] is not None
            or installation["repository_selection"] != "selected"
        ):
            raise Blocked("INSTALLATION_DENIED")
        access = "write" if write else "read"
        permissions = {"contents": access, "pull_requests": access}
        grant = self.send(
            "POST",
            f"/app/installations/{self.installation_id}/access_tokens",
            self.app_token,
            {"repository_ids": [self.repo_id], "permissions": permissions},
        )
        expiry = datetime.fromisoformat(grant["expires_at"])
        if (
            expiry.tzinfo is None
            or expiry.timestamp() <= time.time() + 60
            or [r["id"] for r in grant["repositories"]] != [self.repo_id]
            or grant["permissions"] not in (permissions, {**permissions, "metadata": "read"})
            or not grant["token"]
        ):
            raise Blocked("GRANT_DENIED")
        self.token = grant["token"]
        repo = self.api("")
        if (
            repo["id"] != self.repo_id
            or repo["full_name"] != self.name
            or repo["archived"]
            or repo["disabled"]
        ):
            raise Blocked("REPOSITORY_MISMATCH")
        role = self.api(f"/collaborators/{login}/permission")
        if role["user"]["id"] != actor_id or role["role_name"] not in ("maintain", "admin"):
            raise Blocked("MAINTAINER_REQUIRED")
        self.base_sha = self.ref(self.base)
        if not self.base_sha:
            raise Blocked("BASE_NOT_FOUND")
        commit = self.api("/git/commits/" + self.base_sha)
        if commit["sha"] != self.base_sha:
            raise Blocked("STALE_BASE")
        tree = oid(commit["tree"]["sha"])
        listing = self.api("/git/trees/" + tree + "?recursive=1")
        if listing["truncated"] is not False or listing["sha"] != tree:
            raise Blocked("INCOMPLETE_TREE")
        expected = {self.prefix + p: blob_id(data) for p, data in files.items()}
        actual = {}
        self.modes = {}
        for item in listing["tree"]:
            path = item["path"]
            if path.startswith(self.prefix) and path.endswith(".py"):
                if (
                    item["type"] != "blob"
                    or item["mode"] not in ("100644", "100755")
                    or path in actual
                ):
                    raise Blocked("UNSUPPORTED_TREE")
                actual[path] = oid(item["sha"])
                self.modes[path] = item["mode"]
        if actual != expected:
            raise Blocked("SNAPSHOT_MISMATCH")
        return {
            "mode": "live",
            "repository": self.name,
            "repository_id": self.repo_id,
            "actor": login,
            "actor_id": actor_id,
            "app_id": self.app_id,
            "installation_id": self.installation_id,
            "base": self.base,
            "base_sha": self.base_sha,
            "tree": tree,
            "prefix": self.prefix,
            "default_branch": repo["default_branch"],
        }

    def ref(self, branch):
        data = self.api("/git/ref/heads/" + branch, missing=True)
        if data is None:
            return None
        if data["ref"] != "refs/heads/" + branch or data["object"]["type"] != "commit":
            raise Blocked("INVALID_REFERENCE")
        return oid(data["object"]["sha"])

    def commit(self, changes, target, revision):
        entries = []
        for path, data in sorted(changes.items()):
            full = self.prefix + path
            if not allowed(full) or full not in self.modes:
                raise Blocked("OUT_OF_SCOPE")
            entries.append(
                {
                    "path": full,
                    "mode": self.modes[full],
                    "type": "blob",
                    "content": data.decode(),
                }
            )
        tree = oid(
            self.api("/git/trees", {"base_tree": target["tree"], "tree": entries})["sha"]
        )
        result = self.api(
            "/git/commits",
            {
                "message": "PATCHWORK reviewed fix " + revision,
                "tree": tree,
                "parents": [target["base_sha"]],
            },
        )
        if result["tree"]["sha"] != tree or [p["sha"] for p in result["parents"]] != [
            target["base_sha"]
        ]:
            raise Blocked("COMMIT_MISMATCH")
        return oid(result["sha"])

    def branch(self, name, sha):
        self.api("/git/refs", {"ref": "refs/heads/" + name, "sha": sha})

    def find(self, branch, sha, revision):
        query = urlencode(
            {"head": self.name.split("/")[0] + ":" + branch, "state": "all", "per_page": 2}
        )
        rows = self.api("/pulls?" + query)
        if rows == []:
            return None
        if not sha or not isinstance(rows, list) or len(rows) != 1:
            raise Blocked("DRAFT_CONFLICT")
        pr = rows[0]
        number = numeric(pr["number"])
        url = f"https://github.com/{self.name}/pull/{number}"
        if (
            pr["state"] != "open"
            or pr["draft"] is not True
            or pr["html_url"] != url
            or not (pr["body"] or "").startswith(f"<!-- patchwork:{revision} -->")
            or any(
                pr[side]["repo"]["id"] != self.repo_id
                or pr[side]["ref"] != ref
                or pr[side]["sha"] != expected
                for side, ref, expected in (
                    ("base", self.base, self.base_sha),
                    ("head", branch, sha),
                )
            )
        ):
            raise Blocked("DRAFT_CONFLICT")
        return {"number": number, "url": url}

    def draft(self, branch, body):
        self.api(
            "/pulls",
            {
                "title": "PATCHWORK verified Python fix",
                "head": branch,
                "base": self.base,
                "body": body,
                "draft": True,
                "maintainer_can_modify": False,
            },
        )
