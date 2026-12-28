"""Run the local-only API and solo worker together. The test profile uses a fresh schema."""

import argparse
import os
import secrets
import subprocess
import sys
import time
import uuid

from . import db


def configure():
    directory = db.ROOT / ".patchwork"
    directory.mkdir(mode=0o700, exist_ok=True)
    env = directory / "service.env"
    if not env.exists():
        with env.open("x", encoding="ascii") as out:
            for key in ("PW_DB_PASSWORD", "PW_REDIS_PASSWORD", "PW_WEBHOOK_SECRET"):
                print(key + "=" + secrets.token_hex(32), file=out)
    for line in env.read_text(encoding="ascii").splitlines():
        key, value = line.split("=", 1)
        if key in {"PW_DB_PASSWORD", "PW_REDIS_PASSWORD", "PW_WEBHOOK_SECRET"}:
            os.environ[key] = value
    subprocess.run(
        ["docker", "compose", "--env-file", str(env), "up", "-d", "--wait"],
        check=True,
        cwd=db.ROOT,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo", action="store_true", help="Populate a local workspace with owned runs"
    )
    parser.add_argument(
        "--test", action="store_true", help="Run Chrome tests in a temporary tenant"
    )
    args = parser.parse_args()
    configure()
    if not (db.ROOT / "dashboard/dist/index.html").is_file():
        raise SystemExit("Build the Vue client with npm run build in dashboard first.")
    os.environ["PW_LOCAL_DEMO"] = "1"
    port = "8766" if args.test else "8765"
    if args.test:
        os.environ["PW_SCHEMA"] = "test_" + uuid.uuid4().hex
        with db.connect() as con:
            con.execute("CREATE SCHEMA " + db.schema())
    launcher = [sys.executable, "-m"]
    jobs = []
    try:
        subprocess.run([*launcher, "service.db"], check=True)
        jobs.append(
            subprocess.Popen(
                [
                    *launcher,
                    "celery",
                    "-A",
                    "service.worker:app",
                    "worker",
                    "--pool=solo",
                    "--without-gossip",
                    "--without-mingle",
                    "--loglevel=WARNING",
                ]
            )
        )
        jobs.append(
            subprocess.Popen(
                [
                    *launcher,
                    "uvicorn",
                    "service.api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    port,
                    "--no-access-log",
                    "--no-proxy-headers",
                ]
            )
        )
        import httpx

        with httpx.Client(trust_env=False) as client:
            for _ in range(80):
                if any(p.poll() is not None for p in jobs):
                    raise SystemExit("Service stopped during startup")
                try:
                    if client.get("http://127.0.0.1:" + port + "/").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                raise SystemExit("Local API did not become ready")
        if args.test:
            npm = "npm.cmd" if os.name == "nt" else "npm"
            subprocess.run([npm, "test"], cwd=db.ROOT / "dashboard", check=True)
            return
        print("Open http://127.0.0.1:8765", flush=True)
        if args.demo:
            from .demo import populate

            populate()
        while all(p.poll() is None for p in jobs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in jobs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        if args.test:
            with db.connect() as con:
                con.execute("DROP SCHEMA " + db.schema() + " CASCADE")


if __name__ == "__main__":
    main()
