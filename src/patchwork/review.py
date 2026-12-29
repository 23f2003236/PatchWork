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


# The exception is intentionally small. Keep the surrounding module, signatures
# and statements unchanged. No resolution of names by importing target code.
BUILTINS = {
    "abs",
    "len",
    "sum",
    "sorted",
    "min",
    "max",
    "round",
    "list",
    "tuple",
    "all",
    "any",
    "bool",
}
METHODS = {
    "str": {
        "strip",
        "lstrip",
        "rstrip",
        "lower",
        "upper",
        "casefold",
        "split",
        "startswith",
        "endswith",
        "isdigit",
        "isascii",
    },
    "dict": {"get"},
}
IMPORTS = {
    "math": {"sqrt", "ceil", "floor", "trunc", "fabs", "isfinite", "gcd"},
    "statistics": {"mean", "median", "fmean"},
    "json": {"loads", "dumps"},
}
EXPRESSIONS = (
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.BinOp,
    ast.BoolOp,
    ast.UnaryOp,
    ast.Compare,
    ast.IfExp,
    ast.Tuple,
    ast.List,
    ast.Subscript,
    ast.Slice,
    ast.operator,
    ast.boolop,
    ast.unaryop,
    ast.cmpop,
    ast.Call,
    ast.Attribute,
)


def expression_allowed(expr, fn):
    params = {
        arg.arg: arg.annotation
        for arg in (*fn.args.args, *fn.args.posonlyargs, *fn.args.kwonlyargs)
    }
    if set(params) & (BUILTINS | METHODS.keys()) or fn.name in BUILTINS | METHODS.keys():
        return False
    nodes = list(ast.walk(expr))
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    if (
        not calls
        or len(calls) > 4
        or not any(isinstance(n, ast.Name) and n.id in params for n in nodes)
    ):
        return False
    for n in nodes:
        if not isinstance(n, EXPRESSIONS):
            return False
        if isinstance(n, ast.Call):
            if n.keywords or any(isinstance(a, ast.Starred) for a in n.args):
                return False
            if isinstance(n.func, ast.Name):
                if n.func.id not in BUILTINS:
                    return False
            elif isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
                annotation = params.get(n.func.value.id)
                if not isinstance(annotation, ast.Name) or n.func.attr not in METHODS.get(
                    annotation.id, ()
                ):
                    return False
            else:
                return False
        if isinstance(n, ast.Attribute) and not any(c.func is n for c in calls):
            return False
        if (
            isinstance(n, ast.Name)
            and n.id not in params
            and not any(c.func is n for c in calls)
        ):
            return False
    return True


def eligible_change(before, after, files):
    trees = [ast.parse(data) for data in (before, after)]
    functions = []
    for tree in trees:
        if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
            return False
        fn = tree.body[0]
        if (
            fn.decorator_list
            or fn.args.defaults
            or fn.args.vararg
            or fn.args.kwarg
            or any(fn.args.kw_defaults)
            or getattr(fn, "type_params", None)
        ):
            return False
        functions.append(fn)
    old, new = functions
    if len(old.body) != len(new.body):
        return False
    pairs = [
        (a, b) for a, b in zip(old.body, new.body, strict=True) if ast.dump(a) != ast.dump(b)
    ]
    if len(pairs) != 1:
        return False
    prev, current = pairs[0]
    if type(prev) != type(current):
        return False
    if isinstance(current, ast.Return) and current.value is not None:
        if any(
            not isinstance(s, ast.Return)
            and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
            for s in new.body
        ):
            return False
        allowed = expression_allowed(current.value, new)
    elif isinstance(current, ast.ImportFrom):
        if (
            current.level
            or len(current.names) != 1
            or len(prev.names) != 1
            or current.names[0].name not in IMPORTS.get(current.module, ())
            or not current.names[0].asname
            or current.names[0].asname != prev.names[0].asname
        ):
            return False
        if any(current.module in path.removesuffix(".py").split("/") for path in files):
            return False
        # Only replace a direct local binding whose sole consumer calls it on an argument.
        alias = current.names[0].asname
        params = {a.arg for a in new.args.args}
        refs = [n for n in ast.walk(new) if isinstance(n, ast.Name) and n.id == alias]
        tail = new.body[-1]
        call = tail.value if isinstance(tail, ast.Return) else None
        allowed = (
            len(refs) == 1
            and isinstance(call, ast.Call)
            and call.func is refs[0]
            and len(call.args) == 1
            and not call.keywords
            and isinstance(call.args[0], ast.Name)
            and call.args[0].id in params
            and alias not in params
        )
    else:
        return False
    new.body[new.body.index(current)] = prev
    return allowed and ast.dump(old) == ast.dump(new)


def review(root, files, excerpts, plan, submitted, checks, base, attempt, *, legacy=False):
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
        if after[1] - before[1] and (
            legacy or not eligible_change(files[path], data, files.keys() | changed.keys())
        ):
            flag("NEW_IMPORT_OR_CALL", path, line)
        if after[2] - before[2]:
            flag("CONSTANT_RETURN", path, line)
    for edit in validated.edits:
        if re.search(r"#\s*(noqa|type:\s*ignore|ruff:)", edit.after, re.IGNORECASE):
            flag("CHECK_SUPPRESSION", edit.path, edit.start)
    return {"passed": not findings, "findings": findings, "patch_sha256": patch["patch_sha256"]}
