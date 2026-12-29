"""Offline tests for owner-interactive scripts. No provider or App requests."""

import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from patchwork.contract import Blocked
from patchwork.providers import Reply
from scripts import github_demo as app
from scripts import live_cart as cart


class LiveCartTests(unittest.TestCase):
    def test_provider_checks_need_explicit_approval_and_exact_model(self):
        transport = Mock()
        for kwargs in ({"approved": False}, {"approved": True, "selected": "paid/other"}):
            with self.assertRaises(Blocked):
                cart.probe("openrouter", "dummy", send=transport, **kwargs)
        with (
            patch.object(cart, "PROMPT", "changed"),
            self.assertRaisesRegex(Blocked, "PROMPT_CHANGED"),
        ):
            cart.probe("groq", "dummy", approved=True, send=transport)
        transport.assert_not_called()

    def test_each_route_sends_only_the_cart_prompt_and_no_reported_secret(self):
        for provider in cart.MODELS:
            raw = (cart.ROOT / "examples/cart-response.json").read_text(encoding="utf-8")
            content = "\u0060\u0060\u0060json\n" + raw + "\n\u0060\u0060\u0060"
            if provider == "gemini":
                data = {
                    "candidates": [
                        {"finishReason": "STOP", "content": {"parts": [{"text": content}]}}
                    ]
                }
            else:
                data = {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
            sender = Mock(return_value=Reply(200, json.dumps(data).encode()))
            result = cart.probe(provider, "sample-only", approved=True, send=sender)
            self.assertTrue(result["matches_reference"])
            self.assertEqual(sender.call_count, 1)
            self.assertEqual(sender.call_args.args[0], provider)
            payload = json.loads(sender.call_args.args[3])
            prompt = (
                payload["contents"][0]["parts"][0]["text"]
                if provider == "gemini"
                else payload["messages"][0]["content"]
            )
            self.assertEqual(prompt, cart.fixture()[0])
            self.assertNotIn("sample-only", json.dumps(result))
            self.assertNotIn("summary", json.dumps(result))

    def test_blocked_route_cannot_fall_back(self):
        sender = Mock(return_value=Reply(410, b"private error"))
        result = cart.probe("nvidia", "dummy", approved=True, send=sender)
        self.assertEqual(result["http"], [410])
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(sender.call_count, 1)


class RegistrationTests(unittest.TestCase):
    def test_private_and_scoped(self):
        payload = app.manifest()
        self.assertFalse(payload["public"])
        self.assertFalse(payload["hook_attributes"]["active"])
        self.assertEqual(
            payload["default_permissions"], {"contents": "write", "pull_requests": "write"}
        )
        self.assertEqual(payload["callback_urls"], ["http://127.0.0.1:8787/authorized"])
        self.assertEqual(app.REPO, "23f2003236/PatchWork")
        self.assertEqual(app.BASE, "phase-7/evaluate")

    def test_state_and_code_required(self):
        for query in (
            {},
            {"code": ["example123"]},
            {"state": ["wrong"], "code": ["example123"]},
            {"state": ["test"], "code": ["a/b/invalid"]},
        ):
            with self.assertRaises(Blocked):
                app.callback(query, "test")
        self.assertEqual(
            app.callback({"state": ["test"], "code": ["example123"]}, "test"), "example123"
        )

    def test_oauth_challenge(self):
        url = urlsplit(app.authorize_url("iv1", "one-shot", "private-verifier"))
        self.assertEqual(url.netloc, "github.com")
        query = parse_qs(url.query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertNotIn("private-verifier", url.query)
        self.assertEqual(len(query["code_challenge"][0]), 43)
