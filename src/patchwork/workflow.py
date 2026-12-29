"""Local, synchronous LangGraph execution with a durable Docker effect ledger."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path
from typing import NotRequired, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from .contract import Blocked, digest
from .review import review
from .verification import Verification, fingerprint

STAGES = ("baseline", "reproduce", "implement", "test", "repair", "review")
VERSION = "0.8.0"


def implementation_id() -> str:
    """Bind resumed runs to the installed Python source, including local edits."""
    return fingerprint({p.name: p.read_bytes() for p in Path(__file__).parent.glob("*.py")})


class Check(TypedDict):
    check: str
    outcome: str
    suite: NotRequired[str]
    count: NotRequired[int]
    file: NotRequired[str]
    line: NotRequired[int]


class Attempt(TypedDict):
    number: int
    source: str
    checks: list[Check]
    failure: NotRequired[str]
    patch_sha256: NotRequired[str]
    snapshot_sha256: NotRequired[str]
    review: NotRequired[dict]


class WorkflowState(TypedDict):
    binding: str
    stage: str
    status: str
    reason: str
    baseline: list[Check]
    attempts: list[Attempt]
    timeline: list[str]
    review: dict


def identity(data):
    return digest(json.dumps(data, sort_keys=True).encode())


@contextmanager
def storage(directory: Path, root: Path, run_id: str):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", run_id):
        raise Blocked("INVALID_RUN_ID")
    if directory.resolve().is_relative_to(root.resolve()):
        raise Blocked("STATE_INSIDE_TARGET")
    db = directory / f"run-{run_id}.sqlite"
    lock = directory / f"run-{run_id}.lock.sqlite"
    if any(
        p.is_symlink() or p.is_junction() for p in (directory, *directory.parents, db, lock)
    ):
        raise Blocked("INVALID_STATE_PATH")
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(lock, timeout=0)) as lease:
            try:
                lease.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise Blocked("RUN_BUSY") from exc
            with (
                closing(sqlite3.connect(db, check_same_thread=False)) as checkpoints,
                closing(sqlite3.connect(db, check_same_thread=False)) as effects,
            ):
                yield SqliteSaver(checkpoints), effects
    except (OSError, sqlite3.Error) as exc:
        raise Blocked("CHECKPOINT_IO") from exc


class JournalRunner:
    """Commit intent before execution and outcome before returning to the graph."""

    def __init__(self, conn, runner, binding):
        self.conn = conn
        self.runner = runner
        self.image = runner.image
        self.binding = binding
        self.attempt = 0
        conn.execute(
            "CREATE TABLE IF NOT EXISTS effects (slot TEXT PRIMARY KEY, request TEXT NOT NULL, result TEXT, checksum TEXT)"
        )

    def check(self, name, files, expected):
        slot = f"{self.attempt}/{name}"
        request = identity([self.binding, slot, fingerprint(files), expected])
        row = self.conn.execute(
            "SELECT request,result,checksum FROM effects WHERE slot=?", (slot,)
        ).fetchone()
        if row:
            if row[0] != request:
                raise Blocked("EFFECT_MISMATCH")
            if row[1] is None:
                raise Blocked("UNCERTAIN_CHECK")
            if row[2] != identity([request, row[1]]):
                raise Blocked("INVALID_EFFECT")
            outcome = json.loads(row[1])
        else:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO effects(slot,request) VALUES (?,?)", (slot, request)
                )
            try:
                outcome = {"result": self.runner.check(name, files, expected)}
            except Blocked as exc:
                outcome = {"error": str(exc)}
            data = json.dumps(outcome, sort_keys=True)
            with self.conn:
                self.conn.execute(
                    "UPDATE effects SET result=?,checksum=? WHERE slot=?",
                    (data, identity([request, data]), slot),
                )
        if "error" in outcome:
            raise Blocked(outcome["error"])
        return outcome["result"]


def workflow(session, saver, pause_after, *, legacy=False):
    def step(current: WorkflowState):
        state = deepcopy(current)
        stage = state["stage"]
        state["timeline"].append(stage)
        session.runner.attempt = len(state["attempts"])
        if stage == "review":
            attempt = state["attempts"][-1]
            plan, patch, _ = session.candidate(state["attempts"], attempt["number"])
            state["review"] = review(
                session.root,
                session.files,
                session.excerpts,
                plan,
                patch,
                session.checks,
                state["baseline"],
                attempt,
                legacy=legacy,
            )
            attempt["review"] = state["review"]
            if state["review"]["passed"]:
                state.update(status="WAITING_APPROVAL", stage="done")
            else:
                attempt["failure"] = "REVIEW_FAILED"
                state["stage"] = "repair"
        else:
            if stage == "implement":
                state["review"] = {}
            session.advance(state)
        return state

    graph = StateGraph(WorkflowState)
    routes = {stage: "run_" + stage for stage in STAGES}
    graph.add_edge(START, routes["baseline"])
    for node in routes.values():
        graph.add_node(node, step)
        graph.add_conditional_edges(node, lambda state: state["stage"], {**routes, "done": END})
    return graph.compile(
        checkpointer=saver, interrupt_after=[routes[pause_after]] if pause_after else None
    )


@contextmanager
def execution(
    root: Path,
    task: str,
    paths: list[str],
    regression: Path,
    expected: str,
    initial: str,
    *,
    repairs: list[str],
    mypy: bool,
    runner,
    run_id: str,
    state_dir: Path,
    resume: bool = False,
    pause_after: str | None = None,
    completed_only: bool = False,
    legacy: bool = False,
):
    session = Verification(
        root,
        task,
        paths,
        regression,
        expected,
        initial,
        repairs=repairs,
        mypy=mypy,
        runner=runner,
    )
    if pause_after and pause_after not in STAGES:
        raise Blocked("INVALID_STAGE")
    with storage(state_dir, root, run_id) as (saver, conn), tracing_context(enabled=False):
        binding = identity(
            [
                VERSION,
                legacy,
                implementation_id(),
                run_id,
                session.identity,
                str(root.resolve()),
                task,
                paths,
                initial,
                repairs,
                runner.resolve_image(),
                getattr(runner, "timeout", None),
            ]
        )
        session.runner = JournalRunner(conn, runner, binding)
        graph = workflow(session, saver, pause_after, legacy=legacy)
        config = {"configurable": {"thread_id": run_id}, "recursion_limit": 64}
        saved = graph.get_state(config)
        if saved.values:
            if not resume:
                raise Blocked("RUN_EXISTS")
            if saved.values.get("binding") != binding:
                raise Blocked("INPUT_CHANGED")
        elif resume:
            raise Blocked("RUN_NOT_FOUND")
        if not saved.values or saved.next:
            if completed_only:
                raise Blocked("WORKFLOW_INCOMPLETE")
            start = {**session.start(), "binding": binding, "timeline": [], "review": {}}
            graph.invoke(None if resume else start, config, durability="sync")
            saved = graph.get_state(config)
        state = saved.values
        if saved.next:
            state["status"] = "PAUSED"
        report = session.report(state)
        report.update(
            run_id=run_id,
            workflow_version=VERSION,
            binding_sha256=binding,
            timeline=state["timeline"],
            review=state["review"],
            next=state["stage"],
        )
        del report["evidence_sha256"]
        report["evidence_sha256"] = identity(report)
        if report["status"] == "WAITING_APPROVAL":
            # Bind the review to its original report before any later decision can read it.
            with conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS receipt (id INTEGER PRIMARY KEY CHECK(id=1), evidence TEXT NOT NULL, recorded_at INTEGER NOT NULL)"
                )
                if not completed_only:
                    conn.execute(
                        "INSERT OR IGNORE INTO receipt VALUES (1, ?, unixepoch())",
                        (report["evidence_sha256"],),
                    )
                receipt = conn.execute("SELECT evidence FROM receipt WHERE id=1").fetchone()
                if receipt != (report["evidence_sha256"],):
                    raise Blocked("INVALID_REVIEW")
        yield report, session, conn


def orchestrate(*args, **kwargs) -> dict:
    with execution(*args, **kwargs) as (report, _, _):
        return report
