# OriginWeave operations

The local stack now includes an API, a private signing service and a separate anchor worker.

## Local upgrade

Run from the OpenDPP directory.

```powershell
python scripts/setup_runtime.py
python scripts/upgrade_operations.py
```

The setup reads an existing running API's chain signing key, or ANCHOR_PRIVATE_KEY from the process environment. For a fresh installation, supply the worker signing key before setup. Secret values are written under the git-ignored .runtime directory.

On Windows, restrict the directory to the current account before using it.

```powershell
$runtimePath = (Resolve-Path -LiteralPath '.runtime').Path
$currentIdentity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
icacls $runtimePath /inheritance:r /grant:r "${currentIdentity}:(OI)(CI)F"
```

The upgrade script encrypts a database backup using the signer master key, imports and verifies existing supplier keys, applies migrations, provisions the initial admin account, and starts the worker. The first account is in .runtime/initial-admin.json. The script resets that account's password and invalidates its sessions when rerun.

Open http://localhost:3130/operations and sign in. Published passport views remain accessible without a session; drafts are private. New users register with a username, email and password, then activate their member account with the emailed code. Registration alone does not start a session. Existing accounts can sign in and must bind/verify an email before writing products or using signing/anchoring operations; their roles and ownership remain unchanged. Members can create products and add passports only to their own products. Existing unassigned demonstration products remain manageable by operators and administrators.

## Account and supplier provisioning

Passwords must contain at least 12 characters. Interactive commands prompt without echoing the password.

```powershell
docker compose exec api python -m opendpp.admin user operator-name --role operator
docker compose exec api python -m opendpp.admin user issuer-name --role issuer
docker compose exec api python -m opendpp.admin supplier "Supplier name"
docker compose exec api python -m opendpp.admin grant issuer-name SUPPLIER_UUID
docker compose exec api python -m opendpp.admin revoke issuer-name SUPPLIER_UUID
docker compose exec api python -m opendpp.admin disable issuer-name
```

Use the exact supplier UUID returned by the provisioning command. The signer generates a new random Ed25519 key and returns only public metadata. Roles are admin, operator, issuer and member. Admin can perform all operations. Operator can create products/passports and enqueue anchor tasks. Issuer can sign only for explicitly granted suppliers. Member can create products and add passports to products they own. Resetting an account password or disabling it invalidates its sessions.

Migrated demonstration suppliers retain their existing DIDs and deterministic demonstration keys. Their seeds are public in seed/load_seed.py. Provision new suppliers for actual signing identities.

Login and successful email verification start an eight-hour HttpOnly SameSite=Lax session. Mutating authenticated requests must include an allowed Origin header. Browser calls include credentials. For HTTPS deployments set SESSION_COOKIE_SECURE=true and configure explicit CORS origins. Production uses one origin for API and viewer. POST /api/auth/register accepts {username,email,password} (password at least twelve characters), returns HTTP 202 with {challenge_id,message}, and leaves the member inactive without a cookie. POST /api/auth/email/verify accepts the challenge ID, eight-digit code and chosen password for registration; successful verification activates the account and starts a session. Role injection is rejected. Login accepts an exact existing username or verified email in the username field. Existing username case/spelling is preserved; email local parts are preserved and domains are normalized by the email validator. New usernames cannot contain @. Mail requests have a sixty-second cooldown, five requests per address per hour and twenty per source per hour; codes expire after ten minutes and allow five attempts. See [EMAIL_ACCOUNTS.md](EMAIL_ACCOUNTS.md) for the full binding, recovery, throttling and delivery contract. Development mail is captured by Mailpit at http://localhost:8025; it is not sent externally.

## Signing keys and backup

Only the signer mounts the encrypted supplier key volume and signer_master_key file. The API mounts the service token but has no supplier private-key column or chain signing key. The worker exclusively mounts anchor_key.

Keep encrypted database backups, the signing-key volume and the master key recoverable. A database backup alone cannot restore external signing keys. Store a separate restricted copy of the master key. Do not rotate or delete the master key without re-encrypting the key volume.

The e118_operations migration exports and verifies each supplier key before dropping its database column. Its downgrade intentionally refuses to reconstruct private keys in the database.

To decrypt a backup, use Fernet with the same .runtime/signer_master_key and restore the result with pg_restore into a separate database first. Encrypted backups use the filename pre-operations-TIMESTAMP.dump.enc.

## Anchor jobs

