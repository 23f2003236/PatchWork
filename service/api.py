"""Local FastAPI control plane. Workers consume opaque run IDs only."""

import asyncio
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from patchwork.contract import Blocked, digest
from patchwork.proposal import SENSITIVE
from patchwork.verification import fingerprint

from . import db
from .worker import broker_available, dispatch


@asynccontextmanager
async def lifespan(app):
    async def pump():
        while True:
            try:
                await asyncio.to_thread(dispatch)
            except Exception:  # noqa: BLE001 - isolate dispatcher failures from unrelated reads
                logging.getLogger(__name__).warning("Outbox unavailable, retrying")
                # Undelivered records remain durable. Health is reported separately.
                await asyncio.sleep(3)
            await asyncio.sleep(1)

    task = asyncio.create_task(pump())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Patchwork", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
API = "/api/v1"


class Error(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code


def problem(status, code):
    return JSONResponse(
        {
            "code": code,
            "message": code.replace("_", " ").capitalize(),
            "request_id": uuid4().hex,
            "retryable": status in (429, 503),
        },
        status_code=status,
    )


@app.exception_handler(psycopg.OperationalError)
async def unavailable(_, exc):
    return problem(503, "DATABASE_UNAVAILABLE")


@app.exception_handler(Error)
async def error(_, exc):
    return problem(exc.status, exc.code)


@app.exception_handler(Blocked)
async def blocked(_, exc):
    return problem(409, str(exc))


@app.exception_handler(RequestValidationError)
async def validation(_, exc):
    return problem(422, "INVALID_REQUEST")


@app.middleware("http")
async def guard(request, call_next):
    if (
        request.url.path.startswith(API)
        and request.method == "POST"
        and request.url.path != API + "/webhooks/github"
    ):
        if request.headers.get("origin") not in (None, str(request.base_url).rstrip("/")):
            return problem(403, "CROSS_ORIGIN")
        if (
            "authorization" not in request.headers
            and request.headers.get("x-patchwork") != "dashboard"
        ):
            return problem(403, "INVALID_CLIENT")
    result = await call_next(request)
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith(API):
        result.headers["Cache-Control"] = "no-store"
    return result


def authenticate(token):
    if not token:
        raise Error(401, "SESSION_REQUIRED")
    with db.connect() as con:
        user = con.execute(
            "SELECT id,login FROM users WHERE token_hash=%s AND disabled_at IS NULL",
            (digest(token.encode()),),
        ).fetchone()
        if not user:
            raise Error(401, "SESSION_REQUIRED")
        return user


def actor(request: Request):
    value = request.headers.get("authorization")
    if value and not value.startswith("Bearer "):
        raise Error(401, "SESSION_REQUIRED")
    return authenticate(value.removeprefix("Bearer ") if value else request.cookies.get("pw"))


User = Annotated[dict, Depends(actor)]


@app.post(API + "/session/local")
def local(request: Request, response: Response):
    if (
        os.getenv("PW_LOCAL_DEMO") != "1"
        or not request.client
        or request.client.host not in ("127.0.0.1", "::1")
    ):
        raise Error(403, "DEMO_DISABLED")
    token = (db.home() / "local.key").read_text(encoding="ascii")
    user = authenticate(token)
    response.set_cookie("pw", token, httponly=True, samesite="strict", max_age=28800, path=API)
    return user


@app.get(API + "/me")
def profile(user: User):
    try:
        online = broker_available()
    except (RedisError, OSError):
        online = False
    return {**user, "broker": online, "mode": "offline"}


@app.get(API + "/repositories")
def repositories(user: User, cursor: UUID | None = None, limit: int = 50):
    if not 1 <= limit <= 100:
        raise Error(422, "INVALID_LIMIT")
    with db.connect() as con:
        rows = con.execute(
            "SELECT p.id,p.full_name,p.default_branch,p.fixture,a.role FROM repositories p "
            + db.ACCESS
            + " WHERE u.id=%s AND p.removed_at IS NULL AND p.id>%s ORDER BY p.id LIMIT %s",
            (user["id"], cursor or UUID(int=0), limit + 1),
        ).fetchall()
    for row in rows:
        row["suggestion"] = db.CATALOG[row["fixture"]][1]
    return {"items": rows[:limit], "next": rows[limit - 1]["id"] if len(rows) > limit else None}


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    repository_id: UUID
    base_ref: str = Field(min_length=1, max_length=100)
    issue: str = Field(min_length=3, max_length=240)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    revision: int = Field(ge=1, le=3)
    base_sha: str
    patch_digest: str
    evidence_digest: str


@app.post(API + "/tasks", status_code=202)
def create(
    body: Task,
    user: User,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
):
    if SENSITIVE.search(body.issue) or not body.issue.isprintable():
        raise Error(422, "UNSAFE_ISSUE")
    signature = digest(body.model_dump_json().encode())
    with db.connect() as con:
        con.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (user["id"],))
        repo = con.execute(
            "SELECT p.*,a.role FROM repositories p "
            + db.ACCESS
            + " WHERE p.id=%s AND u.id=%s AND p.removed_at IS NULL FOR SHARE",
            (body.repository_id, user["id"]),
        ).fetchone()
        if not repo:
            raise Error(404, "NOT_FOUND")
        if repo["role"] != "maintainer":
            raise Error(403, "MAINTAINER_REQUIRED")
        existing = con.execute(
            """SELECT t.request_digest,r.id AS run_id,t.id AS task_id FROM tasks t
           JOIN runs r ON t.id=r.task_id WHERE t.requester_id=%s AND t.request_key=%s""",
            (user["id"], key),
        ).fetchone()
        if existing:
            if existing.pop("request_digest") != signature:
                raise Error(409, "IDEMPOTENCY_CONFLICT")
            return existing | {"status": "QUEUED"}
        if body.base_ref != repo["default_branch"]:
            raise Error(422, "INVALID_BASE")
        if (
            con.execute(
                """SELECT count(*) AS n FROM tasks t JOIN runs r ON r.task_id=t.id
             WHERE t.requester_id=%s AND r.status=ANY(%s)""",
                (user["id"], list(db.ACTIVE)),
            ).fetchone()["n"]
            >= 12
        ):
            raise Error(429, "QUEUE_FULL")
        task = con.execute(
            """INSERT INTO tasks(requester_id,repository_id,request_text,base_ref,request_key,request_digest)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
            (user["id"], repo["id"], body.issue, body.base_ref, key, signature),
        ).fetchone()["id"]
        run = con.execute(
            """INSERT INTO runs(task_id,repository_id,base_sha) VALUES(%s,%s,%s) RETURNING *""",
            (task, repo["id"], fingerprint(db.fixture(repo["fixture"]))),
        ).fetchone()
        db.transition(con, run, "QUEUED", "queued", enqueue=True)
        return {"task_id": task, "run_id": run["id"], "status": "QUEUED"}


def visible(run):
    if not run:
        raise Error(404, "NOT_FOUND")
    run["actions"] = []
    if run["role"] == "maintainer":
        if run["status"] == "WAITING_APPROVAL":
            run["actions"] = ["approve", "reject", "cancel"]
        elif run["status"] in {"QUEUED", "VERIFYING", "APPROVED"}:
            run["actions"] = ["cancel"]
    for key in ("lease_owner", "lease_until", "requester_id", "thread_id"):
        run.pop(key, None)
    return run


@app.get(API + "/tasks")
def tasks(user: User):
    with db.connect() as con:
        return {
            "items": [
                visible(r)
                for r in con.execute(
                    db.RUN + " AND u.id=%s ORDER BY r.created_at DESC LIMIT 200", (user["id"],)
                ).fetchall()
            ]
        }


@app.get(API + "/tasks/{task_id}")
def task(task_id: UUID, user: User):
    with db.connect() as con:
        row = visible(
            con.execute(db.RUN + " AND t.id=%s AND u.id=%s", (task_id, user["id"])).fetchone()
        )
        row["revision"] = con.execute(
            "SELECT number FROM revisions WHERE run_id=%s", (row["id"],)
        ).fetchone()
        row["usage"] = con.execute(
            """SELECT count(*) AS checks,coalesce(sum(latency_ms),0) AS latency_ms,
            count(provider) AS model_calls FROM invocations WHERE run_id=%s""",
            (row["id"],),
        ).fetchone()
        row["publication"] = con.execute(
            "SELECT branch,commit_sha,state FROM publications WHERE run_id=%s", (row["id"],)
        ).fetchone()
        return row


def lookup(con, run_id, user):
    return visible(
        con.execute(db.RUN + " AND r.id=%s AND u.id=%s", (run_id, user["id"])).fetchone()
    )


@app.get(API + "/runs/{run_id}/revisions/{number}")
def revision(run_id: UUID, number: int, user: User):
    with db.connect() as con:
        run = lookup(con, run_id, user)
        rev, evidence = db.revision(con, run_id, number)
        return {
            "revision": number,
            "base_sha": run["base_sha"],
            "patch_digest": rev["patch_digest"],
            "evidence_digest": rev["evidence_digest"],
            "diff": evidence["candidate"]["diff"],
            "attempts": evidence["attempts"],
            "baseline": evidence["baseline"],
            "review": evidence["review"],
        }


def authorized(con, run_id, user):
    run = db.lock(con, run_id, user["id"])
    if not run:
        raise Error(404, "NOT_FOUND")
    if run["role"] != "maintainer":
        raise Error(403, "MAINTAINER_REQUIRED")
    return run


@app.post(API + "/runs/{run_id}/cancel")
def cancel(run_id: UUID, user: User):
    with db.connect() as con:
        run = authorized(con, run_id, user)
        if run["status"] == "CANCELLED":
            return {"status": "CANCELLED"}
        if run["status"] not in {"QUEUED", "VERIFYING", "WAITING_APPROVAL", "APPROVED"}:
            raise Error(409, "CANNOT_CANCEL")
        db.transition(con, run, "CANCELLED", "cancelled")
        return {"status": "CANCELLED"}


@app.post(API + "/runs/{run_id}/decision")
def decide(run_id: UUID, body: Decision, user: User):
    with db.connect() as con:
        run = authorized(con, run_id, user)
        rev, _ = db.revision(con, run_id, body.revision)
        if (
            body.base_sha != run["base_sha"]
            or body.revision != run["attempt"]
            or rev["patch_digest"] != body.patch_digest
            or rev["evidence_digest"] != body.evidence_digest
            or body.base_sha != fingerprint(db.fixture(run["fixture"]))
        ):
            raise Error(409, "STALE_REVISION")
        prior = con.execute(
            "SELECT decision FROM approvals WHERE revision_id=%s", (rev["id"],)
        ).fetchone()
        if prior and prior["decision"] == body.decision:
            return {"status": run["status"]}
        if prior or run["status"] != "WAITING_APPROVAL":
            raise Error(409, "DECISION_CONFLICT")
        con.execute(
            """INSERT INTO approvals(revision_id,user_id,decision,base_sha,patch_digest,evidence_digest)
            VALUES (%s,%s,%s,%s,%s,%s)""",
            (
                rev["id"],
                user["id"],
                body.decision,
                body.base_sha,
                body.patch_digest,
                body.evidence_digest,
            ),
        )
        approve = body.decision == "approve"
        status = "APPROVED" if approve else "REJECTED"
        db.transition(con, run, status, status.lower(), enqueue=approve)
        return {"status": status}


def history(run_id, user, cursor):
    with db.connect() as con:
        run = lookup(con, run_id, user)
        if cursor > run["version"]:
            raise Error(409, "REFETCH_TASK")
        events = con.execute(
            """SELECT kind,seq,payload,emitted_at FROM events
                    WHERE run_id=%s AND seq>%s ORDER BY seq""",
            (run_id, cursor),
        ).fetchall()
        return events, run["status"]


@app.get(API + "/runs/{run_id}/events")
def events(
    run_id: UUID,
    user: User,
    last_event_id: Annotated[int, Header(ge=0, le=2147483647)] = 0,
    after: int = 0,
    once: bool = False,
):
    cursor = max(after, last_event_id)
    first = history(run_id, user, cursor)

    async def stream():
        offset = cursor
        rows, state = first
        for i in range(240):
            for row in rows:
                offset = row["seq"]
                yield f"id: {offset}\nevent: {row['kind']}\ndata: {json.dumps(row | {'run_id': str(run_id)}, default=str)}\n\n"
            if once or state in db.TERMINAL:
                return
            if i % 15 == 0:
                yield ": heartbeat\n\n"
            await asyncio.sleep(1)
            try:
                rows, state = await asyncio.to_thread(history, run_id, user, offset)
            except Error:
                return

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@app.post(API + "/webhooks/github")
async def webhook(
    request: Request,
    x_github_delivery: Annotated[UUID, Header()],
    x_github_event: Annotated[str, Header()],
):
    key = os.getenv("PW_WEBHOOK_SECRET")
    raw = await request.body()
    if len(raw) > 1024 * 1024:
        raise Error(422, "PAYLOAD_LIMIT")
    if not key or not hmac.compare_digest(
        "sha256=" + hmac.digest(key.encode(), raw, "sha256").hex(),
        request.headers.get("x-hub-signature-256", ""),
    ):
        raise Error(403, "INVALID_SIGNATURE")
    try:
        body = json.loads(raw)
        install = body.get("installation", {}).get("id")
        if install is not None and (type(install) is not int or not 0 < install < 2**63):
            raise ValueError
        action = body.get("action")
        removed = [int(r["id"]) for r in body.get("repositories_removed", [])]
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Error(422, "INVALID_PAYLOAD") from None
    with db.connect() as con:
        if not con.execute(
            """INSERT INTO webhook_deliveries(delivery_id,event_type)
             VALUES(%s,%s) ON CONFLICT DO NOTHING""",
            (x_github_delivery, x_github_event),
        ).rowcount:
            return {"status": "duplicate"}
        if x_github_event == "installation" and action in {"suspend", "deleted"}:
            con.execute(
                "UPDATE installations SET suspended_at=now() WHERE github_installation_id=%s",
                (install,),
            )
        if x_github_event == "installation_repositories" and action == "removed":
            con.execute(
                """UPDATE repositories SET removed_at=now() WHERE github_repo_id=ANY(%s)
                AND installation_id IN (SELECT id FROM installations WHERE github_installation_id=%s)""",
                (removed, install),
            )
    return {"status": "accepted"}


app.mount(
    "/", StaticFiles(directory=db.ROOT / "dashboard" / "dist", html=True, check_dir=False)
)
