"""Trusted image entry point. Only run inside the restricted Linux container."""

import base64
import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

REGRESSION = "test_patchwork_regression.py"
COMMANDS = {
    "ruff": ["/usr/local/bin/ruff", "check", "--isolated", "--no-cache", "."],
    "mypy": [
        "/usr/local/bin/python",
        "-I",
        "-B",
        "-m",
        "mypy",
        "--config-file=/dev/null",
        "--explicit-package-bases",
        "--no-incremental",
        "--cache-dir=/dev/null",
        ".",
    ],
}
LIMIT = 65536


def isolated():
    cgroup = Path("/sys/fs/cgroup")
    quota, period = (cgroup / "cpu.max").read_text().split()
    fields = dict(
        line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines()
    )
    mounts = {
        p[1]: p for p in (s.split() for s in Path("/proc/mounts").read_text().splitlines())
    }
    return (
        os.getuid() == os.getgid() == 65534
        and quota != "max"
        and int(quota) <= int(period)
        and int((cgroup / "memory.max").read_text()) <= 512 * 1024**2
        and int((cgroup / "pids.max").read_text()) <= 64
        and int(fields["CapEff"], 16) == int(fields["CapBnd"], 16) == 0
        and int(fields["NoNewPrivs"]) == 1
        and int(fields["Seccomp"]) == 2
        and "ro" in mounts["/"][3].split(",")
        and mounts["/tmp"][2] == "tmpfs"
        and {"noexec", "nosuid", "nodev"} <= set(mounts["/tmp"][3].split(","))
        and set(os.listdir("/sys/class/net")) == {"lo"}
        and not Path("/var/run/docker.sock").exists()
        and not any(key.endswith(("_API_KEY", "_TOKEN")) for key in os.environ)
    )


class Results:
    def __init__(self, expected):
        self.expected = expected
        self.ids = []
        self.passed = 0
        self.assertions = 0
        self.matched = False
        self.invalid = False
        self.location = None

    def pytest_collection_finish(self, session):
        self.ids = sorted(item.nodeid for item in session.items)

    def pytest_runtest_makereport(self, item, call):
        if call.when != "call":
            if call.excinfo:
                self.invalid = True
        elif not call.excinfo:
            self.passed += 1
        elif call.excinfo.type is AssertionError:
            self.assertions += 1
            last = call.excinfo.traceback[-1]
            location = Path(last.path).resolve()
            if self.location is None and location.is_relative_to(Path.cwd()):
                self.location = {
                    "file": location.relative_to(Path.cwd()).as_posix(),
                    "line": last.lineno + 1,
                }
            self.matched = (
                call.excinfo.value.args == (self.expected,)
                and Path(call.excinfo.traceback[-1].path).resolve()
                == Path(REGRESSION).resolve()
            )
        else:
            self.invalid = True

    def pytest_runtest_logreport(self, report):
        if report.skipped or hasattr(report, "wasxfail"):
            self.invalid = True


def tests(check, expected):
    import pytest

    output = os.dup(1)
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
    sys.path.insert(0, os.getcwd())
    result = Results(expected)
    target = REGRESSION if check == "regression" else "."
    code = pytest.main(
        [
            "--assert=plain",
            "--noconftest",
            "--tb=no",
            "-p",
            "no:cacheprovider",
            "-c",
            "/dev/null",
            "--rootdir=.",
            "-q",
            target,
        ],
        plugins=[result],
    )
    count = len(result.ids)
    outcome = "ERROR"
    if not result.invalid and count and (check != "regression" or count == 1):
        if code == 0 and result.passed == count:
            outcome = "PASS"
        elif code == 1 and result.assertions and result.passed + result.assertions == count:
            outcome = "EXPECTED_FAILURE" if check == "regression" and result.matched else "FAIL"
    evidence = {
        "outcome": outcome,
        "count": count,
        "suite": hashlib.sha256(json.dumps(result.ids).encode()).hexdigest(),
    }
    if result.location:
        evidence.update(result.location)
    os.write(output, json.dumps(evidence).encode())


def run():
    try:
        safe = isolated()
    except (OSError, KeyError, ValueError):
        safe = False
    if not safe:
        return {"outcome": "ISOLATION_FAILED"}
    os.environ.clear()
    os.environ.update(
        HOME="/tmp",
        PATH="/usr/local/bin:/usr/bin:/bin",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        RAYON_NUM_THREADS="1",
    )
    request = json.loads(sys.stdin.buffer.read(4_000_000))
    check = request["check"]
    if check not in {"pytest", "regression", *COMMANDS}:
        return {"outcome": "ERROR"}
    os.mkdir("/tmp/work")
    os.chdir("/tmp/work")
    for name, content in request["files"].items():
        path = Path(name)
        if path.is_absolute() or not re.fullmatch(r"(?:[\w-]+/)*[\w.-]+\.py", name):
            return {"outcome": "ERROR"}
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as dest:
            dest.write(base64.b64decode(content, validate=True))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    command = COMMANDS.get(check) or [
        sys.executable,
        "-I",
        "-B",
        __file__,
        check,
        request["expect"],
    ]
    with tempfile.TemporaryFile() as log:
        proc = subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, check=False
        )
        log.seek(0)
        raw = log.read(LIMIT)
    if len(raw) >= LIMIT:
        return {"outcome": "OUTPUT_LIMIT"}
    if check in COMMANDS:
        record = {"outcome": {0: "PASS", 1: "FAIL"}.get(proc.returncode, "ERROR")}
        if proc.returncode == 1:
            # Preserve the first location, never the source snippet or raw tool message.
            found = re.search(rb"(?m)^(?: *--> )?(?:\./)?([\w./-]+\.py):(\d{1,7}):", raw)
            if found:
                record.update(file=found[1].decode("ascii"), line=int(found[2]))
        return record
    return json.loads(raw) if proc.returncode == 0 and raw else {"outcome": "ERROR"}


if __name__ == "__main__":
    if len(sys.argv) == 3:
        tests(*sys.argv[1:])
    else:
        print(json.dumps(run()))
