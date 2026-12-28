# Phase 1 · Read-only repository inspection

**Status** · implemented in `patchwork-inspect` 0.1.0. [Install and test](../CONTRIBUTING.md) before running the examples.

**Outcome** · a developer can locate likely source files and tests from a short issue without running project code.

## CLI contract

```text
patchwork inspect --repo PATH [--query TEXT] [--top-k N] [--json]
```

- Python 3.12+, standard library at runtime. Package in `src/patchwork/` with a `pyproject.toml` entry point. Use `argparse`, `pathlib`, `tokenize` and `ast` where useful. Keep scanning, parsing, ranking and presentation independently testable.
- Require a readable directory. A Git checkout is optional. Use POSIX-style paths relative to that directory in output. Default K is 10, range 1–100. An omitted query gives inventory only. Reject an explicitly empty or tokenless query.
- Default text output summarizes counts, matches and warnings. `--json` writes one UTF-8 object plus newline to stdout. Keep diagnostics on stderr. Exit 0 for complete or partial inventory, 2 for argument/root errors and 1 for fatal internal errors. No traceback for expected input errors.
- No project imports, code execution, subprocesses, network, model calls, environment file loading, caches or writes under the target. No source bodies or absolute paths in reports.

## Inventory and limits

1. Reject a symlink or junction as the supplied root. Resolve once and traverse in sorted relative path order. Skip symlinks, junctions, special files and paths outside the root. Recheck before reading. Only use stable local trees during P1. Concurrent adversarial filesystem changes are outside its supported scope.
2. Prune dot directories, `__pycache__`, `venv`, `node_modules`, `dist`, `build` and `site-packages`. Ignore hidden files and non-`.py` names. Count exclusions implicitly. Do not enumerate ignored contents in warnings.
3. Cap candidate files at 2,000, individual files at 512 KiB and cumulative reads at 20 MiB. Check sizes and bound reads. On total budget exhaustion, stop and set `truncated`. Skip oversized files with a warning. Never parse partial files.
4. Decode with Python source encoding rules. Preclude binary/NUL input. Catch decode, syntax, recursion and I/O failures per file. Return stable warning codes with relative paths, never raw exception text containing source. Use small trusted fixtures for parser tests.
5. Emit one record per successfully parsed file. Collect classes, methods, functions and async functions in source order, with qualified names and one-based inclusive AST line numbers. Imports are sorted unique module strings, preserving relative dots. Record `from . import x` as `.`. Do not resolve modules by importing them.
6. Flag tests under a `tests` path component or matching `test_*.py` or `*_test.py`. Sort file and warning arrays by path then code. No timestamps, local root or random IDs.

## Reproducible scoring

Split paths, symbol names, imports and query into case-folded ASCII alphanumeric tokens using `[a-z0-9]+` after case folding. Deduplicate terms. For each distinct query token in a file, add **4** for an exact symbol token match, **2** for a path token and **1** for an import token. Count a token at most once per category. List reasons as `category:token` in lexical order. Include only positive scores, sorted by descending score then ascending path. Apply K to matches only. No semantic inference or source-body search in this milestone.

## Golden example

Fixture files are `app/auth.py` containing `def login(): pass` and `tests/test_login.py` containing `from app.auth import login` on line 1 and `def test_login(): pass` on line 2. Query `login auth` with K = 2 should produce the following object.

```json
{
  "schema_version": 1,
  "truncated": false,
  "files": [
    {
      "path": "app/auth.py",
      "is_test": false,
      "imports": [],
      "symbols": [{"kind": "function", "name": "login", "start": 1, "end": 1}]
    },
    {
      "path": "tests/test_login.py",
      "is_test": true,
      "imports": ["app.auth"],
      "symbols": [{"kind": "function", "name": "test_login", "start": 2, "end": 2}]
    }
  ],
  "matches": [
    {"path": "tests/test_login.py", "score": 7, "reasons": ["import:auth", "path:login", "symbol:login"]},
    {"path": "app/auth.py", "score": 6, "reasons": ["path:auth", "symbol:login"]}
  ],
  "warnings": []
}
```

Allowed symbol kinds are `class`, `function`, `async_function`, `method` and `async_method`. Warning shape is `{"path":"bad.py","code":"syntax_error"}`. Other codes are `decode_error`, `binary`, `too_large`, `io_error` and `parse_limit`. Report total truncation with the top-level flag.

## Acceptance matrix

| Case | Expected evidence |
| --- | --- |
| Golden pair, repeated terms, mixed case, K = 1 | Exact scores above, no duplicate points, only first match returned for K = 1 |
| Same tree copied elsewhere, equal scores, no query | Byte-stable JSON across roots, lexical ties, empty matches for inventory |
| Empty project and malformed neighbor | Empty arrays for empty project, valid neighbors and warning for bad module |
| Async methods, nested classes, relative imports | Qualified names, correct spans and preserved relative dots |
| Excluded directory, link out, junction, oversized file | No external contents read, expected warning only for eligible oversized files |
| Top-level sentinel side effect and network disabled | Sentinel absent, target hashes unchanged, command succeeds offline |
| Missing root, bad K, tokenless query | Exit 2, concise stderr and empty stdout |
| Budget crossed and unreadable file | Deterministic truncation or warning without a crash |

The installed-command tests compare the JSON example above with `examples/login`. Inventory tests use temporary directories, small injected budgets, simulated permission failures and platform-aware link checks. GitHub Actions runs both suites on Windows and Linux.

## Limits of interpretation

The parser uses the running Python interpreter's grammar. A newer Python syntax can produce a warning on an older interpreter. Definitions and imports are syntactic, including those in conditional branches. The tool does not follow dynamic imports or evaluate decorators. Classify hits as candidates for manual inspection. Review `warnings` and `truncated` even after exit 0.
