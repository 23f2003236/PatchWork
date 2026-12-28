# Phase 2 · Propose a patch

Version 0.2.0 adds `patchwork propose`. A proposal is a candidate change. It carries no claim of behavioral correctness or human approval.

## Reproduce the demo

[Install the package](../CONTRIBUTING.md) from the selected checkout. Use the same task and paths in each command.

```sh
patchwork inspect --repo examples/cart --query "item total"
patchwork propose --repo examples/cart --task "Fix item total" --file pricing.py --preview
patchwork propose --repo examples/cart --task "Fix item total" --file pricing.py --response examples/cart-response.json --json
```

[The example](../examples/cart/pricing.py) adds two values where the requirement calls for multiplication. [The saved response](../examples/cart-response.json) supplies a synthetic summary, acceptance criteria and a line replacement. The replay goes through the same validator as an online response. The CLI never runs either version of the file.

| Mode | Result |
| --- | --- |
| No mode | `BLOCKED` with `OFFLINE` after context preparation, even with keys set |
| `--preview` | Local prompt and its SHA-256 fingerprint, for inspection before deciding what to share |
| `--response PATH` | Local JSON response, no HTTP access, zero model requests |
| `--approval PATH` | Explicit request for [reviewed public-demo inference](Providers.md). Offline and free-only policy still apply. |

Use one mode at a time. Exit 0 means a preview or proposal, 2 indicates bad arguments or root, 3 means a policy or validation stop, and 1 indicates an unexpected failure. Use `--json` for automation. A blocked response includes `status` and `reason` and contains no raw provider error.

## Context and edit contract

1. Start with the Phase 1 inspection results. Repeat `--file` to select one to three existing Python paths. Use exact case, relative POSIX paths, simple ASCII names and the target root. The inspector captures only selected file bytes during its bounded scan. Excluded, unreadable, unparsed or unavailable files cannot be proposed for editing.
2. Use a task of at most 1,000 characters. For each file the excerpt starts up to five lines before the declaration with the most matching query tokens. With no matching declaration it begins at line one. Include up to 60 lines per file and 12,000 UTF-8 bytes in the prompt. Known sensitive lines are masked. This is a heuristic. Review every excerpt and never authorize private code or personal data.
3. Require one nonempty summary, one to eight acceptance criteria and one to six edits. Each edit cites a path, inclusive one-based start and end, exact `before`, proposed `after` and a reason. Each replacement is at most 40 lines and 4,096 characters per side. Match indentation exactly, use LF between lines and omit the trailing newline. Reject extra fields, duplicate keys, hidden control characters, stale text, overlapping edits and paths outside the excerpt.
4. Apply edits from the bottom up on disposable copies of the captured bytes. A private temporary directory must be available outside the target. Reparse the changed files and produce a unified diff of at most 16 KiB. Tests, common policy files, hidden files and setup scripts are excluded. No add, delete, rename, shell command, project import, dependency installation or Git operation is available to a model.
5. The JSON result includes `verified: false`, provider, model, outbound request count, budget accounting, typed plan, per-file `base_sha256`, `diff` and `patch_sha256`. The patch digest covers the exact UTF-8 bytes of the JSON diff value. Base fingerprints refer to captured file contents, independent of Git history. Discard the proposal if the working files have since changed.

## Limitations

- Use a stable trusted local tree and a trusted Python environment. Patch input must be UTF-8 text without a BOM, with consistent LF or CRLF and a final newline. Inspection supports more encodings than proposal generation.
- Path rules and pattern matching cannot establish that a selected file is safe to disclose. Review the task, source, destination and account before any live run. Local JSON reports and diffs can contain sensitive code.
- An AST parse establishes syntax only. A syntactically valid patch can change behavior or contain unsafe code. Inspect the diff manually. Phase 3 will address isolated verification. Phase 2 has no write-back command.
- Remote adapters have synthetic contract tests. No real account, quota, billing status, model quality or live availability has been verified.

## Acceptance evidence

[Proposal tests](../tests/cli/test_proposal.py) cover replay, actual temporary copies, cleanup, protected paths, exact context, redaction, syntax failure, CRLF and multi-file edits. [Provider tests](../tests/cli/test_providers.py) exercise all four routes with fake responses, approval revocation, retry limits and budget failures. See the [task ledger](../Task.md) for run results.
