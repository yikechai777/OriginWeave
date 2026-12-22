# AI admission and spending reservations

## Scope and defaults

These defaults are new conservative product policies, not observed traffic limits, model prices or usage measurements. Configure them for the launch audience after measuring actual usage. `LLM_PROVIDER=mock` is the only non-billable simulation mode. Selecting `anthropic` without a key returns 503; it never silently produces mock answers. Tests use mock or stub providers and do not contact a paid model.

| Setting | Default | Meaning |
| --- | --- | --- |
| AI_IP_REQUESTS_PER_MINUTE | 20 | Accepted AI endpoint requests per source address across endpoints |
| AI_IP_REQUESTS_PER_DAY | 200 | Per-source UTC-day request allowance |
| AI_USER_REQUESTS_PER_MINUTE | 60 | Per authenticated account across source addresses |
| AI_USER_REQUESTS_PER_DAY | 1000 | Per-account UTC-day request allowance |
| AI_GLOBAL_REQUESTS_PER_MINUTE | 300 | All accepted AI requests across every process |
| AI_GLOBAL_REQUESTS_PER_DAY | 10000 | Global UTC-day request allowance |
| AI_DAILY_TOKEN_BUDGET | 100000 | Global conservative input/output reservation units for real model calls |
| AI_DAILY_BUDGET_MICROUSD | unset | Required positive global configured-price reservation cap for real calls in millionths of a US dollar |
| AI_INPUT_USD_PER_MILLION_TOKENS | unset | Explicit operator-supplied input price; no built-in price guess |
| AI_OUTPUT_USD_PER_MILLION_TOKENS | unset | Explicit operator-supplied output price |
| AI_GLOBAL_CONCURRENCY | 4 | Maximum nonexpired model leases, including mock calls |
| AI_ACTOR_CONCURRENCY | 1 | Maximum nonexpired leases per source and per authenticated account |
| AI_EXECUTION_TIMEOUT_SECONDS | 45 | Hard overall model execution deadline, configurable from 5 to 120 seconds |
| LLM_MAX_OUTPUT_TOKENS | 1024 | Chat/semantic provider output-token ceiling; configurable from 1 to 4096 |
| AI_MAX_BODY_BYTES | 65536 | Maximum chat or semantic request body before JSON parsing |
| AI_MAX_SOURCE_BYTES | 32768 | Maximum formatted passport JSON bytes fed into AI prompts |

Translation provider output is capped at min(LLM_MAX_OUTPUT_TOKENS * 4, 4096). Chat accepts at most sixteen user/assistant turns, each containing one to 4000 characters. Body reading has an overall ten-second deadline, including chunked requests; content-length claims are not trusted. Chat and translation response delivery have a 65536-byte limit; semantic output is limited to one hundred warnings and validates provider warning fields. Input limits apply to mock mode too.

## Endpoint behavior

- Chat remains publicly accessible for currently available published passports. Translation remains public and uses the same visibility check; withdrawals cannot be bypassed through an old published record.
- Semantic review requires an active, verified account. It is not an anonymous model proxy.
- Translation cache hits and English passthrough count toward source/account/global request allowances but do not acquire a model lease or reserve token/cost budget. A missing real-provider key does not prevent serving an already cached translation.
- Quota exhaustion returns 429 before a model call. Invalid or oversized content returns 413/422, missing model/pricing configuration returns 503, and model failures return a generic 502 or generic SSE error. Raw SDK exception messages and generated invalid JSON are not returned or logged.
- Source identity uses the ASGI client address, not an arbitrary request header. Production reverse proxy trust must be configured correctly. Next.js server-rendered translation requests must forward the caller address through a trusted internal path; otherwise all such calls share the web container source allowance.

## Atomic accounting and leases

Migration e127_ai_usage follows e126_withdrawals and creates ai_requests and ai_reservations. Admission and reservations take a PostgreSQL transaction-level advisory lock shared by every API process. Request allowances, global daily budgets and global/per-actor concurrency checks therefore cannot each admit the same final slot concurrently. An in-process SQLite lock exists only for unit tests and is not a production concurrency guarantee.

Before each real provider call, the API commits a reservation: UTF-8 bytes of the exact system/message prompts plus a 4096-unit protocol allowance, and the full configured output-token ceiling. These are deliberately conservative accounting units, not tokenizer results or actual provider usage. The prompt builders used by admission and the provider are shared. The SDK uses no automatic retries and no prompt-cache option, preventing hidden retry multipliers and cache-write surcharges in this path.

Mock deployments can report cost_mode token_only. Real calls require both explicit positive prices and a positive daily monetary budget; absent or zero settings fail closed with 503. With both prices configured, the API computes input_units * input_price + output_units * output_price and rounds upward using Decimal to integer micro-USD. Setting a monetary daily budget without both prices fails closed for real calls. Configured prices must include all provider charges relevant to the configured model; these values are operator inputs, not verified live price discovery. Reservations are not an invoice. Check the actual provider billing dashboard separately.

Failed calls, parse errors, timeouts and disconnected streams retain their full daily reservation. Even a locally failed request may have been accepted by the supplier; refunding it could permit repeated paid calls beyond the intended cap. Budget resets follow UTC reservation dates. An operational database restore can also restore older accounting data; keep real AI disabled after recovery until reconciling that day's supplier usage or beginning a new UTC accounting day.

Each reservation initially holds a lease lasting execution_timeout + 30 seconds. A call must atomically change a still-live reserved lease to running immediately before invoking the provider; an expired lease cannot start later. The same deadline applies to the whole provider coroutine or SSE generation lifetime, and is shorter than the renewed lease TTL. Completion, failure or disconnect releases concurrency through cancellation-shielded finalization. If the process or database disappears, other processes reclaim an expired lease, but its daily reservation is never refunded. The reserve/start gap is also bounded: requests delayed until after their lease expires are rejected without model invocation.

## Operations API

GET /api/operations/ai-usage requires a verified administrator and sends Cache-Control: private, no-store. It returns:

- day: UTC accounting date.
- accounting: conservative_reservations_not_provider_invoice.
- cost_mode: token_only or configured_price_reservation.
- limits: ip_per_minute, ip_per_day, user_per_minute, user_per_day, global_per_minute, global_per_day, daily_tokens, daily_cost_microusd, global_concurrency, actor_concurrency, max_output_tokens, translation_max_output_tokens, execution_timeout_seconds.
- usage: requests, cached_requests, reservations, real_reservations, reserved_tokens, reserved_cost_microusd, active_leases.
- recent: latest twenty-five reservations for that UTC day with id, endpoint, provider, model, status, input_tokens_reserved, output_tokens_reserved, cost_microusd_reserved, created_at, expires_at and user_id.

Status values are reserved, running, succeeded, failed, cancelled or expired. Expired leases are reflected as expired in the management response even before a subsequent reservation performs database cleanup. Prompt text, user messages, raw source addresses and provider API keys are not stored in these accounting tables or returned by this API. Source addresses are represented by SHA-256 hashes; this does not make guessable IP addresses anonymous.

Counters and reservations persist across restarts and are included in normal database backups. The service does not delete them automatically; establish a retention policy before changing accounting history. Do not manually remove current-day records to bypass budgets.
