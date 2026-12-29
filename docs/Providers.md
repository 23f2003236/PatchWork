# Free-only model routing

**Phase 2** · all four HTTPS adapters are implemented with synthetic contract tests. The [Phase 8 manual probe](Phase8.md) later obtained matching patches from Groq, NVIDIA and Gemini. OpenRouter was rate limited. [Offline preview and replay](Phase2.md) need no keys. The CLI reads process environment variables only for an explicitly requested remote proposal. It never loads a target project's environment file. The [environment template](../.env.example) lists disabled defaults.

## Routes to evaluate

| Route ID | Local key | Evidence needed before enabling |
| --- | --- | --- |
| `openrouter` | `OPENROUTER_API_KEY` | Choose an exact [free variant](https://openrouter.ai/docs/guides/routing/model-variants/free) present in the current catalog with zero charges for requested features. Reject paid fallbacks, mutable automatic routers and model IDs missing `:free`. |
| `nvidia` | `NVIDIA_API_KEY` | Confirm [developer program eligibility](https://developer.nvidia.com/nim) and the selected [hosted endpoint](https://build.nvidia.com/explore/discover) for development and testing. Do not assume production rights. |
| `groq` | `GROQ_API_KEY` | Confirm organization free plan, selected model and applicable [request and token limits](https://console.groq.com/docs/rate-limits). |
| `gemini` | `GEMINI_API_KEY` | Confirm project billing status and model availability using [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing). Review data-use terms for the free tier before sending any code. |

GLM, Nemotron and Gemma are candidates for evaluation. An OpenRouter listing for a model does not establish availability on a direct provider. No fixed quotas or model aliases are assumed.

## Configuration contract

- Keep `PATCHWORK_OFFLINE=true` unless the owner explicitly enables live inference. Keep `PATCHWORK_FREE_ONLY=true` mandatory. Invalid or false free-only settings must fail closed.
- `PATCHWORK_ENABLED_PROVIDERS` is an ordered comma-separated list of route IDs. `PATCHWORK_ALLOWED_MODELS` contains comma-separated `route=model-id` pairs. Empty means disabled. Resolve credentials only on the server for approved routes.
- A key alone cannot prove zero cost. Check account billing controls, current model pricing, input/output and optional tool fees before enabling a route. If free use cannot be established, skip it. Disable paid overages where available. Never silently switch accounts.
- Maintain a local eligibility record with route, model ID, allowed data class, features, review date and expiry. Invalidate it on account, pricing or endpoint changes. Keep provider hosts fixed in the adapters.
- Use public demo code approved for remote processing. Default-deny private repositories. Permission is per destination, including fallback providers. Send only the minimum redacted excerpts. No credentials, personal data, complete snapshots or raw environment logs.

## Local eligibility record

Keep live inference disabled unless the account owner has verified every condition above. A local record cannot prove the provider's current price or data handling. Use a trusted file outside the project under inspection. Each key is a route ID. The following deliberately incomplete example will be rejected.

```json
{
  "groq": {
    "model": "<exact reviewed identifier>",
    "free": false,
    "data_class": "public_demo",
    "feature": "text_json",
    "context_tokens": 0,
    "reviewed": "YYYY-MM-DD",
    "expires": "YYYY-MM-DD",
    "prompt_sha256": "<fingerprint from --preview --json>",
    "key_sha256": "<local fingerprint of the approved credential>"
  }
}
```

1. Check the exact public demo prompt with `--preview --json`. Review the full task, paths and excerpts. The digest covers the UTF-8 prompt. Consent also permits one fixed formatting reminder if the response is malformed.
2. Independently verify the model's free plan, credentials, context capacity and data terms. Bind the approval to the SHA-256 of the key's exact bytes, computed locally. Do not publish either the key or the review. Use calendar dates in UTC. Expiry is exclusive. Set `free` to the JSON boolean `true` only after verification. Remove or replace the record whenever billing, access or pricing changes.
3. The remote mode requires `--approval PATH` in place of the offline mode flag. It also requires `PATCHWORK_OFFLINE=false`, the mandatory free-only policy, the named enabled routes, one exact allowed model per route and approved keys in the process environment. Neither a key nor a review file alone enables a request. The CLI rereads consent before each send. It cannot recall data already sent.
4. Review destinations separately. A fallback must have its own record for the same prompt. HTTP redirects are never followed. OpenRouter backup providers are disabled. Provider-internal routing may vary. If no eligible route remains the command stops.

The adapters target [OpenRouter chat](https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request), [NVIDIA NIM chat](https://docs.api.nvidia.com/nim/reference/llm-apis), [Groq chat](https://console.groq.com/docs/api-reference) and [Gemini generateContent](https://ai.google.dev/api/generate-content). See also [OpenRouter provider routing](https://openrouter.ai/docs/guides/routing/provider-selection). Individual models may lack the expected response capabilities. The caller must validate a route before relying on it.

## Selection and failure handling

Filter by data permission, free eligibility, allowed models, required features, context fit and budget, in that order. Try eligible routes in configured order. Normalize structured responses and validate against task schemas. Separate provider retries from the three implementation attempts.

| Condition | Action |
| --- | --- |
| Offline or no eligible route | Keep inspection available. Return `BLOCKED` with a precise reason for a model task. |
| Authentication or permission failure | Disable that route for the run. Never log the key or raw response. |
| Rate limit, timeout or temporary outage | Honor retry delay within deadline. Allow one retry per route, then consider another preapproved route. |
| Malformed structured output | Allow one schema correction within budget. Never pass unchecked data to a tool. |
| Cost unknown, permission withdrawn or quota exhausted | Stop using the affected route immediately. Block if none remain. |

P2 starting limits per run are 12 outbound requests including retries, 60,000 total estimated input plus reserved output tokens and 5 minutes of model time. Reserve before sending, reconcile reported usage afterward and retain the reservation if usage is unknown. These are application limits, separate from provider quotas.

## Contract tests

The CLI reserves request bytes plus 2,048 output tokens as a conservative estimate and reconciles valid reported totals. `budget_tokens` includes retained reservations. The 300-second deadline is checked between calls and after responses. A blocking system network operation can overrun this deadline. Response bodies are capped at 128 KiB.

[Offline tests](../tests/cli/test_providers.py) cover provider payloads, authorization, expiry, revoked consent, ordered fallback, timeouts, rate limits and correction attempts. The [proposal suite](../tests/cli/test_proposal.py) connects a mocked provider to the actual validator. Any live probes require separate owner opt-in, synthetic public data and a run outside CI. Record model IDs, plan, date, schema success, latency and usage in [evaluation](Evaluation.md).
