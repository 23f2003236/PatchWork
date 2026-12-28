"""Runs, decisions, recoverable dispatch and evidence."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
    CREATE TABLE tasks (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), requester_id uuid NOT NULL REFERENCES users,
      repository_id uuid NOT NULL REFERENCES repositories, request_text text NOT NULL, base_ref text NOT NULL,
      request_key text NOT NULL, request_digest text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE(requester_id,request_key), UNIQUE(id,repository_id)
    );
    CREATE INDEX tasks_repo ON tasks(repository_id,created_at DESC);
    CREATE TABLE runs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), serial_no bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
      task_id uuid NOT NULL UNIQUE, repository_id uuid NOT NULL, thread_id uuid UNIQUE NOT NULL DEFAULT gen_random_uuid(),
      base_sha text NOT NULL, attempt int NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 3),
      status text NOT NULL DEFAULT 'QUEUED' CHECK(status IN ('QUEUED','VERIFYING','WAITING_APPROVAL',
        'APPROVED','PUBLISHING','SIMULATED','REJECTED','CANCELLED','BLOCKED','FAILED')),
      version int NOT NULL DEFAULT 0, lease_until timestamptz, lease_owner uuid, stop_code text,
      created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
      finished_at timestamptz, verified_at timestamptz,
      FOREIGN KEY(task_id,repository_id) REFERENCES tasks(id,repository_id), UNIQUE(id,repository_id)
    );
    CREATE INDEX runs_leases ON runs(lease_until) WHERE lease_until IS NOT NULL;
    CREATE TABLE events (
      run_id uuid REFERENCES runs, seq int, kind text NOT NULL, payload jsonb NOT NULL,
      emitted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(run_id,seq)
    );
    CREATE TABLE artifacts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_id uuid REFERENCES runs NOT NULL,
      kind text NOT NULL, storage_key text UNIQUE NOT NULL, sha256 text NOT NULL,
      bytes int NOT NULL CHECK(bytes>=0), expires_at timestamptz, created_at timestamptz DEFAULT now(),
      UNIQUE(id,run_id)
    );
    CREATE TABLE revisions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_id uuid NOT NULL REFERENCES runs,
      number int NOT NULL CHECK(number BETWEEN 1 AND 3), patch_digest text NOT NULL,
      evidence_digest text NOT NULL, diff_artifact_id uuid NOT NULL, review_artifact_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(run_id,number), UNIQUE(id,run_id),
      FOREIGN KEY(diff_artifact_id,run_id) REFERENCES artifacts(id,run_id),
      FOREIGN KEY(review_artifact_id,run_id) REFERENCES artifacts(id,run_id)
    );
    CREATE TABLE approvals (
      revision_id uuid PRIMARY KEY REFERENCES revisions, user_id uuid NOT NULL REFERENCES users,
      decision text NOT NULL CHECK(decision IN ('approve','reject')), base_sha text NOT NULL,
      patch_digest text NOT NULL, evidence_digest text NOT NULL, decided_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE publications (
      revision_id uuid PRIMARY KEY, run_id uuid NOT NULL, repository_id uuid NOT NULL, branch text NOT NULL,
      commit_sha text, pr_number bigint, url text, state text NOT NULL, created_at timestamptz DEFAULT now(),
      FOREIGN KEY(revision_id,run_id) REFERENCES revisions(id,run_id),
      FOREIGN KEY(run_id,repository_id) REFERENCES runs(id,repository_id),
      UNIQUE(repository_id,branch), UNIQUE(repository_id,pr_number)
    );
    CREATE TABLE outbox (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_id uuid REFERENCES runs NOT NULL,
      effect_key text UNIQUE NOT NULL, kind text NOT NULL, delivered_at timestamptz, created_at timestamptz DEFAULT now()
    );
    CREATE INDEX pending ON outbox(delivered_at,run_id);
    CREATE TABLE invocations (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_id uuid REFERENCES runs NOT NULL,
      stage text NOT NULL, tool text, provider text, model text, input_tokens int, output_tokens int,
      latency_ms int NOT NULL CHECK(latency_ms>=0), outcome text NOT NULL, created_at timestamptz DEFAULT now()
    );
    CREATE INDEX invocations_run ON invocations(run_id,stage);
    CREATE TABLE webhook_deliveries (
      delivery_id uuid PRIMARY KEY, event_type text NOT NULL, processed_at timestamptz DEFAULT now()
    );
    CREATE TABLE evaluations (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), suite_version text NOT NULL, strategy text NOT NULL,
      config_digest text NOT NULL, code_sha text NOT NULL, created_at timestamptz DEFAULT now()
    );
    CREATE TABLE evaluation_cases (
      evaluation_id uuid REFERENCES evaluations, case_key text, repetition int,
      run_id uuid UNIQUE REFERENCES runs, outcome text NOT NULL, PRIMARY KEY(evaluation_id,case_key,repetition)
    );
    """)


def downgrade():
    raise RuntimeError("Restore a tested backup to roll back")