POST /api/anchor/{record_id} returns HTTP 202 with a persistent task. GET /api/anchor/jobs/{job_id} returns its status. POST /api/anchor/jobs/{job_id}/retry retries a failed task.

States are queued, prepared, submitted, confirmed and failed. The worker commits the signed transaction, nonce and predicted transaction hash before broadcasting. On restart it checks the existing transaction receipt and reuses the saved transaction. A mined successful transaction is reconciled into an anchor proof even if a database write previously failed.

PostgreSQL advisory locking serializes all worker instances sharing the same database and signing wallet. Do not use that wallet from another sender or another database. All workers for that wallet must use the same deployment and database. The application continues to work while the worker is offline, with queued jobs preserved.

Preparation failures stop after five attempts. Prepared or submitted transactions keep their nonce while receipt lookup and rebroadcast use bounded exponential backoff. Reverted transactions are marked failed and can be retried with a fresh nonce. Pending transactions are rebroadcast unchanged. Automatic gas-price replacement and finality-depth policies are not implemented.

The Operations page polls task status. The regulator view exposes confirmed proofs. Audit events record actor names, actions, target IDs and timestamps. Administrators see all events, other roles see their own.

## Catalog API

GET /api/products and GET /api/dpp preserve their list response shape, with default limit=25, maximum limit=100 and offset-based pagination. X-Total-Count carries the count. Product listing supports exact gtin filtering. Passport listing supports exact gtin and lot filtering.

GET /api/catalog/passports returns an envelope with items, total, limit and offset. Public results contain only the latest published revision for each product/lot/serial identity; drafts are private. Each item contains id, product_id, lot, serial and identification with revision metadata. It omits composition and other complete passport data. The web directory and Operations use this endpoint. Retrieve a full published record by GET /api/dpp/{record_id}.

## Validation

New passport writes enforce schema version, calendar dates, material total, certificate date order, GTIN/product consistency and lot/serial consistency. A serial requires a lot. The manufacturing batchNumber, when supplied, must equal the lot. Existing records are preserved by migration.

## Verification

Run the API suite and web checks after changing the stack.

```powershell
docker compose exec -T api pytest -q
docker compose exec -T api ruff check src/ tests/
docker compose exec -T web pnpm exec tsc --noEmit
```

## Production deployment (public launch)

`compose.production.yml` is a standalone deployment; do not combine it with the development compose file. Only Caddy publishes ports 80/443. PostgreSQL, signer, worker and Prometheus have no host ports. Caddy automatically obtains and renews TLS certificates for `PUBLIC_HOST`, forwards `/api/*` to the API and all other public routes to Next.js. `/internal/*`, health, OpenAPI and API documentation are blocked at the public proxy. Public credentials use Secure HttpOnly cookies. Browser API and viewer share one origin.

Prepare a server with Docker Compose, Python 3 and `cryptography`. Point the real DNS hostname at that server and permit inbound TCP 80/443 (UDP 443 optional). Configure an SMTP service with a verified sender and working delivery; configure its SPF/DKIM/DMARC as required by that provider. Supply a deployed anchor contract, HTTPS RPC and a separately funded signing wallet. This repository does not provision a domain, mail provider or public blockchain deployment.

1. Copy `.env.production.example` to `.env.production` and fill its explicit values. `POSTGRES_PASSWORD` must be at least 64 cryptographically random hexadecimal characters. It is used in the database DSN, so do not use arbitrary URL characters.
2. Run `python scripts/prepare_production.py`. Put the actual worker private key in `.runtime/production/anchor_key` and SMTP password in `.runtime/production/smtp_password` (an empty password file is permitted for a relay without SMTP authentication). Restrict this directory to the service operator. Never reuse the local Hardhat key. Preserve the signer master key; replacing it loses access to supplier keys. Store the independently generated `backup_key` in a separate, access-controlled location off the server.
Before starting the full production stack, configure a real notification destination and render its secret configuration with `python scripts/configure_alerts.py --env-file .env.production`; see PRODUCTION_READINESS.md.

