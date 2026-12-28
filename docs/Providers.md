# Free-only model routing

**P2 design** · all four adapters are planned. Nothing in Phase 0 or Phase 1 reads keys or calls an inference API. The committed [environment template](../.env.example) contains variable names and disabled defaults only.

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

## P2 test plan

Implement a fake adapter first. Parameterize the same tests across the four adapters with recorded synthetic responses. Assert zero HTTP calls in offline mode, no paid fallback, no route change without consent, stable errors, bounded retries and scrubbed logs. Live probes are opt-in, use synthetic prompts and run outside CI. Record exact model IDs, plan, date, schema success, latency and usage in [evaluation](Evaluation.md).
