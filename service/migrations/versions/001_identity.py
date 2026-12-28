"""Identity, installation and repository boundaries."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE users (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), login text UNIQUE NOT NULL,
        github_user_id bigint UNIQUE, token_hash text UNIQUE NOT NULL, disabled_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE installations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), github_installation_id bigint UNIQUE,
        account_id bigint, suspended_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE installation_access (
        installation_id uuid REFERENCES installations, user_id uuid REFERENCES users,
        role text NOT NULL CHECK(role IN ('maintainer','reader')), checked_at timestamptz DEFAULT now(),
        PRIMARY KEY (installation_id,user_id)
    );
    CREATE TABLE repositories (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL REFERENCES installations,
        github_repo_id bigint, full_name text NOT NULL, default_branch text NOT NULL DEFAULT 'main',
        fixture text NOT NULL, removed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE(installation_id,github_repo_id), UNIQUE(installation_id,full_name)
    );
    CREATE TABLE repository_access (
        repository_id uuid REFERENCES repositories, user_id uuid REFERENCES users,
        PRIMARY KEY(repository_id,user_id)
    );
    """)


def downgrade():
    raise RuntimeError("Restore a tested backup to roll back")
