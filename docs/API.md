# Service contracts

**Local FastAPI implementation** · [Phase 6](Phase6.md) serves these resources under `/api/v1`. Use opaque UUIDs, UTC timestamps and schema-validated JSON. The launcher permits loopback-only `POST /session/local` with `X-Patchwork: dashboard` to issue an HttpOnly SameSite cookie. Supply that header on cookie-authenticated writes. A provisioned caller can instead use a bearer token. The API checks installation membership, per-repository grants and run ownership. The sample IDs below are illustrative.

## Resources

| Method and path | Expected behavior |
| --- | --- |
| GET `/me` | Current login, offline mode and broker reachability. |
| GET `/tasks` | Most recent 200 visible runs ordered by creation time. |
| GET `/repositories` | List currently authorized installations' repositories with cursor pagination. |
| POST `/tasks` | Validate access and resolve the base ref. Create one task and queued run atomically. Return 202. Require `Idempotency-Key`. |
| GET `/tasks/{id}` | Return request summary, current run ID, status, attempts, base SHA and available actions. |
| GET `/runs/{id}/events` | SSE stream ordered by run sequence. Resume after `Last-Event-ID`. Clients deduplicate by sequence. |
| GET `/runs/{id}/revisions/{n}` | Return authorized diff, digests, check outcomes and review findings. |
| POST `/runs/{id}/decision` | Accept one revision-bound approval or rejection. Reauthorize, then resume asynchronously. |
| POST `/runs/{id}/cancel` | Request cancellation before remote publication. Repeat requests return current state. |
| POST `/webhooks/github` | Check the raw signature, deduplicate delivery ID, suspend or revoke mapped grants synchronously. Other authenticated events are acknowledged without action. |

## Create and decide

Example request to `POST /tasks` with a fresh idempotency key. IDs below are illustrative.

```json
{"repository_id":"repo_demo","base_ref":"main","issue":"Valid login returns 500. Preserve 401 and 422."}
```

```json
{"task_id":"task_demo","run_id":"run_demo","status":"QUEUED"}
```

An identical retry by the same actor returns the original IDs. A reused key with a different body returns 409. A reviewer obtains the current digests from the revision endpoint and submits a decision.

```json
{"decision":"approve","revision":2,"base_sha":"<base>","patch_digest":"<patch>","evidence_digest":"<evidence>"}
```

Rejection terminates the run. Approval only queues a simulation. The decision uses the current revision number, base snapshot fingerprint and both digests returned by the revision endpoint. Changed evidence, an expired receipt or lost authorization blocks progress. Successful local publication ends in `SIMULATED`. No live GitHub write occurs.

## Events and errors

```text
id: 17
event: check.finished
data: {"run_id":"run_demo","seq":17,"kind":"check.finished","payload":{"status":"VERIFYING","attempt":0,"check":"pytest","outcome":"PASS","latency_ms":623,"reason":null},"emitted_at":"2026-12-28T10:02:33Z"}

```

Event names include `queued`, `verifying`, `check.started`, `check.finished`, `recovered`, `review.ready`, `approved`, `rejected`, `cancelled`, `publishing`, `draft.simulated`, `blocked` and `stopped`. The cursor is the larger of `Last-Event-ID` and `after`. Use `once=true` for a finite replay. Reconnect after a heartbeat timeout. An ahead-of-history cursor returns 409. Each event batch checks access again. The task detail shows model usage, check counts, timings, available actions and the current revision.

Stream sanitized events only. After a history gap ask the client to refetch task state. Recheck authorization on reconnect. Use 401 for no session, 403 for denied actions, 404 for invisible objects, 409 for conflicting state, 422 for invalid input and 429 for capacity limits. Error objects contain `code`, `message`, `request_id` and `retryable`. Keep stack traces server-side. See [state invariants](../Database.md).
