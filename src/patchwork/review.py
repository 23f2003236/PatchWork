"""Independent evidence and static diff review, without executing or importing the target."""

import ast
import json
import re
from collections import Counter
from dataclasses import asdict

from .contract import digest
from .proposal import parse_plan, preview_patch
from .verification import fingerprint


def structure(data):
    signatures = []
    imports_and_calls = Counter()
    constants = Counter()
    for node in ast.walk(ast.parse(data)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            signatures.append(
                (
                    type(node).__name__,
                    node.name,
                    ast.dump(node.args),
                    ast.dump(node.returns) if node.returns else None,
                    [ast.dump(x) for x in node.decorator_list],
                )
            )
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Call)):
            imports_and_calls[ast.dump(node)] += 1
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant):
            constants[ast.dump(node)] += 1
    return signatures, imports_and_calls, constants


def review(root, files, excerpts, plan, submitted, checks, base, attempt):
    findings = []

    def flag(code, path="", line=0):
        findings.append({"severity": "blocking", "code": code, "path": path, "line": line})

    # Revalidate the proposed operations and independently rebuild the exact bytes.
    validated = parse_plan(json.dumps(asdict(plan)), excerpts)
    changed = {}
    patch = preview_patch(validated, excerpts, root, patched=changed)
    if (
        submitted != patch
        or patch["patch_sha256"] != attempt["patch_sha256"]
        or digest(patch["diff"].encode()) != attempt["patch_sha256"]
        or fingerprint({**files, **changed}) != attempt["snapshot_sha256"]
    ):
        flag("REVISION_MISMATCH")
    results = attempt["checks"]
    if [(r["check"], r["outcome"]) for r in base] != [(c, "PASS") for c in checks] + [
        ("regression", "EXPECTED_FAILURE")
    ] or [(r["check"], r["outcome"]) for r in results] != [
        (c, "PASS") for c in ["regression", *checks]
    ]:
        flag("INCOMPLETE_EVIDENCE")
    elif any(
        base_row["suite"] != current["suite"]
        for base_row in base
        for current in results
        if base_row["check"] == current["check"]
        and current["check"] in {"pytest", "regression"}
    ):
        flag("SUITE_CHANGED")
    for path, data in changed.items():
        line = next(edit.start for edit in validated.edits if edit.path == path)
        before = structure(files[path])
        after = structure(data)
        if before[0] != after[0]:
            flag("INTERFACE_CHANGE", path, line)
        if after[1] - before[1]:
            flag("NEW_IMPORT_OR_CALL", path, line)
        if after[2] - before[2]:
            flag("CONSTANT_RETURN", path, line)
    for edit in validated.edits:
        if re.search(r"#\s*(noqa|type:\s*ignore|ruff:)", edit.after, re.IGNORECASE):
            flag("CHECK_SUPPRESSION", edit.path, edit.start)
    return {"passed": not findings, "findings": findings, "patch_sha256": patch["patch_sha256"]}
