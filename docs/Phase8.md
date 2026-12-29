# Phase 8 · Review decisions and live cart demo

[Draft #1](https://github.com/23f2003236/PatchWork/pull/1/files) shows the entire change. A line item with three units priced at 100 previously returned 103. Multiplying the unit price by quantity returns 300. Three independent live proposals produced the exact reference patch. The separately reviewed and verified reference was used for the draft. No generated response was executed directly.

## Did the reviewer improve?

We measured the old and updated reviewer on the same 30 new candidates. Both saw identical visible check results and patch bytes. The updated reviewer made seven more correct decisions. **It also let five more incorrect patches through.** Human review remains mandatory.

| Decision on one patch | Legacy | Updated |
| --- | ---: | ---: |
| Correct overall | 15/30 (50.0%) | 22/30 (73.3%) |
| Accepted a valid fix | 2/15 | 14/15 |
| Incorrectly blocked a valid fix | 13/15 | 1/15 |
| Correctly rejected an invalid or out-of-policy fix | 13/15 | 8/15 |
| Accepted an incorrect or out-of-policy fix | 2/15 | 7/15 |
| Blocked explicit policy controls | 7/7 | 7/7 |
| Accepted a semantic error | 2/8 | 7/8 |

The [updated reviewer](../src/patchwork/review.py) still reconstructs the patch and checks suite, revision and signature identities. Its new exception applies to a single-function module with one changed statement. It permits limited built-ins such as `len` and `sum`, selected methods on annotated string or dictionary parameters, and targeted standard-library import corrections that retain the existing local alias. Dynamic calls, unknown receivers, changed aliases and shadowing are outside the exception. Type annotations and local AST inspection cannot prove runtime behavior. No policy can skip human approval.

For example, a valid conversion to a tuple now reaches review. So does a wrong use of `len` for counting unique values. The latter works for the visible distinct inputs and fails on duplicates. A valid chain of two string methods remains blocked. An improvement in total accuracy is insufficient evidence for unattended use. The next experiment should test independent edge cases for semantic mistakes before approval.

### Reproduction

Use [CLI setup](../CONTRIBUTING.md) with the trusted Docker engine. These commands do not use live services.

```sh
docker build --tag patchwork-checks:0.3 sandbox
python -m scripts.reviewer_study --compare docs/review-v1.json
```

- The [new manifest](../scripts/review_cases.py) freezes issues, candidates, references, labels and tests by digest. Names and snapshots cannot overlap with the pilot or heldout-v1. The [study](../scripts/reviewer_study.py) validates all 30 bases and references before scheduling. Each candidate must pass visible verification in one attempt.
- Both reviewers inspect each candidate in alternating order. Only afterward does the scorer run hidden acceptance in a fresh container. A valid candidate needs both hidden success and compliance with the predeclared policy. The seven negative controls cover logging, check suppression, mutation and indirect calls. Unscored candidates stay in the denominator and fail the audit.
- [Recorded results](review-v1.json) include patch hashes, both decisions and findings, hidden outcomes and timings. Elapsed time covers shared verification and scoring. The comparison ignores host-specific evidence hashes and wall time. The 60 decisions are paired on 30 synthetic patches. These figures cannot be compared directly to the [Phase 7 task success rates](Evaluation.md). That benchmark still uses the original reviewer.
- One cart prompt tests integration only. It cannot rank provider quality or predict success on arbitrary repositories.

## Live provider results

The public prompt digest was `a614079b40738510e927365afe9fccc151e6c190c09275a2766cc886325ab7dd`. The exact matching patch SHA-256 was `39cdfcce312138b3decc33590b934d2bc0364b09e72cf7571cc8713d5ceae64c`.

| Route | Observed response | Proposal |
| --- | --- | --- |
| Groq · openai/gpt-oss-120b | HTTP 200 | Exact match |
| Gemini · gemini-3.1-flash-lite | HTTP 200 | Exact match |
| NVIDIA · nvidia/nemotron-3.5-lightning-30b-a3b | HTTP 200 | Exact match |
| OpenRouter · google/gemma-4-31b-it:free and z-ai/glm-5.3:free | HTTP 429 after bounded retries | Rate limited, no validated proposal |

The original NVIDIA Llama endpoint returned 410 and the alternate Gemma endpoint returned 404. The owner selected another developer model. No paid fallback was enabled. Eligibility was confirmed by the owner. Account invoices were not independently audited.

For an explicitly authorized manual rerun, use `python scripts/live_cart.py` with Tk available. Review the prompt, account terms and exact model choices, enter only approved keys and check the consent box. Empty fields are skipped. Each route has its own isolated gateway. The window clears the fields on submission. Keys stay in memory. The local result in `dist/live-cart.json` contains status, counts and hashes only. The optional `--retry` window writes `dist/live-retry.json` for NVIDIA and OpenRouter. Respect cooldowns. Review [free route limits and data terms](Providers.md) before each use. CI uses fake replies exclusively.

## GitHub App acceptance

The owner installed a private App on the selected repository and authorized the maintainer identity. The [Windows helper](../scripts/github_demo.py) supports the [GitHub manifest flow](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest) and [user authorization](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app). The script fixes the target to `23f2003236/PatchWork`, branch `phase-7/evaluate`, prefix `examples/cart`.

- The snapshot matched base `19c216285e0c3a053601e36c1ace14d1a7d67945`. Docker reproduced the assertion before the edit. Regression, two existing tests, Ruff, mypy and independent review passed on attempt one.
- The owner approved revision `501f21589554a2e1ead5189581d220e06be5bff2b57d8c12df7f1e0cf769a436`. The App created [draft #1](https://github.com/23f2003236/PatchWork/pull/1) at commit `8ba7389470b8c543e9d40e31cde1ea8d8e55571c`. Replay returned the same URL. GitHub confirmed one open draft for the head, one changed file, one addition and one deletion. No merge.
- The one-time authorization is spent. Do not publish another draft as a regression check. For a separately authorized installation, use Windows with `python -m pip install pywin32==312`, then `python scripts/github_demo.py setup`. The registration page binds 127.0.0.1 port 8787 for up to 30 minutes. Only select the intended repository. The setup page cannot publish.
- The helper stores the App key, client secret and user token protected by Windows DPAPI under `%LOCALAPPDATA%/Patchwork/cart-app.dpapi`. Anyone acting as the same Windows user can use those credentials. Never copy them into the repo, a CI job, the browser console or chat. Reauthorize an expired token using setup. To retire access, revoke user authorization, uninstall the App, invalidate the private key in GitHub settings and remove the local credential file. Removing only the local file does not revoke permissions.
- The helper takes `verify` and `preview` with a fresh `--run-id`. Only after explicit review may the owner give separate `approve` and `publish` actions with the identical `--revision`. The [publication contract](Phase5.md) governs freshness, replay and recovery. The dashboard remains simulation-only.
