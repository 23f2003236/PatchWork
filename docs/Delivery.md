# Continuous integration and delivery

**Deliverable** · a portable archive with documentation, inspector source, example, tests and tooling for the exact revision. Hosted services and releases are planned separately.

| Trigger | Checks | Delivery |
| --- | --- | --- |
| PR targeting `main` | Ubuntu with Python 3.12 and Windows with 3.13 | None |
| Push to `phase-1/**`, `phase-2/**` or `phase-3/**` | Same matrix plus Linux sandbox | None |
| Push to `main` | Same matrix plus Linux sandbox | Upload after all five jobs pass, then download and verify |
| Manual Actions run | Same matrix | Only for `main` |

The [workflow](../.github/workflows/handoff.yml) requests read-only repository contents, disables checkout credential persistence and pins action commits. Separate CLI jobs install the package, run offline unit and integration tests and smoke-test the installed command on the login fixture. Only package setup may need a build dependency download. No provider keys or live inference are used.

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

## Future gates

The Linux Docker job builds a pinned runner image from `sandbox/` and checks actual isolation, timeout cleanup, successful repair and exhausted attempts. It runs alongside the CLI and handoff matrix. Image building needs package and registry access. Test containers run without external networking. Later add migrations, frontend builds and a staging smoke test before hosted deployment.
