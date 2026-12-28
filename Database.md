# Database design

**Local implementation** · [Phase 4](docs/Phase4.md) uses a SQLite database per run for LangGraph checkpoints and the effect ledger. A second SQLite file holds a writer transaction for the duration of an invocation. The `effects` table stores a unique slot, request digest, nullable result JSON and checksum. A null result is an unresolved operation.

[Phase 5](docs/Phase5.md) adds a singleton `receipt` row with the first verified evidence digest and Unix timestamp. A singleton `publication` row holds the frozen revision, actor and target metadata, decision, timestamps, publication stage, branch, commit and confirmed draft metadata in JSON. Every external operation has a durable pending state before submission. The `demo` table stores only simulated branch, commit and draft number. No private keys, access tokens, source blobs or raw GitHub responses belong in these tables. Protect this local store from untrusted writers.

**Phase 6** · [Identity migration](service/migrations/versions/001_identity.py) and [run migration](service/migrations/versions/002_runs.py) implement the local PostgreSQL profile. The logical model below also describes future hosted requirements. Run `python -m service.launch` from the [setup guide](docs/Phase6.md) to initialize or upgrade. Migrations are forward-only.

Local actors use high-entropy bearer tokens stored as digests. GitHub IDs may be null. `repository_access` restricts individual grants and the requester owns each task. A task has one run. A fresh attempt at a closed run requires a new task. The outbox contains IDs and event kind only. The run version is the event sequence. A worker reserves a lease for 90 seconds and renews at verification boundaries. Revision references share a private JSON evidence artifact outside PostgreSQL. A separate per-thread SQLite database retains LangGraph state and the Docker journal. Workers therefore need the same trusted host filesystem. Approval creates a second outbox entry. Simulation records a branch and commit fingerprint and leaves the real PR number empty.

## Relationships

```mermaid
erDiagram
    USERS ||--o{ INSTALLATION_ACCESS : holds
    INSTALLATIONS ||--o{ INSTALLATION_ACCESS : grants
    INSTALLATIONS ||--o{ REPOSITORIES : includes
    REPOSITORIES ||--o{ TASKS : targets
    USERS ||--o{ TASKS : requests
    TASKS ||--o{ RUNS : executes
    RUNS ||--o{ EVENTS : records
    RUNS ||--o{ REVISIONS : produces
    RUNS ||--o{ ARTIFACTS : stores
    RUNS ||--o{ INVOCATIONS : measures
    REVISIONS ||--o| APPROVALS : receives
    USERS ||--o{ APPROVALS : decides
    REVISIONS ||--o| PUBLICATIONS : publishes
    EVALUATIONS ||--o{ EVALUATION_CASES : contains
    RUNS ||--o| EVALUATION_CASES : measures
```

## Logical schema

Use UUID primary keys (`id`) unless a composite key is listed. Use UTC `timestamptz` for timestamps, `bigint` for GitHub numeric identifiers, text for Git object IDs and constrained enums for states. Required fields are non-null except where marked `?`. Include `created_at` on all entities and `updated_at` on mutable rows. References below are foreign keys.

| Entity | Main fields | Constraint or query path |
| --- | --- | --- |
| users | github_user_id, login, disabled_at? | Unique github_user_id. Login can change. |
| installations | github_installation_id, account_id, suspended_at? | Unique github_installation_id |
| installation_access | installation_id, user_id, role, checked_at | Composite PK (installation_id, user_id). Revalidate remote rights before writes. |
| repositories | installation_id, github_repo_id, full_name, default_branch, removed_at? | Unique (installation_id, github_repo_id) |
| tasks | repository_id, requester_id, issue_ref?, request_text, base_ref, request_key, request_digest | Unique (requester_id, request_key). Index (repository_id, created_at). |
| runs | task_id, thread_id, base_sha, status, attempt, version, lease_until?, lease_owner?, stop_code?, finished_at? | Unique thread_id. Attempt 0–3. Partial unique active run per task. |
| events | run_id, seq, kind, payload, emitted_at | Composite PK (run_id, seq). Append only, sanitized JSON payload. |
| revisions | run_id, number, patch_digest, evidence_digest, diff_artifact_id, review_artifact_id? | Unique (run_id, number). Freeze before approval. |
| artifacts | run_id, kind, storage_key, sha256, bytes, expires_at? | Unique storage_key. Index expiry. Reject negative sizes. |
| invocations | run_id, stage, tool?, provider?, model?, input_tokens?, output_tokens?, latency_ms, outcome | Index (run_id, stage). Missing usage stays null. |
| approvals | revision_id, user_id, decision, base_sha, patch_digest, evidence_digest, decided_at | Unique revision_id. Only approve or reject. Immutable. |
| publications | revision_id, repository_id, branch, commit_sha?, pr_number?, url?, state | Unique revision_id and (repository_id, branch). Unique known PR per repository. |
| evaluations | suite_version, strategy, config_digest, code_sha | Reproducible experiment metadata |
| evaluation_cases | evaluation_id, case_key, repetition, run_id, outcome | Composite PK (evaluation_id, case_key, repetition). Unique run_id. |
| outbox | run_id, effect_key, kind, payload, delivered_at? | Unique effect_key. Index pending deliveries. |
| webhook_deliveries | delivery_id, event_type, processed_at? | GitHub delivery ID as PK for replay detection |

## Invariants for the local and hosted profiles

- Scope every read and write through the repository and active installation membership. Check the individual repository grant too. Revocation stops new actions. Restrict approval to an authorized maintainer.
- Require artifact references to belong to the revision's run via composite foreign keys. Enforce publication repository equality with the task in the write transaction. Never accept a client-supplied storage key.
- In one transaction lock the run, check expected version, validate the [transition](docs/Architecture.md), increment version, append the next ordered event and enqueue any required outbox message. A rollback leaves all unchanged.
- Accept an approval only while waiting on the current revision. Compare its base SHA, patch and evidence digests. Serialize competing decisions. Identical retries may return the stored result. Conflicts must fail.
- Reserve a publication row and deterministic branch before GitHub writes. After timeout inspect remote state. Record a confirmed draft URL before completing. Unexpected branch contents block publication.
- Keep LangGraph tables in a separate schema. Thread IDs link to runs. Store immutable artifacts outside PostgreSQL. Never persist access tokens, API keys, complete prompts or raw environment dumps here.

## Migration and recovery checklist

1. Apply the versioned Alembic migrations to an empty schema or existing identity schema. Keep a tested backup of PostgreSQL and private run files before rollout.
2. Test upgrade on an empty database and on seeded prior state. Exercise duplicate requests, concurrent decisions, stale leases, revoked grants, event replay and two tenants with overlapping names.
3. Roll back incompatible deployments using a tested backup or forward repair. Avoid destructive downgrades on live evidence. Validate counts, outstanding effects and thread references after restore.
4. Expire temporary workspaces immediately after execution. Configure retention before hosting. Delete expired artifacts and redact related payloads according to policy. If required evidence is gone, block publication and request a new run.
