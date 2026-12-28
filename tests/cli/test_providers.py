"""Synthetic provider contract tests. Never use real API credentials."""

import json
import unittest
from unittest.mock import Mock, patch

from patchwork.contract import Blocked, digest, strict_json
from patchwork.providers import Gateway, Replay, Reply, send_https

MODELS = {
    "openrouter": "demo/small:free",
    "nvidia": "demo/nim",
    "groq": "small",
    "gemini": "gemini-demo",
}
KEY = "test-only"


def setup(*routes, prompt="prompt"):
    env = {
        "PATCHWORK_OFFLINE": "false",
        "PATCHWORK_FREE_ONLY": "true",
        "PATCHWORK_ENABLED_PROVIDERS": ",".join(routes),
        "PATCHWORK_ALLOWED_MODELS": ",".join(f"{r}={MODELS[r]}" for r in routes),
    }
    reviews = {}
    for route in routes:
        env[route.upper() + "_API_KEY"] = KEY
        reviews[route] = {
            "model": MODELS[route],
            "prompt_sha256": digest(prompt.encode()),
            "key_sha256": digest(KEY.encode()),
            "reviewed": "2020-01-01",
            "expires": "2100-01-01",
            "free": True,
            "feature": "text_json",
            "context_tokens": 32000,
            "data_class": "public_demo",
        }
    return env, reviews


def success(route, text='{"ok":true}', usage=42):
    if route == "gemini":
        obj = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"totalTokenCount": usage},
        }
    else:
        obj = {
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
            "usage": {"total_tokens": usage},
        }
    return Reply(200, json.dumps(obj).encode())


