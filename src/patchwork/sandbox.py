"""Run one fixed check per disposable container. Never fall back to the host."""

import base64
import json
import re
import subprocess
import uuid

from .contract import Blocked, strict_json

IMAGE = "patchwork-checks:0.3"
CHECKS = {"pytest", "regression", "ruff", "mypy"}
REGRESSION = "test_patchwork_regression.py"
POLICY = (
    "--rm",
    "--pull=never",
    "--network=none",
    "--read-only",
    "--user=65534:65534",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--pids-limit=64",
    "--cpus=1",
    "--memory=512m",
    "--memory-swap=512m",
    "--ulimit=nofile=256:256",
    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
    "--log-driver=none",
    "--ipc=none",
    "--workdir=/tmp",
    # Override proxy defaults that the Docker CLI can inject from its config.
    *(
        f"--env={name}="
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "FTP_PROXY")
        for name in (key, key.lower())
    ),
)


def safe_path(name: str) -> bool:
    return bool(re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.py", name))


def check_evidence(check: str, data: bytes, files: dict[str, bytes] | None = None) -> dict:
    try:
        report = strict_json(data.decode())
    except (Blocked, UnicodeError):
        raise Blocked("INVALID_EVIDENCE") from None
    if not isinstance(report, dict):
        raise Blocked("INVALID_EVIDENCE")
    outcome = report.get("outcome")
    if outcome in ("ISOLATION_FAILED", "OUTPUT_LIMIT", "ERROR"):
        raise Blocked("CHECK_ERROR" if outcome == "ERROR" else outcome)
    if outcome not in ("PASS", "FAIL") and not (
        outcome == "EXPECTED_FAILURE" and check == "regression"
    ):
        raise Blocked("INVALID_EVIDENCE")
    evidence = {"check": check, "outcome": outcome}
    path, line = report.get("file"), report.get("line")
    if (
        files
        and isinstance(path, str)
        and path in files
        and type(line) is int
        and 0 < line <= files[path].count(b"\n") + 1
    ):
        evidence.update(file=path, line=line)
    if check in ("pytest", "regression"):
        count, suite = report.get("count"), report.get("suite")
        if (
            type(count) is not int
            or count < 1
            or (check == "regression" and count != 1)
            or not isinstance(suite, str)
            or not re.fullmatch("[0-9a-f]{64}", suite)
        ):
            raise Blocked("INVALID_EVIDENCE")
        evidence.update(count=count, suite=suite)
    return evidence


def docker(*args: str, timeout=10, data=None):
    return subprocess.run(
        ["docker", *args],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=timeout,
    )


def cleanup(name: str):
    """Only target the randomly generated container for this invocation."""
    try:
        removed = docker("rm", "-f", name)
        if removed.returncode:
            lookup = docker("ps", "-aq", "--filter", f"name=^/{name}$")
            if lookup.returncode or lookup.stdout.strip():
                raise Blocked("CLEANUP_FAILED")
    except (OSError, subprocess.TimeoutExpired):
        raise Blocked("CLEANUP_FAILED") from None


class DockerRunner:
    image_tag = IMAGE

    def __init__(self, timeout: int = 30):
        if not 1 <= timeout <= 60:
            raise Blocked("INVALID_TIMEOUT")
        self.timeout = timeout
        self.image = None

    def resolve_image(self) -> str:
        if self.image is None:
            try:
                result = docker("image", "inspect", "--format", "{{.Id}}", self.image_tag)
            except (OSError, subprocess.TimeoutExpired):
                raise Blocked("DOCKER_UNAVAILABLE") from None
            if result.returncode or not re.fullmatch(
                rb"sha256:[0-9a-f]{64}", result.stdout.strip()
            ):
                raise Blocked("IMAGE_OR_ENGINE_UNAVAILABLE")
            self.image = result.stdout.strip().decode()
        return self.image

    def check(self, check: str, files: dict[str, bytes], expect: str = "") -> dict:
        if (
            check not in CHECKS
            or not files
            or len(files) > 129
            or not all(safe_path(path) for path in files)
            or sum(map(len, files.values())) > 2_200_000
            or (check == "regression") != (REGRESSION in files)
            or not re.fullmatch(r"[a-zA-Z0-9_. -]{0,100}", expect)
        ):
            raise Blocked("INVALID_CHECK")
        payload = json.dumps(
            {
                "check": check,
                "expect": expect,
                "files": {k: base64.b64encode(v).decode() for k, v in files.items()},
            }
        ).encode()
        if len(payload) > 3_500_000:
            raise Blocked("SNAPSHOT_LIMIT")
        image = self.resolve_image()
        name = "patchwork-" + uuid.uuid4().hex
        try:
            proc = docker(
                "run", "--name", name, *POLICY, "-i", image, timeout=self.timeout, data=payload
            )
        except subprocess.TimeoutExpired:
            cleanup(name)
            raise Blocked("CHECK_TIMEOUT") from None
        except OSError:
            raise Blocked("DOCKER_UNAVAILABLE") from None
        except KeyboardInterrupt:
            cleanup(name)
            raise
        if proc.returncode:
            raise Blocked("CONTAINER_FAILED")
        return check_evidence(check, proc.stdout, files)
