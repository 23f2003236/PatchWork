# Service contracts

**Planned for P6** · [Phase 5](Phase5.md) implements decisions and publication in the local CLI. The routes below describe a future FastAPI service under `/api/v1`. Use opaque IDs, UTC timestamps and schema-validated JSON. Never trust client-supplied identity or repository ownership.

## Resources

| Method and path | Expected behavior |
| --- | --- |
| GET `/repositories` | List currently authorized installations' repositories with cursor pagination. |
| POST `/tasks` | Validate access and resolve the base ref. Create one task and queued run atomically. Return 202. Require `Idempotency-Key`. |
| GET `/tasks/{id}` | Return request summary, current run ID, status, attempts, base SHA and available actions. |
| GET `/runs/{id}/events` | SSE stream ordered by run sequence. Resume after `Last-Event-ID`. Clients deduplicate by sequence. |
| GET `/runs/{id}/revisions/{n}` | Return authorized diff, digests, check outcomes and review findings. |
| POST `/runs/{id}/decision` | Accept one revision-bound approval or rejection. Reauthorize, then resume asynchronously. |
| POST `/runs/{id}/cancel` | Request cancellation before remote publication. Repeat requests return current state. |
| POST `/webhooks/github` | Authenticate the raw body, deduplicate delivery ID and queue supported events. |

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

Rejection terminates the run. Approval only queues publication. A changed base, expired evidence or different revision invalidates approval. Confirm remote state before reporting `COMPLETED`.

## Events and errors

```text
id: 17
event: check.finished
data: {"run_id":"run_demo","check":"pytest","outcome":"passed","attempt":2}

```

Stream sanitized events only. After a history gap ask the client to refetch task state. Recheck authorization on reconnect. Use 401 for no session, 403 for denied actions, 404 for invisible objects, 409 for conflicting state, 422 for invalid input and 429 for capacity limits. Error objects contain `code`, `message`, `request_id` and `retryable`. Keep stack traces server-side. See [state invariants](../Database.md).
