# Anchor transaction fee protection

New signing on a real chain requires explicit positive values for all five settings:

- `ANCHOR_MAX_GAS_PRICE_WEI`: maximum accepted legacy gas price.
- `ANCHOR_MAX_TRANSACTION_FEE_WEI`: maximum gas limit multiplied by gas price for one signed transaction.
- `ANCHOR_DAILY_TRANSACTION_LIMIT`: maximum newly signed transaction attempts per UTC accounting day.
- `ANCHOR_DAILY_FEE_BUDGET_WEI`: total conservative maximum fee reservations per UTC signing day.
- `ANCHOR_MIN_BALANCE_WEI`: required wallet reserve remaining after the new transaction's maximum fee.

The defaults are zero, which blocks new real-chain signing. Supply limits in the configured chain's native base units; there are no built-in exchange rates, token price conversions or assumed fee prices. The contract call transfers zero native value. These caps cover execution gas on ordinary EVM chains; do not enable on a chain with additional fees outside gas limit times gas price without adding accounting for those fees.

`ANCHOR_LOCAL_FEE_EXEMPTION=true` only exempts an explicitly local development RPC (`hardhat`, `localhost`, `127.0.0.1`, `::1`) whose chain ID is 31337. Production must leave the flag false. A different chain on the same local URL cannot inherit this exemption.

Migration `e129_anchor_spend` follows `e128_attachments`. Every real signed attempt creates an `anchor_spend` reservation, atomically committed with the job's raw transaction and nonce before broadcast. The worker's existing PostgreSQL wallet lock serializes processing across worker instances. A separate transaction lock protects daily budget admission. One wallet must belong to one deployment/database; using the wallet externally bypasses application accounting.

Rebroadcasts reuse the same signed bytes and do not reserve or spend twice. Timeouts, failed database reconciliation and mined reverts do not refund reservations. A retry that signs a new transaction consumes a new reservation. UTC limits count the signing day; late broadcast or mining does not move a prior reservation to another day. These values are maximum fee reservations, not an actual gas invoice or a cap on the chain's mining-day expenditure. Database recovery can roll back accounting history; reconcile the wallet's signed/pending transactions before enabling new signing after a restore.

Policy rejections keep unsigned work queued with a reason and a sixty-second retry delay. Already signed work keeps its nonce and is still reconciled even when new-signing limits are exhausted or disabled. Before receipt lookup and broadcast, the service checks the signed EIP-155 chain ID against the current RPC. A changed RPC chain blocks the saved job without discarding its transaction. Synchronous `anchor()` and direct unaccounted `prepare()` are restricted to explicit local development.

The worker records balance and RPC availability in `anchor_wallet_health` at most once per minute, including when no tasks are queued. A sample older than three minutes is unavailable. No private key or RPC credential is returned by the management endpoint.

`GET /api/anchor/budget` requires a verified operator or administrator and sends `Cache-Control: private, no-store`. It returns UTC `day`, `limits_configured`, `limits`, `signed_transactions`, `reserved_fee_wei`, `balance_wei`, `wallet_available`, `wallet_checked_at`, `balance_low` and `daily_limit_reached`. Monetary totals are decimal strings. `opendpp.anchor.budget.budget_status(session)` supplies the same database-only state for metrics, without making a paid or public-network request from the API process.


The budget API returns monetary wei quantities, including the four monetary limit fields, as decimal strings to avoid JavaScript numeric rounding. The transaction count limit remains an integer. The Operations page exposes these exact values to verified administrators and operators. Production always disables the local exemption; development compose explicitly enables it only for the checked Hardhat chain.
