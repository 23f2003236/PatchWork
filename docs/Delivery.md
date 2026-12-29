# Continuous integration and delivery

**Deliverable** · a portable archive with documentation, inspector source, example, tests and tooling for the exact revision. Hosted services and releases are planned separately.

| Trigger | Checks | Delivery |
| --- | --- | --- |
| PR targeting `main` | CLI and handoff on Ubuntu and Windows, plus Docker, service and benchmark on Linux | None |
| Push to `phase-1/**` through `phase-8/**` | Same seven jobs | None |
| Push to `main` | Same checks | Upload after all seven jobs pass, then download and verify |
| Manual Actions run | Same matrix | Only for `main` |

The [workflow](../.github/workflows/handoff.yml) requests read-only repository contents, disables checkout credential persistence and pins action commits. CLI jobs install the package and run offline tests, including fake GitHub API contracts. The Linux Docker job also checks the simulated approval and draft replay across processes. No provider credentials, live inference, GitHub App keys or real PRs are used.

The Phase 6 job installs pinned Python service dependencies, runs npm ci, type-checks and builds Vue, then uses isolated PostgreSQL schemas and Celery queues for service and browser checks. The local-only browser profile runs against the built app in Chrome. The handoff includes source, migration files and the npm lockfile. Service credentials, generated bundles, state files and screenshots stay outside the archive.

## What is checked

- Required files exist within the explicit archive list. Reject missing, empty, linked or non-UTF-8 inputs.
- Inline relative Markdown file links must resolve within the bundle with exact casing. Check balanced fences and parse fenced JSON. External sites, heading anchors and rendered diagrams need separate review.
- The environment template must match the offline defaults and contain blank credentials. This check is limited to the template. It is not a repository-wide secret scanner.
- Unit tests cover negative examples and archive integrity. Build normalizes line endings, names and ZIP metadata. Verify compares both the checksum and rebuilt bytes for the checkout.

## Download and recover

1. Open [workflow runs](https://github.com/23f2003236/PatchWork/actions/workflows/handoff.yml). Select a successful main run and confirm the expected commit SHA.
2. Download `patchwork-handoff-<sha>-<attempt>` from Artifacts. Unpack the outer Actions download into a separate directory. It contains `patchwork-handoff.zip` and `patchwork-handoff.zip.sha256`.
3. From a trusted checkout of that commit run `python scripts/handoff.py verify --directory received`, replacing `received` with that directory. With only the files available, run `sha256sum -c patchwork-handoff.zip.sha256` in the download directory or compare `Get-FileHash -Algorithm SHA256 patchwork-handoff.zip` with the sidecar in PowerShell. A matching sidecar alone cannot establish provenance.
4. Extract the inner ZIP to an empty location and open [AGENTS.md](../AGENTS.md). Use a fresh Git checkout for implementation work.

The workflow requests 14 days of [artifact retention](https://docs.github.com/en/actions/tutorials/store-and-share-data). For an expired bundle, rebuild the trusted revision using [local commands](../CONTRIBUTING.md). For a failed run, inspect the first failing step, reproduce locally and correct the cause. Discard mismatched downloads. Recover older documents from a previously verified commit. Never force-push to roll back a bundle.

## Product gates

The Docker job checks the five-case pilot. A separate [Phase 7 job](Phase7.md) repeats the [held-out comparison](Evaluation.md), compares every outcome and repeats [both review policies](Phase8.md) and executes both login scenarios. The service job also checks the offline scorecard in desktop and mobile Chrome. Only sanitized study evidence is included in the bundle. No raw scenario diffs, run databases, browser screenshots or generated HTML are uploaded. Package and image builds need network access. The fixture containers run offline.