3. Run `python scripts/check_production.py`, then `docker compose --project-name originweave --env-file .env.production -f compose.production.yml config --quiet`. The preflight validates settings and files; it does not establish delivery or service reachability.
4. Build both authoritative images with `docker compose --project-name originweave --env-file .env.production -f compose.production.yml build api web`. The signer, migration job and anchor worker use exactly the originweave-api:production image built by the API service; they do not pull an independently maintained signer image. Rebuild after any backend change before starting those services.
5. Run `docker compose --project-name originweave --env-file .env.production -f compose.production.yml up --pull never --force-recreate --exit-code-from migrate migrate`. This starts the database and signer, waits for them to be healthy and runs alembic upgrade head. The one-shot migration job must finish successfully; API and worker startup are gated on that result. The current migration head is e131_passport_story, following e130_email_delivery, which creates the email outbox. A fresh database contains no sample products; existing accounts receive unverified email state and existing records become published version 1. If migrating an older deployment with database-held supplier keys, follow the key import/verification procedure above before dropping the legacy column. Migration errors stop launch; do not mark a migration applied manually.
6. Create the initial administrator interactively with `docker compose --project-name originweave --env-file .env.production -f compose.production.yml run --rm api python -m opendpp.admin user admin --role admin`. Then start the internal services with `docker compose --project-name originweave --env-file .env.production -f compose.production.yml up -d --pull never postgres signer api web anchor-worker email-worker prometheus alertmanager`. Configure and verify the first off-host backup using BACKUP_AUTOMATION.md, run `python scripts/check_production.py --launch`, and start the public proxy with the same compose command ending in `up -d --pull never caddy`. The CLI-created administrator must sign in and bind/verify a mailbox through the UI before performing product writes, supplier signing or chain anchoring; the CLI does not bypass email verification.
7. Check `https://YOUR_HOST`, complete real mailbox registration and account recovery, scan a freshly downloaded QR code on another device, and verify that the viewer URL uses the public hostname. Exercise an actual anchor job on the selected network before advertising chain evidence. Rebuild the web image when the public hostname changes: Next.js embeds public environment variables during build.

Runtime secrets and backups are excluded from Git and Docker build contexts. The production API image is frozen (no reload or source mounts); the web image runs the standalone Next.js server. For upgrades, create and verify a backup, stop web/API/worker writers, rebuild api web, rerun the migration job with --force-recreate --exit-code-from migrate, and recreate the services from the freshly built images using up -d --pull never. Do not run schema migrations while an older API/worker is still processing requests. e122_lifecycle intentionally refuses downgrade because that would discard history; recover by restoring a verified backup and running the matching application version. Treat Docker daemon access as administrator access: container environments include the database DSN.

## Error monitoring and readiness

The API emits JSON request events with a generated `request_id`, route template, method, status and duration. It does not record raw paths, query strings, request bodies, cookies or exception messages. Unexpected errors return a generic message and the correlation ID. Production Uvicorn access logging is disabled to avoid duplicating raw URL logs. `/readyz` checks the database with a four-second deadline. Docker health status is visible through `docker compose ... ps`; a failed healthcheck alone does not restart a running container.

Prometheus scrapes token-protected `/internal/metrics` every 30 seconds. It persists 15 days of data and evaluates API availability, database availability and sustained server-error rules. HTTP labels use route templates, keeping user IDs and mailbox addresses out of metric labels. Counters are per API process and reset on restart; the supplied production API uses one process. Prometheus is internal. Operators can inspect its UI through an SSH tunnel to an explicitly loopback-bound temporary port override; never expose it publicly without authentication. Alert rules produce states in Prometheus; external email/chat/pager notification is not configured until an actual notification destination is supplied. Check application logs with `docker compose ... logs --since 1h api` and use the returned request ID to correlate failures.

## Encrypted backups and recovery

`Backup-OriginWeave.ps1` wraps `backup_restore.py` without piping PostgreSQL binary output through PowerShell text encoding. The archive contains a custom-format PostgreSQL dump, encrypted supplier key files, signer master/token, chain signing key, metrics token, email-code secret, SMTP password, optional real-AI key, version attachment blobs and the production environment file. The database includes email_challenges, verification/pending state, sessions, audit events, grants and all draft/revision records. The bundled auth_code_secret must match challenge HMACs; a database alone cannot restore unexpired verification challenges. Ordinary expiry and single-use rules continue after recovery, and users can request new codes. The entire bundle is authenticated and encrypted under a separate Fernet backup key. Retain the backup key off-host; losing it makes backups unrecoverable. Treat both archive and key as restricted credentials.

Create a backup (brief write downtime):

```powershell
./scripts/Backup-OriginWeave.ps1 -Action backup -Archive ./backups/launch.owbackup -KeyFile /path/to/off-host-backup-key
./scripts/Backup-OriginWeave.ps1 -Action verify -Archive ./backups/launch.owbackup -KeyFile /path/to/off-host-backup-key
```