class PolicyTests(unittest.TestCase):
    def test_offline_and_empty_allowlist_never_send(self):
        for env in ({}, {"PATCHWORK_OFFLINE": "false"}, {"PATCHWORK_FREE_ONLY": "false"}):
            send = Mock()
            with self.assertRaises(Blocked):
                Gateway(env, {}, send=send).generate("prompt", str)
            send.assert_not_called()

    def test_replay_is_local(self):
        self.assertEqual(Replay("response").generate("prompt", str).value, "response")

    def test_real_adapter_shapes_with_mocked_https(self):
        for route, model in MODELS.items():
            with self.subTest(route=route), patch("http.client.HTTPSConnection") as https:
                response = https.return_value.getresponse.return_value
                response.status = 200
                response.read.return_value = success(route).data
                result = Gateway(*setup(route), send=send_https).generate("prompt", strict_json)
                self.assertEqual(result.value, {"ok": True})
                self.assertEqual(result.budget_tokens, 42)
                request = https.return_value.request.call_args
                body = json.loads(request.kwargs["body"])
                headers = request.kwargs["headers"]
                self.assertNotIn(KEY, str(body))
                self.assertNotIn(KEY, request.args[1])
                if route == "gemini":
                    self.assertEqual(headers["x-goog-api-key"], KEY)
                    self.assertIn(model + ":generateContent", request.args[1])
                    self.assertEqual(body["contents"][0]["parts"][0]["text"], "prompt")
                else:
                    self.assertEqual(headers["Authorization"], "Bearer " + KEY)
                    self.assertEqual(body["model"], model)
                    self.assertEqual(body["messages"][0]["content"], "prompt")
                    if route == "openrouter":
                        self.assertFalse(body["provider"]["allow_fallbacks"])
                https.return_value.close.assert_called_once()

    def test_deny_unapproved_or_changed_context(self):
        for field, value in (
            ("free", False),
            ("expires", "2020-01-02"),
            ("model", "other"),
            ("feature", "tools"),
            ("data_class", "private"),
            ("context_tokens", 1),
            ("prompt_sha256", "stale"),
            ("key_sha256", "other"),
        ):
            env, reviews = setup("groq")
            reviews["groq"][field] = value
            send = Mock()
            with self.subTest(field=field), self.assertRaisesRegex(Blocked, "NO_ELIGIBLE"):
                Gateway(env, reviews, send=send).generate("prompt", str)
            send.assert_not_called()

    def test_invalid_environment_and_paid_aliases_fail_closed(self):
        for field, value in (
            ("OFFLINE", "true"),
            ("FREE_ONLY", "false"),
            ("FREE_ONLY", ""),
            ("ALLOWED_MODELS", ""),
            ("ALLOWED_MODELS", "openrouter=demo/paid"),
            ("ALLOWED_MODELS", "openrouter=openrouter/auto:free"),
            ("ALLOWED_MODELS", "openrouter=demo/latest:free"),
        ):
            env, reviews = setup("openrouter")
            env["PATCHWORK_" + field] = value
            send = Mock()
            with self.subTest(value=value), self.assertRaises(Blocked):
                Gateway(env, reviews, send=send).generate("prompt", str)
            send.assert_not_called()

    def test_failure_matrix(self):
        for route in MODELS:
            for status, expected, calls in (
                (401, "AUTH_DENIED", 1),
                (403, "AUTH_DENIED", 1),
                (402, "COST_OR_QUOTA", 1),
                (429, "RATE_LIMIT", 2),
                (503, "UNAVAILABLE", 2),
                (307, "PROVIDER_REJECTED", 1),
                (200, "INVALID_JSON", 2),
            ):
                send = Mock(return_value=Reply(status, b"PRIVATE_MARKER", "2"))
                sleep = Mock()
                with (
                    self.subTest(route=route, status=status),
                    self.assertRaisesRegex(Blocked, "^" + expected + "$"),
                ):
                    Gateway(*setup(route), send=send, sleep=sleep).generate(
                        "prompt", strict_json
                    )
                self.assertEqual(send.call_count, calls)
                if status in {429, 503}:
                    sleep.assert_called_once_with(2)

    def test_failover_only_after_consent(self):
        env, reviews = setup("groq", "nvidia")
        send = Mock(side_effect=[Reply(401), success("nvidia")])
        result = Gateway(env, reviews, send=send).generate("prompt", strict_json)
        self.assertEqual(result.provider, "nvidia")
        self.assertGreater(result.budget_tokens, 2048)
        del reviews["nvidia"]
        send = Mock(return_value=Reply(403))
        with self.assertRaisesRegex(Blocked, "AUTH_DENIED"):
            Gateway(env, reviews, send=send).generate("prompt", str)
        send.assert_called_once()

    def test_schema_repair_never_echoes_response(self):
        send = Mock(side_effect=[success("groq", "PRIVATE_MARKER"), success("groq")])
        result = Gateway(*setup("groq"), send=send).generate("prompt", strict_json)
        self.assertEqual(result.requests, 2)
        self.assertNotIn(b"PRIVATE_MARKER", send.call_args.args[3])
        self.assertEqual(result.budget_tokens, 84)

    def test_permission_revoked_during_backoff(self):
        env, reviews = setup("groq")
        read_reviews = Mock(side_effect=[reviews, {}])
        send = Mock(return_value=Reply(503))
        with self.assertRaises(Blocked):
            Gateway(env, read_reviews, send=send, sleep=Mock()).generate("prompt", str)
        self.assertEqual(read_reviews.call_count, 2)
        send.assert_called_once()

    def test_timeout_quota_and_deadline(self):
        send = Mock(side_effect=[TimeoutError(), success("groq", usage=None)])
        result = Gateway(*setup("groq"), send=send, sleep=Mock()).generate("prompt", str)
        self.assertGreater(result.budget_tokens, 4096)
        with self.assertRaisesRegex(Blocked, "BUDGET_EXHAUSTED"):
            Gateway(
                *setup("groq"), send=Mock(return_value=success("groq", usage=60001))
            ).generate("prompt", str)
        clock = Mock(side_effect=[0, 1, 301])
        with self.assertRaisesRegex(Blocked, "DEADLINE"):
            Gateway(
                *setup("groq"), send=Mock(return_value=success("groq")), clock=clock
            ).generate("prompt", str)
        sleep = Mock()
        with self.assertRaisesRegex(Blocked, "RATE_LIMIT"):
            Gateway(
                *setup("groq"), send=Mock(return_value=Reply(429, b"", "301")), sleep=sleep
            ).generate("prompt", str)
        sleep.assert_not_called()
