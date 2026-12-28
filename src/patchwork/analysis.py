"""Extract Python declarations without importing the inspected module."""

import ast
import io
import tokenize
import warnings
from pathlib import PurePosixPath
from typing import TypedDict


class Symbol(TypedDict):
    kind: str
    name: str
    start: int
    end: int


class Module(TypedDict):
    path: str
    is_test: bool
    imports: list[str]
    symbols: list[Symbol]


class SourceError(Exception):
    """A stable warning code, safe to expose in a report."""


class Declarations(ast.NodeVisitor):
    def __init__(self):
        self.imports: set[str] = set()
        self.symbols: list[Symbol] = []
        self.scope: list[str] = []
        self.in_class = False

    def visit_Import(self, node: ast.Import):
        self.imports.update(alias.name for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        self.imports.add("." * node.level + (node.module or ""))

    def definition(self, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        parent_is_class = self.in_class
        self.in_class = isinstance(node, ast.ClassDef)
        if self.in_class:
            kind = "class"
        else:
            kind = "method" if parent_is_class else "function"
            if isinstance(node, ast.AsyncFunctionDef):
                kind = "async_" + kind
        self.scope.append(node.name)
        self.symbols.append(
            Symbol(
                name=".".join(self.scope),
                kind=kind,
                start=node.lineno,
                end=node.end_lineno or node.lineno,
            )
        )
        self.generic_visit(node)
        self.scope.pop()
        self.in_class = parent_is_class

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = definition


def parse_module(path: str, data: bytes) -> Module:
    if b"\x00" in data:
        raise SourceError("binary")
    try:
        # Parser warnings can contain whole source lines. Never send them to stderr.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
                source = data.decode(encoding)
            except (SyntaxError, ValueError, LookupError) as exc:
                raise SourceError("decode_error") from exc
            tree = ast.parse(source)
        declarations = Declarations()
        declarations.visit(tree)
    except RecursionError as exc:
        raise SourceError("parse_limit") from exc
    except (SyntaxError, ValueError, OverflowError) as exc:
        raise SourceError("syntax_error") from exc

    file = PurePosixPath(path)
    return Module(
        path=path,
        is_test="tests" in file.parts[:-1]
        or file.name.startswith("test_")
        or file.name.endswith("_test.py"),
        imports=sorted(declarations.imports),
        symbols=declarations.symbols,
    )
