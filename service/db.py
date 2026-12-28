"""PostgreSQL transactions shared by HTTP and Celery. Only the server selects fixture paths."""

import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import psycopg
from alembic import command
from alembic.config import Config
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from patchwork.contract import Blocked, digest
from patchwork.pilot import CASES

ROOT = Path(__file__).resolve().parents[1]
CATALOG = {
    "cart": ("cart-service", "Fix incorrect totals for multi-item carts"),
    "eligible": ("identity-api", "Include users at the minimum age"),
    "remaining": ("inventory", "Prevent negative stock after overselling"),
    "area": ("geometry-kit", "Correct rectangle area calculation"),
    "charge": ("billing-core", "Clamp discounted prices to zero"),
    "subtotal": ("checkout", "Multiply unit price by quantity"),
}
TERMINAL = {"SIMULATED", "REJECTED", "CANCELLED", "BLOCKED", "FAILED"}
ACTIVE = {"QUEUED", "VERIFYING", "APPROVED", "PUBLISHING"}


def schema():
    value = os.getenv("PW_SCHEMA", "public")
    if not re.fullmatch(r"public|test_[a-f0-9]{32}", value):
        raise ValueError("Invalid schema")
    return value


def home():
    return ROOT / ".patchwork" / "service" / schema()


def dsn(driver=False):
    password = quote(os.environ["PW_DB_PASSWORD"], safe="")
    return f"postgresql{'+psycopg' if driver else ''}://patchwork:{password}@127.0.0.1:55432/patchwork"


def connect():
    return psycopg.connect(
        dsn(), row_factory=dict_row, options="-c search_path=" + schema(), connect_timeout=4
    )


def migrate(target="head"):
    command.upgrade(Config(str(ROOT / "alembic.ini")), target)


def seed(login="Rohan"):
    token = secrets.token_urlsafe(32)
    with connect() as con:
        user = con.execute(
            "INSERT INTO users(login,token_hash) VALUES (%s,%s) RETURNING id",
            (login, digest(token.encode())),
        ).fetchone()["id"]
        org = con.execute("INSERT INTO installations DEFAULT VALUES RETURNING id").fetchone()[
            "id"
        ]
        con.execute(
            "INSERT INTO installation_access(installation_id,user_id,role) VALUES(%s,%s,'maintainer')",
            (org, user),
        )
        for fixture, (name, _) in CATALOG.items():
            repo = con.execute(
                "INSERT INTO repositories(installation_id,full_name,fixture) VALUES(%s,%s,%s) RETURNING id",
                (org, "sandbox/" + name, fixture),
            ).fetchone()["id"]
            con.execute("INSERT INTO repository_access VALUES (%s,%s)", (repo, user))
    return token


def fixture(name):
    if name == "cart":
        examples = ROOT / "examples"
        return {
            p.relative_to(examples / "cart").as_posix(): p.read_bytes()
            for p in (examples / "cart").rglob("*.py")
            if p.is_file() and not p.is_symlink()
        }
    return next(c for c in CASES if c.name == name).files()


ACCESS = """
 JOIN installations i ON i.id=p.installation_id AND i.suspended_at IS NULL
 JOIN installation_access a ON a.installation_id=i.id
 JOIN users u ON u.id=a.user_id AND u.disabled_at IS NULL
 JOIN repository_access g ON g.repository_id=p.id AND g.user_id=u.id
"""
RUN = (
    """SELECT r.*,t.requester_id,t.request_text AS issue,t.base_ref,p.fixture,p.full_name,a.role
 FROM runs r JOIN tasks t ON t.id=r.task_id JOIN repositories p ON p.id=t.repository_id
 """
    + ACCESS
    + " WHERE p.removed_at IS NULL AND u.id=t.requester_id "
)


def lock(con, run_id, user=None):
    query = RUN + " AND r.id=%s"
    params = [run_id]
    if user:
        query += " AND u.id=%s"
        params.append(user)
    return con.execute(query + " FOR UPDATE OF r FOR SHARE OF p,i,a,g,u", params).fetchone()


