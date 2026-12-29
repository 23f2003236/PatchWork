"""Offline PRD walkthrough. The host reads the fixture as data and never imports it."""

import ast
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock

from patchwork.contract import Blocked
from patchwork.publication import publish
from patchwork.sandbox import REGRESSION, DockerRunner
from patchwork.verification import fingerprint
from patchwork.workflow import orchestrate

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ROOT = EXAMPLES / "login_demo"


class LoginRunner(DockerRunner):
    image_tag = "patchwork-login:0.7"


def diagnose(source):
    """Narrow rule for a single-key local dictionary and one stale string lookup."""
    (function,) = [
        f
        for f in ast.parse(source).body
        if isinstance(f, ast.FunctionDef) and f.name == "login"
    ]
    keys = {
        node.targets[0].id: node.value.keys[0].value
        for node in function.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Dict)
        and len(node.value.keys) == 1
        and isinstance(node.value.keys[0], ast.Constant)
    }
    (lookup,) = [
        n
        for n in ast.walk(function)
        if isinstance(n, ast.Subscript)
        and isinstance(n.value, ast.Name)
        and isinstance(n.slice, ast.Constant)
        and n.value.id in keys
        and n.slice.value != keys[n.value.id]
    ]
    return lookup, keys[lookup.value.id]


def run():
    runner = LoginRunner()
    files = {p.name: p.read_bytes() for p in ROOT.glob("*.py")}
    check = b"""from auth import app
from fastapi.testclient import TestClient

def test_symptom():
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/login", json={"name":"ada","code":"demo"})
    assert response.status_code == 500, "symptom"
"""
    if runner.check("regression", {**files, REGRESSION: check}, "symptom")["outcome"] != "PASS":
        raise Blocked("UNEXPECTED_SYMPTOM")
    source = files["auth.py"].decode()
    node, key = diagnose(source)
    line = source.splitlines()[node.lineno - 1]
    task = "Restore valid login without changing the public response"

    def plan(expression):
        return json.dumps(
            {
                "summary": task,
                "criteria": ["Valid login returns 200 with the original fields"],
                "edits": [
                    {
                        "path": "auth.py",
                        "start": node.lineno,
                        "end": node.lineno,
                        "before": line,
                        "after": line[: node.col_offset]
                        + expression
                        + line[node.end_col_offset :],
                        "reason": "The lookup names an absent profile field.",
                    }
                ],
            }
        )

    correct = f"{node.value.id}[{json.dumps(key)}]"
    # Deliberately withhold the fix from the second run. The final candidate
    # reaches HTTP 200 but violates the response contract.
    cases = {
        "login": [correct],
        "exhausted": ['profile["uid"]', 'profile["key"]', correct + " + 1"],
    }
    evidence = {"image": runner.resolve_image(), "base": fingerprint(files), "symptom": 500}
    with tempfile.TemporaryDirectory() as tmp:
        for name, expressions in cases.items():
            options = {
                "root": ROOT,
                "task": task,
                "paths": ["auth.py"],
                "runner": runner,
                "regression": EXAMPLES / "login_regression.py",
                "expected": "valid login",
                "initial": plan(expressions[0]),
                "repairs": [plan(e) for e in expressions[1:]],
                "mypy": False,
                "run_id": name,
                "state_dir": Path(tmp),
            }
            result = orchestrate(**options)
            if result.get("snapshot_sha256") != evidence["base"]:
                raise Blocked("BASE_CHANGED")
            item = {k: result[k] for k in ("status", "baseline", "attempts", "evidence_sha256")}
            if name == "login":
                if result["status"] != "WAITING_APPROVAL" or not result["review"]["passed"]:
                    raise Blocked(result.get("reason", "LOGIN_UNVERIFIED"))
            else:
                if (
                    result["status"] != "BLOCKED"
                    or result["reason"] != "ATTEMPT_LIMIT"
                    or len(result["attempts"]) != 3
                    or result["candidate"]["attempt"] != 3
                ):
                    raise Blocked("UNEXPECTED_STOP")
                item["reason"] = result["reason"]
                remote = Mock()
                try:
                    publish(**options, action="preview", remote=remote)
                except Blocked as exc:
                    if str(exc) != "WORKFLOW_INCOMPLETE" or remote.mock_calls:
                        raise
                    item.update(preview=str(exc), remote_calls=len(remote.mock_calls))
                else:
                    raise Blocked("UNEXPECTED_PREVIEW")
            item["diff"] = result["candidate"]["diff"]
            evidence[name] = item
    return evidence


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
