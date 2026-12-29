# Decision record

These are accepted design defaults for the initial roadmap. Supersede a decision with a new ID, the evidence that changed it and links to affected contracts.

| ID | Choice and rationale | Cost and revisit trigger |
| --- | --- | --- |
| D01 | Prove local Python inspection before building a dashboard. This isolates search quality from provider availability. | GitHub users wait until P5. Revisit once the P1 acceptance matrix passes. |
| D02 | Use AST and transparent term scoring first. Keep raw code out of reports. | Misses synonyms and dynamic dispatch. Measure localization misses before adding embeddings or pgvector. |
| D03 | Separate model reasoning from deterministic side effects. Start with one model-driven loop. Compare specialized roles on identical tasks. | More contracts and fixtures. Add parallelism only when measured gains justify calls and complexity. |
| D04 | Support four opt-in, free-only providers with offline defaults. Selection depends on cost eligibility, privacy, capability and remaining budget. | Some runs block. Revisit route eligibility whenever provider terms or account settings change. |
| D05 | Deliver a versioned handoff through GitHub Actions on main. Defer service deployments until a runnable artifact and target exist. | The bundle has no live application. Add product gates as each component becomes testable. |
| D06 | Build `patchwork-inspect` with pinned setuptools 80.9.0, a `src` layout and a `patchwork` console script. Test the installed distribution with unittest. | Build isolation may need a package download. Runtime and tests use the standard library. Revisit when the provider layer adds dependencies. |

## D07 · Phase 2 proposal boundary

The caller chooses the editable paths. The model proposes exact line replacements and the application computes the unified diff from disposable copies. This preserves the inspected bytes and prevents a model from introducing filesystem operations. The trade-off is a smaller scope than arbitrary patch application. Add new-file support only with a separate policy for regression tests.

## D08 · Provider access

Use standard-library HTTPS for the four fixed adapters and inject a fake transport in tests. Live mode requires explicit per-prompt, per-key and per-route review. This allows offline development while retaining manual responsibility for current billing and public-data permission. See [provider policy](Providers.md).

## D09 · Independent Docker checks

Only the trusted runner image receives dependencies. Each check gets a fresh, bounded Python snapshot over stdin. Requiring cgroup v2 and a fixed set of tools limits supported projects. The isolation avoids cross-check filesystem state and keeps the checkout and Docker socket out of the container.

## D10 · Test-guided repair

The controller requires an independent regression with an exact assertion message. It retries simple return operators or accepts offline replacement responses. It starts over from the same bytes and requires the same test identities on every attempt. The three-attempt cap includes rejected edits. Broader model-driven correction would need a separately reviewed data and budget policy.

## D11 · Local recovery

Use synchronous LangGraph checkpoints with a per-run SQLite writer lock and effect journal. Hash the exact inputs and installed source. Reconstruct candidate bytes locally instead of storing code in graph state. A missing outcome after a reserved Docker operation blocks replay. This prioritizes avoiding duplicate execution at the cost of manual recovery for ambiguous crashes. P6 requires a service-level lease and database.

## D12 · Controlled review comparison

The loop and graph share verification steps, check order and repair limits. A separate rule-based reviewer examines the graph candidate and evidence. A five-case paired pilot uses fixed responses and hidden examples, so it measures these controls on owned fixtures with no dependence on provider availability. Revisit semantic review and broader claims with held-out cases in P7.

## D13 · Local approval and publication

Use one destination per trusted run. Preview binds the actor, installation, target repository, base commit, scoped Python snapshot, exact output files and reviewed evidence. Authorization lasts 15 minutes and depends on a review at most 24 hours old. The separate publish action rechecks access. Use a selected installation and a single-repository token. The default simulator uses the same decision and publication state machine. A real installation needs a separately authorized demonstration.

## D14 · Recover ambiguous GitHub writes

Commit intent before each group of remote effects. Reserve a deterministic branch and create it only once. Reconcile an interrupted branch or draft using the recorded commit and revision marker. A missing response may require manual recovery. This favors preventing duplicate submissions over silently retrying an ambiguous operation. See [recovery cases](Phase5.md).

## D15 · Local operations service

PostgreSQL owns task transitions, immutable decisions, evidence references and event order. The outbox retries lost Celery deliveries. A leased worker checks its identity before recording progress. Keep the established local SQLite checkpoint and effect ledger per run to avoid duplicating completed Docker checks. This limits recovery to workers sharing a trusted filesystem.

## D16 · Offline workspace

The Vue client and API share a loopback origin. The first profile is a trusted local account with access to six controlled Python fixtures. Every demo run passes through the same queue and Docker gates. Use a separate, uniquely named test schema for browser verification. Live model calls and real GitHub publishing stay disabled. See the [service guide](Phase6.md).

## D17 · Paired offline measurement

Freeze [heldout-v1](Evaluation.md) by content, including candidate replies. Run both arms only after every reference passes preflight. Keep the pilot, login development case and hidden acceptance separate. The fixed schedule avoids network availability confounds. Record all scheduled failures.

## D18 · Review and delivery after evaluation

Keep the reviewer unchanged for this measurement. Eleven loop-only wins were blocked on an identical patch by the import and call rule. Four additional blocked cases also failed hidden tests in the loop. Any relaxation needs independent safety controls and new cases. Deliver an offline scorecard with the [release review](Phase7.md). Live publishing remains a separate decision.

## D19 · Evaluate reviewer decisions on the same artifact

The default reviewer now permits a narrow, syntax-checked exception for data transformations. Bind the policy to the workflow checkpoint. Replay the original studies under their original policy. Compare reviewers on a new frozen split after visible verification. The [paired experiment](Phase8.md) shows more correct acceptances with a higher false acceptance count. Keep approval mandatory and prioritize independent semantic tests.

## D20 · Separate live validation from routine operation

Use a prompt-pinned, owner-interactive cart check with independent free accounts and no credential persistence. For the single approved draft use a selected GitHub App installation, a separate authenticated maintainer, a Windows-protected credential store and explicit revision approval. CI and dashboard remain offline. A dashboard read interrupted on reload may retry once. Browser writes are never retried by that code.

## Decisions still open

- Select specific model IDs after P2 account checks and adapter probes. A screenshot cannot establish a permanent free route.
- Choose runner isolation for untrusted public projects before offering hosted execution. Local demo fixtures come first.
- Choose hosting, retention periods, project license and release policy with the owner before distribution beyond this repository.
