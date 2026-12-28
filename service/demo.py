"""Populate the opt-in demo account with real offline runs, once per fixture."""

import time

import httpx

from . import db


def populate():
    with httpx.Client(
        base_url="http://127.0.0.1:8765/api/v1/",
        headers={"X-Patchwork": "dashboard"},
        timeout=12,
        trust_env=False,
    ) as client:
        client.post("session/local").raise_for_status()
        repos = {
            r["fixture"]: r
            for r in client.get("repositories").raise_for_status().json()["items"]
        }
        for fixture in ("eligible", "subtotal", "remaining", "charge", "area", "cart"):
            repo = repos[fixture]
            run = (
                client.post(
                    "tasks",
                    headers={"Idempotency-Key": "demo-v1-" + fixture},
                    json={
                        "repository_id": repo["id"],
                        "base_ref": "main",
                        "issue": repo["suggestion"],
                    },
                )
                .raise_for_status()
                .json()
            )
            for _ in range(200):
                task = client.get("tasks/" + run["task_id"]).raise_for_status().json()
                if task["status"] not in db.ACTIVE:
                    break
                time.sleep(1)
            print(fixture, task["status"], task["stop_code"], flush=True)
            if task["status"] == "WAITING_APPROVAL" and fixture in {
                "eligible",
                "subtotal",
                "charge",
            }:
                path = "runs/" + task["id"]
                revision = (
                    client.get(path + "/revisions/" + str(task["attempt"]))
                    .raise_for_status()
                    .json()
                )
                decision = {
                    k: revision[k]
                    for k in ("revision", "patch_digest", "base_sha", "evidence_digest")
                }
                decision["decision"] = "reject" if fixture == "subtotal" else "approve"
                client.post(path + "/decision", json=decision).raise_for_status()


if __name__ == "__main__":
    populate()
