"""Check and deliver the explicitly listed PATCHWORK handoff files."""

import argparse
import hashlib
import io
import json
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
NAME = "patchwork-handoff.zip"
FILES = (
    ".env.example", ".gitattributes", ".gitignore",
    ".github/pull_request_template.md", ".github/workflows/handoff.yml",
    "AGENTS.md", "CONTRIBUTING.md", "Database.md", "PRD.md",
    "README.md", "SECURITY.md", "Task.md",
    "docs/API.md", "docs/Architecture.md", "docs/Decisions.md",
    "docs/Delivery.md", "docs/Evaluation.md", "docs/Phase1.md",
    "docs/Providers.md", "scripts/handoff.py", "tests/test_handoff.py",
    "pyproject.toml", "examples/login/app/auth.py", "examples/login/tests/test_login.py",
    "src/patchwork/__init__.py", "src/patchwork/__main__.py", "src/patchwork/cli.py",
    "src/patchwork/analysis.py", "src/patchwork/inventory.py", "src/patchwork/ranking.py",
    "tests/cli/test_command.py", "tests/cli/test_inventory.py",
    "docs/Phase2.md", "examples/cart/pricing.py", "examples/cart-response.json",
    "src/patchwork/contract.py", "src/patchwork/proposal.py", "src/patchwork/providers.py",
    "tests/cli/test_proposal.py", "tests/cli/test_providers.py",
    "docs/Phase3.md", "examples/cart-first.json", "examples/cart-regression.py",
    "examples/cart/tests/test_pricing.py", "src/patchwork/sandbox.py",
    "src/patchwork/verification.py", "tests/cli/test_sandbox.py", "tests/cli/test_verification.py",
    "tests/docker/test_runner.py", "sandbox/Dockerfile", "sandbox/.dockerignore",
    "sandbox/requirements.txt", "sandbox/runner.py",
    "docs/Phase4.md", "src/patchwork/workflow.py", "src/patchwork/review.py",
    "src/patchwork/evaluation.py", "src/patchwork/pilot.py",
    "tests/cli/test_workflow.py", "tests/cli/test_evaluation.py",
    "tests/docker/test_workflow_restart.py",
    "docs/Phase5.md", "src/patchwork/github.py", "src/patchwork/publication.py",
    "tests/cli/test_github.py", "tests/cli/test_publication.py",
    "alembic.ini", "compose.yaml",
    "dashboard/index.html", "dashboard/package-lock.json",
    "dashboard/package.json", "dashboard/public/mark.svg",
    "dashboard/src/App.vue", "dashboard/src/Detail.vue",
    "dashboard/src/Landscape.vue", "dashboard/src/Metrics.vue",
    "dashboard/src/Status.vue", "dashboard/src/main.ts",
    "dashboard/src/model.ts", "dashboard/src/style.css",
    "dashboard/tsconfig.json", "dashboard/vite.config.ts",
    "dashboard/playwright.config.ts", "dashboard/tests/dashboard.spec.ts",
    "service/__init__.py", "service/api.py",
    "service/db.py", "service/demo.py",
    "service/launch.py", "service/migrations/env.py",
    "service/migrations/versions/001_identity.py", "service/migrations/versions/002_runs.py",
    "service/requirements.txt", "service/worker.py",
    "tests/service/test_api.py", "docs/Phase6.md",
    "src/patchwork/heldout.py", "tests/cli/test_heldout.py",
    "sandbox/login.Dockerfile", "scripts/scenarios.py",
    "examples/login_demo/auth.py", "examples/login_demo/test_existing.py",
    "examples/login_regression.py", "docs/Phase7.md", "docs/heldout-v1.json",
    "scripts/scorecard.html", "scripts/scorecard.py", "dashboard/tests/scorecard.mjs",
    "scripts/live_cart.py", "scripts/github_demo.py", "scripts/review_cases.py",
    "scripts/reviewer_study.py", "tests/cli/test_reviewer.py", "tests/cli/test_review_study.py",
    "tests/cli/test_live_tools.py", "docs/Phase8.md", "docs/review-v1.json",
)
ENV = {
    "PATCHWORK_OFFLINE": "true",
    "PATCHWORK_FREE_ONLY": "true",
    "PATCHWORK_ENABLED_PROVIDERS": "",
    "PATCHWORK_ALLOWED_MODELS": "",
    "OPENROUTER_API_KEY": "",
    "NVIDIA_API_KEY": "",
    "GROQ_API_KEY": "",
    "GEMINI_API_KEY": "",
}


def check_env(text):
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    if sorted(lines) != sorted(f"{k}={v}" for k, v in ENV.items()):
        raise ValueError(".env.example must contain only the approved offline defaults")


def check_markdown(name, text):
    fence = None
    body = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            if fence is None:
                fence = line.strip()[3:].strip()
                body = []
            elif line.strip() == "```":
                if fence == "json":
                    try:
                        json.loads("\n".join(body))
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"{name}:{number} invalid JSON example") from exc
                fence = None
            continue
        if fence is not None:
            body.append(line)
            continue
        for link in re.findall(r"\]\(([^)]*)\)", line):
            if link.startswith(("https://", "http://", "mailto:", "#")):
                continue
            path = unquote(link.split("#", 1)[0])
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
            if target not in FILES:
                raise ValueError(f"{name}:{number} broken or unbundled file link: {link}")
    if fence is not None:
        raise ValueError(f"{name} unclosed code fence")


def collect(root):
    files = {}
    for name in sorted(FILES):
        path = root
        for part in name.split("/"):
            path = path / part
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"{name} must not use links")
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f"{name} missing or outside project")
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            raise ValueError(f"{name} is empty")
        if name.endswith(".md"):
            check_markdown(name, content)
        if name == ".env.example":
            check_env(content)
        files[name] = content.encode("utf-8")
    return files


def archive(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as bundle:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, content)
    return data.getvalue()


def checksum(data):
    return f"{hashlib.sha256(data).hexdigest()}  {NAME}\n".encode("ascii")


def build(directory, files):
    data = archive(files)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / NAME).write_bytes(data)
    (directory / (NAME + ".sha256")).write_bytes(checksum(data))


def verify(directory, files):
    data = (directory / NAME).read_bytes()
    if (directory / (NAME + ".sha256")).read_bytes() != checksum(data):
        raise ValueError("checksum mismatch")
    if data != archive(files):
        raise ValueError("archive differs from this checkout")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "build", "verify"))
    parser.add_argument("--directory", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        files = collect(ROOT)
        if args.command == "build":
            build(args.directory, files)
        elif args.command == "verify":
            verify(args.directory, files)
    except (OSError, ValueError) as exc:
        print(f"handoff: {exc}", file=sys.stderr)
        return 1
    print(f"{args.command} passed for {len(files)} handoff files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