def transition(con, run, status, kind, *, enqueue=False, stop=None, attempt=None, **payload):
    if run["status"] in TERMINAL:
        raise Blocked("TERMINAL")
    transitions = {
        "QUEUED": {"QUEUED", "VERIFYING", "CANCELLED"},
        "VERIFYING": {"VERIFYING", "WAITING_APPROVAL", "CANCELLED", "BLOCKED", "FAILED"},
        "WAITING_APPROVAL": {"APPROVED", "REJECTED", "CANCELLED"},
        "APPROVED": {"PUBLISHING", "CANCELLED"},
        "PUBLISHING": {"PUBLISHING", "SIMULATED", "BLOCKED", "FAILED"},
    }
    if status not in transitions[run["status"]] or (status == "QUEUED" and run["version"]):
        raise Blocked("INVALID_TRANSITION")
    release = status not in {"VERIFYING", "PUBLISHING"}
    row = con.execute(
        """UPDATE runs SET version=version+1,status=%s,updated_at=now(),stop_code=%s,
          lease_owner=CASE WHEN %s THEN NULL ELSE lease_owner END,
          lease_until=CASE WHEN %s THEN NULL ELSE now()+interval '90 seconds' END,
          attempt=COALESCE(%s,attempt),
          verified_at=CASE WHEN %s THEN now() ELSE verified_at END,
          finished_at=CASE WHEN %s THEN now() ELSE NULL END
          WHERE id=%s AND version=%s RETURNING *""",
        (
            status,
            stop,
            release,
            release,
            attempt,
            status == "WAITING_APPROVAL",
            status in TERMINAL,
            run["id"],
            run["version"],
        ),
    ).fetchone()
    if not row:
        raise Blocked("STALE_VERSION")
    con.execute(
        "INSERT INTO events(run_id,seq,kind,payload) VALUES (%s,%s,%s,%s)",
        (
            run["id"],
            row["version"],
            kind,
            Jsonb({"status": status, "attempt": row["attempt"], "reason": stop, **payload}),
        ),
    )
    if enqueue:
        con.execute(
            "INSERT INTO outbox(run_id,kind,effect_key) VALUES(%s,%s,%s)",
            (run["id"], kind, f"{run['id']}/{row['version']}"),
        )
    return row


def artifact(con, run, report):
    path = home() / "evidence"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = json.dumps(report, sort_keys=True).encode()
    key = uuid4().hex
    with (path / key).open("xb") as stream:
        stream.write(data)
    blob = con.execute(
        """INSERT INTO artifacts(run_id,kind,storage_key,sha256,bytes,expires_at)
        VALUES (%s,'review',%s,%s,%s,now()+interval '24 hours') RETURNING id""",
        (run["id"], key, digest(data), len(data)),
    ).fetchone()["id"]
    con.execute(
        """INSERT INTO revisions(run_id,number,patch_digest,evidence_digest,diff_artifact_id,review_artifact_id)
       VALUES(%s,%s,%s,%s,%s,%s)""",
        (
            run["id"],
            report["candidate"]["attempt"],
            report["candidate"]["patch_sha256"],
            report["evidence_sha256"],
            blob,
            blob,
        ),
    )


def revision(con, run_id, number):
    row = con.execute(
        """SELECT v.*,a.storage_key,a.sha256 FROM revisions v
        JOIN artifacts a ON a.id=v.diff_artifact_id
        WHERE v.run_id=%s AND v.number=%s AND a.expires_at>now()""",
        (run_id, number),
    ).fetchone()
    if not row:
        raise Blocked("REVISION_UNAVAILABLE")
    try:
        data = (home() / "evidence" / row["storage_key"]).read_bytes()
    except OSError:
        raise Blocked("REVISION_UNAVAILABLE") from None
    if digest(data) != row["sha256"]:
        raise Blocked("EVIDENCE_CHANGED")
    return row, json.loads(data)


if __name__ == "__main__":
    migrate()
    home().mkdir(parents=True, exist_ok=True, mode=0o700)
    key = home() / "local.key"
    if not key.exists():
        key.write_text(seed(), encoding="ascii")
    print("Migrations complete. Local workspace ready.")
