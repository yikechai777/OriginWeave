# Email account lifecycle

See [AI_AND_EMAIL.md](AI_AND_EMAIL.md) for the encrypted email queue, retry behavior, delivery status and external SMTP setup.

The API requires an explicit SMTP configuration and a separate HMAC secret file before public registration works. Never send OTPs to the browser or API logs. Development uses the local Mailpit inbox; it is not an external email service.

## Configuration

- `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`
- `SMTP_USERNAME`, `SMTP_PASSWORD_FILE` (optional for the local mail catcher)
- `SMTP_STARTTLS=true` or `SMTP_SSL=true` for remote email delivery. Both modes verify certificates.
- `AUTH_CODE_SECRET_FILE`: file containing at least 32 random bytes. Keep it private and include it in encrypted backups.

Email local parts retain their spelling and case. Domains are normalized to lowercase by email-validator. International local parts are rejected because SMTPUTF8 delivery is not supported. Existing usernames retain their exact spelling and case; new usernames cannot contain @ to keep email login unambiguous.

## Endpoints

All POST requests require an allowed Origin. Verification codes have eight digits, expire after ten minutes and allow at most five attempts. Codes are stored as keyed HMACs. New requests invalidate old codes for the same address and purpose. Requests have a sixty-second resend cooldown, five requests per address per hour and twenty per source address per hour. PostgreSQL advisory locks serialize those counters across processes; challenge consumption uses a conditional database update.

- `POST /api/auth/register`: `{username,email,password}`. Returns 202 `{challenge_id,message}` without a login cookie. The new member remains inactive.
- `POST /api/auth/email/resend`: `{email}`. Resends only pending registration challenges. Generic response for other addresses.
- `POST /api/auth/email/verify`: `{challenge_id,code,password}` for registration. The password is set again at verification so an email owner never inherits a password set by an attacker before verification. Registration password must be at least twelve characters. A valid code is single-use; successful verification activates the account and starts an eight-hour session.
- `POST /api/auth/login`: `{username,password}`. The username field accepts the exact existing username or a verified email. Returns `{username,role,email,email_verified}` and an HttpOnly session cookie.
- `GET /api/auth/me`: the same identity fields.
- `POST /api/auth/email/bind`: authenticated old accounts submit `{email,password}` and must reauthenticate with their current password. They receive a challenge; verification uses `{challenge_id,code}`. To resend, call this authenticated endpoint again. Already verified accounts cannot change email using this route.
- `POST /api/auth/password/forgot`: `{email}`. Always returns the same 202 response shape for known and unknown accounts. Only active accounts with verified email receive reset mail.
- `POST /api/auth/password/reset`: `{challenge_id,code,password}`. Returns `{ok:true}`; revokes all sessions and outstanding challenges, clears the browser cookie, and requires a normal login afterward.

A login to a legacy account is allowed so it can bind email. Product writes, anchoring, and supplier issuance require verified email for every role. Administrator disabling also cancels pending activation and invalidates outstanding codes. Roles and product ownership are preserved when binding an email.

## Delivery and limits

In inline mode, used by the Windows preview, SMTP has a ten-second timeout. A send failure returns 503 and rolls back account and challenge creation while preserving the rate-limit record. In queued mode, the request commits the challenge and an encrypted outbox entry together. The worker delivers the email and retries transient failures. A 202 response in queued mode confirms acceptance of the request. Rate limits use the ASGI source address, so configure proxy trust for production. Password recovery returns the same response shape for known and unknown addresses.

Mailpit must not be exposed publicly. Delivery credentials, HMAC secret, reset codes and verification codes must never be logged. Password recovery does not grant supplier signing or administrator permissions.

## Local inbox and interrupted registration

Run `python scripts/setup_runtime.py` before starting development services. It creates `.runtime/auth_code_secret` only if absent and preserves existing credentials. Do not delete or rotate this file merely to restart the app: outstanding codes depend on it.

With the development compose stack running, open `http://localhost:8025` to read verification and password-reset messages captured by Mailpit. SMTP is internal on port 1025; the inbox is bound only to host loopback. These messages do not go to external recipients. An address such as `member@example.com` can be used for development; reserved `.test` recipient domains may be rejected by the email validation library.

For a Windows preview with an existing SQLite database, extract the Windows archive from the [Mailpit releases](https://github.com/axllent/mailpit/releases/tag/v1.31.5) to `.runtime/mailpit` so that `mailpit.exe` is directly in that directory. Run `python scripts/setup_runtime.py` if the local authentication secret has not been initialized. From the repository root, run each line in its own PowerShell terminal:

```powershell
.\scripts\Start-LanPreview.ps1 -Service Mailpit
.\scripts\Start-LanPreview.ps1 -Service Api -Address 127.0.0.1 -LocalMail -DatabasePath .preview/rebrand-preview.sqlite3
.\scripts\Start-LanPreview.ps1 -Service Web -Address 127.0.0.1
```

Pass your existing preview database path if it differs. Open `http://127.0.0.1:3130/workspace` to register and `http://127.0.0.1:8025` to read the code. The Windows helper binds the inbox and SMTP to loopback; it uses port 2525 for SMTP and delivers to the local inbox. Configure external SMTP separately for a deployed service.

The account panel keeps only the pending challenge identifier, email, flow type and expiry in tab-scoped session storage. It never persists passwords or verification codes. Refreshing the page resumes an unexpired verification or reset challenge. Expired challenges return to requesting a new code. If the tab is closed or browser storage is unavailable, choose **Verify an existing registration** from Sign in and request a new code for the registration email. Registration verification always requires setting and confirming a password, including after resending a code. Old-account binding resends require the current password again.

## Account security center

Migration `e123_account_security` adds a separate random UUID for each login session and a bounded User-Agent summary. Existing cookies continue to work after migration; no raw token or token hash is returned to the browser. Older sessions have an empty device summary. Device text is untrusted, may be spoofed, and is not used for authorization. This feature does not store IP addresses.

- `GET /api/auth/sessions` returns `{items:[{id,created_at,expires_at,is_current,user_agent}]}` for the authenticated user's unexpired sessions.
- `DELETE /api/auth/sessions/{id}` revokes only the caller's session and returns `{ok:true,signed_out:boolean}`. Revoking the current session clears its cookie. Unknown and other users' identifiers return the same 404.
- `POST /api/auth/sessions/revoke-others` preserves the current session and returns `{ok:true,revoked:number}`. The count includes expired rows removed during cleanup.
- `POST /api/auth/password/change` accepts `{current_password,new_password}`. The new password needs at least twelve characters and must differ from the current password. Success revokes every old session and every outstanding email challenge, rotates the browser cookie, and returns the same Identity response as login. Other browsers must sign in again. Ten incorrect current-password attempts in fifteen minutes temporarily block this operation and are audited.

All authentication responses have `Cache-Control: no-store`. Mutations require the allowed Origin and record the acting account. User rows are locked and re-read before security mutations; login rechecks the verified password hash under that lock so an in-flight request cannot revive disabled access or issue a session based on a replaced password.
