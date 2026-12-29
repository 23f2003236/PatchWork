"""Owner-operated GitHub App registration and revision-bound cart demo on Windows."""

import argparse
import base64
import hashlib
import html
import http.client
import json
import os
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from patchwork.contract import Blocked
from patchwork.github import GitHub, request, sign
from patchwork.publication import publish
from patchwork.sandbox import DockerRunner
from patchwork.workflow import orchestrate

ROOT = Path(__file__).resolve().parents[1]
REPO = "23f2003236/PatchWork"
BASE = "phase-7/evaluate"
HOST = "127.0.0.1:8787"
URL = "http://" + HOST
PERMISSIONS = {"contents": "write", "pull_requests": "write"}


def manifest():
    return {
        "name": "Patchwork-Cart-" + secrets.token_hex(4),
        "description": "Single-repository reviewed cart patch demo.",
        "url": "https://github.com/" + REPO,
        "redirect_url": URL + "/registered",
        "callback_urls": [URL + "/authorized"],
        "setup_url": URL + "/installed",
        "public": False,
        "hook_attributes": {"active": False, "url": "https://example.invalid/disabled"},
        "default_permissions": PERMISSIONS,
        "default_events": [],
    }


def vault():
    return Path(os.environ["LOCALAPPDATA"]) / "Patchwork" / "cart-app.dpapi"


def save(data):
    import win32crypt

    path = vault()
    path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = win32crypt.CryptProtectData(
        json.dumps(data).encode(), "Patchwork cart", None, None, None, 1
    )
    tmp = path.with_suffix(".tmp-" + secrets.token_hex(6))
    tmp.write_bytes(encrypted)
    tmp.replace(path)


def read():
    import win32crypt

    return json.loads(
        win32crypt.CryptUnprotectData(vault().read_bytes(), None, None, None, 1)[1]
    )


def exchange(host, path, payload):
    connection = http.client.HTTPSConnection(host, timeout=20)
    try:
        connection.request(
            "POST",
            path,
            body=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Patchwork-local-setup",
            },
        )
        reply = connection.getresponse()
        if reply.status not in (200, 201):
            raise Blocked("EXCHANGE_FAILED")
        return json.loads(reply.read(131072))
    finally:
        connection.close()