Backup stops running web/API/worker/signer services, captures database, attachment files and signer state consistently, then restarts only services that were already running. Stop any external admin/provisioning scripts during this window. It does not stop PostgreSQL. Verification restores into an automatically named, isolated temporary database, compares per-table row counts and sorted-content digests against the source manifest, checks attachment SHA-256 and byte size against every active database reference, decrypts every supplier-key file with the archived master, and drops the temporary database. It leaves the live database and signer volume untouched. Run and retain a successful verification after each backup and periodically on a separate recovery host. Arrange an off-host backup schedule through the deployment operator; no scheduler has been enabled on this workstation.

To restore the live deployment, explicitly name the exact project:

```powershell
./scripts/Backup-OriginWeave.ps1 -Action restore -Archive ./backups/launch.owbackup -KeyFile /path/to/off-host-backup-key -ConfirmRestore originweave
```

Restore stops writers and creates a separate encrypted `.before-restore-*` rollback archive without restarting writers in between, then restores and validates the database, restores attachment blobs, supplier keys and runtime secrets, and restarts services on success. On a restore failure writers remain stopped for operator recovery. Existing container secrets are written in place so their mounted paths remain usable. Restore does not replace the active environment file (domain, routing and connection configuration must match the recovery host); it is preserved in the encrypted archive. Recover it offline using Python `cryptography.fernet.Fernet(key).decrypt(...)` and `tarfile`, writing only the `environment` member to a protected location. Never extract arbitrary member paths. On a fresh recovery server create an empty database and signer volume using the matching compose project/settings first, then run restore; its prerequisite rollback backup captures that empty state. After restoring, recreate API/worker containers if any environment values changed.

Restore first loads and validates the archive into a new temporary database, then swaps database names while writers are stopped. This also removes tables introduced by migrations newer than the backup; merely using pg_restore --clean would leave such tables behind. The pre-restore database is retained under an originweave_before_restore_* name until supplier keys and secrets have also been restored successfully, then removed. If restoring keys or secrets fails after the swap, writers remain stopped and that previous database remains available for operator recovery alongside the encrypted rollback archive. Verify all components before restarting; do not upgrade the restored schema with a newer image until a rollback decision is final.

The backup implementation buffers the archive and digest calculations in memory and is intended for this initial product deployment. Large installations should move to streaming encrypted backups and a managed database PITR strategy. Disk volumes for Prometheus and Caddy certificate cache are not part of business backups; metrics history can be regenerated and certificates reissued. Supplier keys, master keys and database state cannot.


## Draft controls rollback boundary

`e124_draft_controls` deliberately rejects every Alembic downgrade. Earlier lifecycle code only protects `draft` records and would treat retained `discarded` records as public; dropping `edit_revision` would not remove that exposure. Do not deploy an older application image against a database containing discarded drafts. Roll back by restoring a verified database backup together with its matching application image and related signer state, using the restore procedure above. Never manually alter the Alembic revision to bypass this boundary.

## AI budgets

See [AI_LIMITS.md](AI_LIMITS.md) for persistent AI admission limits, conservative budget reservations, expiring concurrency leases, provider failure behavior and the administrator usage API. These are configured product policies, not provider invoice totals.



## Current trust and evidence controls

See [TRUST_REVIEWS.md](TRUST_REVIEWS.md) for GTIN claims and supplier reviews, [AI_LIMITS.md](AI_LIMITS.md) for persistent AI quotas and configured-price spending reservations, and [ATTACHMENTS.md](ATTACHMENTS.md) for version files. Real AI is disabled unless an operator supplies the API secret, both positive model prices and a positive daily currency ceiling. These inputs are not live price discovery or a provider invoice.

Format 2 backups include attachments and their metadata fingerprints. Restore removes newer attachment blobs only inside the isolated attachment store and restores the archived set. The scripts buffer archive bytes in memory; allow memory headroom for the stored file total on small servers. A successful database-only restore does not establish attachment recoverability.


## Launch readiness updates

The production migration head is now e129_anchor_spend. See [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md) for service resource/log limits, Alertmanager receivers, host metrics, deployment gates and outstanding external checks. See [BACKUP_AUTOMATION.md](BACKUP_AUTOMATION.md) for the verified S3-compatible backup timer, [LAUNCH_ACCEPTANCE.md](LAUNCH_ACCEPTANCE.md) for real-domain/mail acceptance, and [ANCHOR_BUDGETS.md](ANCHOR_BUDGETS.md) for persistent chain spending reservations. Notification receiver secrets are included in new encrypted backup bundles; restoring an older archive leaves these optional notification files empty and requires reconfiguration.
