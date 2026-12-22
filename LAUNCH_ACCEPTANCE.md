# Formal-domain and mailbox launch acceptance

`scripts/launch_acceptance.py` checks the deployed public origin. It uses Python's standard library, normal certificate/hostname validation, bounded request times and response sizes. It never follows redirects while carrying account credentials. Run it from a machine outside the server network, so port checks describe public reachability from that machine.

The production domain, SMTP account and sender must already be configured using `scripts/check_production.py` and `compose.production.yml`. Configuration-format checks do not establish mailbox delivery. No public deployment or real mailbox has been validated by adding this tool.

## Read-only first pass

From the repository root in PowerShell:

```powershell
$publicOrigin = Read-Host 'Exact public HTTPS origin, without a trailing path'
python scripts/launch_acceptance.py --base-url $publicOrigin --report .runtime/launch-readonly.json
```

The default run creates no accounts and sends no mail. It checks a valid HTTPS connection, the branded homepage, security headers, HTTP-to-HTTPS redirection, and that `/internal/metrics`, `/readyz`, `/healthz`, `/docs`, `/redoc` and `/openapi.json` return 404 at the public origin. It probes TCP ports 5432, 5433, 8000, 8080, 8001, 3000, 3130, 9090, 9093, 9100, 8025, 1025 and 8545 on that exact host. Closed or timed-out connections mean unreachable from the checker, not proof about every interface, every port or cloud firewall configuration. `--skip-port-probe` leaves that check pending.

Optional checks require existing, explicitly supplied public records:

- `--passport-path`: copy the exact published Digital Link path from the workspace. The JSON-LD `@id` must equal the supplied HTTPS origin plus this path. The PNG QR download must succeed. Download that QR through the page and scan it with another device; interactive mode asks you to paste the actual opened URL. The device scan stays pending until you confirm it. HTTP image retrieval alone does not establish that a QR scans correctly.
- `--attachment-id` and `--attachment-sha256`: copy the ID and exact lowercase SHA-256 from a version's explicitly public attachment. The tool downloads it anonymously before creating any account session, compares bytes to the expected hash and checks download/nosniff headers. A private file must not be used for this public-download test.

## Registration, delivery and recovery

Use a new disposable username and an actual mailbox that you control. The tool will create an account, verify its registration email, reset its password and revoke its acceptance sessions. It does not delete this account afterwards. The tool does not sign or anchor records, upload files, grant privileges or change existing products. Do not supply an established user's identity.

```powershell
$publicOrigin = Read-Host 'Exact public HTTPS origin'
$testUsername = Read-Host 'New disposable test username'
$testMailbox = Read-Host 'Real test mailbox you control'
$passportPath = Read-Host 'Exact existing published Digital Link path'
$attachmentId = Read-Host 'Exact existing public attachment UUID'
$attachmentSha256 = Read-Host 'Exact SHA-256 from the version attachment'
python scripts/launch_acceptance.py --base-url $publicOrigin --report .runtime/launch-full.json --interactive --allow-account-writes --username $testUsername --email $testMailbox --passport-path $passportPath --attachment-id $attachmentId --attachment-sha256 $attachmentSha256
```

Passwords and mail codes are entered through hidden terminal prompts, not command arguments, environment variables or files. Codes must be read manually from the actual mailbox; this tool has no mailbox connector and cannot fetch or fabricate a production code. Successful API consumption of that code is required before mail delivery is marked passed. It waits for the existing shared 60-second mail cooldown before requesting a reset; do not run several account checks for the same mailbox at once.

The account sequence checks:

1. Registration and received registration-code consumption activate a verified account.
2. The production session cookie has Secure, HttpOnly, SameSite=Lax and Path=/.
3. Logout and login using the verified email work.
4. A received password-reset code changes the password.
5. A separately preserved copy of the prior session cookie fails at the server, and the old password fails, while the new password works.
6. Logout invalidates the resulting session. A best-effort logout also runs after intermediate errors.

The report excludes passwords, mail codes, mailbox details, response bodies and session-cookie values. It records only the origin, UTC timestamp, check names, states, bounded reason classes and whether every required check passed. It is not an access log or inbox export. Manual QR results are labeled `operator_device_scan`; mailbox-code results are labeled `mailbox_code_verified`. Store reports under `.runtime` or another restricted location.

Exit code 0 means every required check passed. Exit code 2 means a failed or pending check remains. Missing passport/file inputs, skipped mail checks and skipped port probes are pending, never passed. Fix failures, supply the missing real inputs and rerun. Existing registration attempts must be completed or reviewed before reusing that identity; the CLI deliberately does not overwrite or delete existing accounts.

## Local tool verification

`--local-test` permits HTTP only on localhost, 127.0.0.1 or ::1, labels the report `local_test`, and leaves HTTPS redirection, public port probing and Secure-cookie acceptance pending. Local verification is not production approval. Do not use it to bypass real HTTPS acceptance.

```powershell
python -m unittest scripts.test_launch_acceptance -v
```

The five tests use an isolated loopback HTTP server with test-only codes. They exercise read-only behavior, the full registration/reset/session sequence, rejected reset codes, detection of missing server-side session revocation, secret-free reports, Secure-cookie checks and prevention of cross-origin redirect following. They do not send real mail or connect to a public account.