def authorize_url(client, state, verifier):
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return "https://github.com/login/oauth/authorize?" + urlencode(
        {
            "client_id": client,
            "redirect_uri": URL + "/authorized",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )


def callback(query, expected):
    code = query.get("code", [""])[0]
    if query.get("state") != [expected] or not re.fullmatch("[a-zA-Z0-9_-]{8,512}", code):
        raise Blocked("INVALID_CALLBACK")
    return code


class Setup(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, content):
        data = (
            "<!doctype html><meta charset=utf-8><title>Patchwork · GitHub App</title>"
            "<style>body{margin:10vh auto;width:min(85%,620px);background:#0e1317;color:#ecf1f4;font:17px/1.65 system-ui}"
            "a,button{background:#78e7c1;color:#10241f;font:600 16px system-ui;border:0;border-radius:8px;padding:12px 18px;text-decoration:none;display:inline-block}small{color:#78e7c1}h1{line-height:1.2}</style>"
            "<small>PATCHWORK &nbsp; / &nbsp; PRIVATE APP</small><h1>Connect your cart demo</h1>"
            "<p>23f2003236/PatchWork · phase-7/evaluate · examples/cart</p>"
            + content
            + "<p>Credentials stay encrypted for your Windows account. This page cannot publish or merge.</p>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action https://github.com; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            self.send_error(403)
            return
        try:
            self.handle_setup()
        except Exception:  # noqa: BLE001 - never return a callback URL or secret
            self.page(
                '<p>Setup incomplete. Verify the owner and selected repository, then return to the start page.</p><a href="/">Resume setup</a>'
            )

    def handle_setup(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        server = self.server
        if url.path == "/registered" and not vault().exists():
            code = callback(query, server.registration)
            server.registration = secrets.token_urlsafe(32)
            app = exchange("api.github.com", f"/app-manifests/{code}/conversions", {})
            if (
                app["owner"]["login"] != REPO.split("/")[0]
                or not re.fullmatch("[a-z0-9-]+", app["slug"])
                or app["permissions"] not in (PERMISSIONS, {**PERMISSIONS, "metadata": "read"})
            ):
                raise Blocked("UNEXPECTED_APP")
            save({k: app[k] for k in ("id", "slug", "pem", "client_id", "client_secret")})
        if not vault().exists():
            payload = html.escape(json.dumps(manifest()), quote=True)
            self.page(
                "<p>Register a private app under 23f2003236. Review Contents and Pull requests read/write, metadata read, and no active webhooks.</p>"
                f'<form method="post" action="https://github.com/settings/apps/new?state={server.registration}">'
                f'<input type="hidden" name="manifest" value="{payload}"><button>Review on GitHub</button></form>'
            )
            return
        app = read()
        if url.path == "/authorized":
            code = callback(query, server.oauth)
            server.oauth = secrets.token_urlsafe(32)
            actor = exchange(
                "github.com",
                "/login/oauth/access_token",
                {
                    "client_id": app["client_id"],
                    "client_secret": app["client_secret"],
                    "redirect_uri": URL + "/authorized",
                    "code": code,
                    "code_verifier": server.verifier,
                },
            )
            token = actor["access_token"]
            if request("GET", "/user", token)["login"] != REPO.split("/")[0]:
                raise Blocked("WRONG_ACCOUNT")
            installation = request(
                "GET", f"/repos/{REPO}/installation", sign(app["id"], app["pem"].encode())
            )
            if (
                installation["repository_selection"] != "selected"
                or installation["app_id"] != app["id"]
            ):
                raise Blocked("SELECTED_ONLY")
            app.update(user_token=token, installation=installation["id"])
            save(app)
            self.page(
                "<p>Connected. Close this tab and return to Patchwork to review your revision.</p>"
            )
            server.complete = True
            return
        link = html.escape(authorize_url(app["client_id"], server.oauth, server.verifier))
        self.page(
            f"<p>1. Install only on <b>23f2003236/PatchWork</b>. Select “Only select repositories”. Skip this step if already installed.</p>"
            f'<a href="https://github.com/apps/{app["slug"]}/installations/new">Install on GitHub</a>'
            f'<p>2. After installation, authorize the maintainer identity for this app.</p><a href="{link}">Authorize on GitHub</a>'
        )


class LocalServer(HTTPServer):
    def handle_error(self, *args):
        pass

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(8)
        return conn, addr


def setup():
    with LocalServer(("127.0.0.1", 8787), Setup) as server:
        server.oauth = secrets.token_urlsafe(32)
        server.registration = secrets.token_urlsafe(32)
        server.verifier = secrets.token_urlsafe(48)
        server.complete = False
        server.timeout = 2
        deadline = time.monotonic() + 1800
        print("Registration ready at " + URL, flush=True)
        while not server.complete and time.monotonic() < deadline:
            server.handle_request()
        print("Connected" if server.complete else "Setup timed out")


def run(action, run_id, revision):
    if not run_id:
        raise Blocked("RUN_ID_REQUIRED")
    options = {
        "root": ROOT / "examples/cart",
        "task": "Fix item total",
        "paths": ["pricing.py"],
        "regression": ROOT / "examples/cart-regression.py",
        "expected": "quantity total",
        "initial": (ROOT / "examples/cart-response.json").read_text(encoding="utf-8"),
        "repairs": [],
        "mypy": True,
        "runner": DockerRunner(),
        "run_id": run_id,
        "state_dir": ROOT / ".patchwork/cart-review",
    }
    if action == "verify":
        result = orchestrate(**options)
        if not result["verified"]:
            raise Blocked(result["reason"])
        return {
            "status": result["status"],
            "checks": result["attempts"][-1]["checks"],
            "diff": result["candidate"]["diff"],
            "evidence": result["evidence_sha256"],
        }
    app = read()
    remote = GitHub(
        REPO,
        BASE,
        "examples/cart",
        app["id"],
        app["installation"],
        app["user_token"],
        sign(app["id"], app["pem"].encode()),
        request,
    )
    return publish(**options, remote=remote, action=action, revision=revision)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["setup", "status", "verify", "preview", "approve", "publish", "cancel"],
    )
    parser.add_argument("--run-id")
    parser.add_argument("--revision")
    args = parser.parse_args()
    try:
        if args.action == "setup":
            setup()
        elif args.action == "status":
            print(
                "Connected"
                if vault().exists() and read().get("user_token")
                else "Registration pending"
            )
        else:
            print(json.dumps(run(args.action, args.run_id, args.revision), indent=2))
    except Blocked as exc:
        raise SystemExit(str(exc)) from None
    except Exception:  # noqa: BLE001 - leave sensitive provider responses private
        raise SystemExit("Check installation, local credentials and demo state.") from None


if __name__ == "__main__":
    main()
