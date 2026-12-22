# Automated encrypted backups and offsite verification

The automation adds a host-side systemd job around the existing `scripts/backup_restore.py` backup and isolated restore verification. The script does not install or start a timer. No real cloud destination or credentials are included in the repository.

## Recovery boundary

Every successful run must complete these steps in order:

1. Acquire an operating-system lock shared by jobs using the same status directory.
2. Produce an encrypted business backup using the existing tool. Running web/API/worker/signer writers are briefly stopped by that tool, then resumed.
3. Restore the archive into the existing tool's isolated temporary database and compare database contents, attachment hashes and supplier-key decryption.
4. Upload the encrypted archive to an explicitly configured S3-compatible HTTPS endpoint.
5. Check remote length and SHA-256 metadata, download the complete object in chunks and independently hash its bytes. Multipart ETags are not treated as SHA-256.
6. Write a verified receipt, apply safe local retention and atomically update monitoring status.

A failed step returns a nonzero exit code. A failed or interrupted run never advances the last-success timestamp. Uploading an object without successful download verification does not count as a successful backup. Automatic remote deletion is deliberately absent; configure provider-side lifecycle/versioning according to the operator's retention policy. Retention must preserve enough history to recover from delayed discovery of corruption.

The scheduler runs at 03:15 UTC daily plus a randomized delay of up to ten minutes. This time is a template policy; change it for the deployment's maintenance window. `Persistent=true` catches up after a missed run. Kernel locks are released on process exit, so a leftover lock file does not prevent the next run. A hung process is observable through `in_progress`, attempt age and last-success age; investigate it before starting another backup.

## Install on the actual Linux server

The paths below are explicit template paths, not a discovered server layout. Adjust the unit and configuration together when the checkout lives elsewhere. Run with the deployment operator's administrative privileges. Docker daemon access allows administrative control of the host.

```sh
python3 -m venv /opt/originweave/.backup-venv
/opt/originweave/.backup-venv/bin/pip install -r /opt/originweave/scripts/requirements-backup.txt
install -d -m 700 /etc/originweave /var/lib/originweave/backups /var/lib/originweave/backup-status
install -m 600 /opt/originweave/deployment/backup.example.json /etc/originweave/backup.json
```

Fill the exact bucket, region, HTTPS endpoint and dedicated object prefix in `/etc/originweave/backup.json`. Every local path must be absolute. Do not place private credentials in the JSON endpoint URL, CLI arguments, environment examples or source control. Store S3 credentials separately in `/etc/originweave/s3-credentials.json`, mode 0600:

```json
{
  "access_key_id": "",
  "secret_access_key": ""
}
```

An optional `session_token` is accepted for temporary credentials; arrange its renewal outside this timer before it expires. Use a dedicated storage account and bucket/prefix permission restricted to the required upload/download operations. The script does not need object deletion or listing permission. New archives use unique names and are encrypted before upload. Downloads for verification consume network traffic; check storage and transfer charges with the chosen provider.

Place the matching Fernet backup key at the configured `key_file` (template `/etc/originweave/backup_key`, mode 0600), and keep a separately protected copy off the application server. The running job needs this key to create and verify encrypted archives; losing every copy makes the archives unusable. This key is distinct from the signer master key. The archive and the decryption key must not be stored together in the same remote backup prefix.

Set `BACKUP_STATUS_DIR=/var/lib/originweave/backup-status` in the production deployment environment. It must equal the parent directory of `status_file` from `backup.json`; the API needs the directory mounted read-only to observe atomically replaced status files. Set BACKUP_ARCHIVE_DIR to the exact backup_dir as well; the API reads filesystem capacity through a read-only mount of those encrypted archives. The API does not need S3 credentials or the backup decryption key.

Run one full job manually and inspect the status before enabling the timer:

```sh
/opt/originweave/.backup-venv/bin/python /opt/originweave/scripts/automated_backup.py --config /etc/originweave/backup.json
systemd-analyze verify /opt/originweave/deployment/systemd/originweave-backup.service /opt/originweave/deployment/systemd/originweave-backup.timer
install -m 644 /opt/originweave/deployment/systemd/originweave-backup.service /etc/systemd/system/originweave-backup.service
install -m 644 /opt/originweave/deployment/systemd/originweave-backup.timer /etc/systemd/system/originweave-backup.timer
systemctl daemon-reload
systemctl enable --now originweave-backup.timer
systemctl list-timers originweave-backup.timer
```

These commands are operator instructions; they have not been executed on the user's future server. A successful local fixture test is not proof of real bucket permissions or real server recovery. On the actual deployment, also exercise disaster recovery on a separate recovery host with the matching image, settings and separately retrieved backup key. The existing restore command requires an exact project confirmation and takes a rollback backup first.

## Monitoring status contract

`status_file` is written atomically with mode 0600. Its containing directory must be readable by the deployment API's runtime user; do not make it publicly served. It contains no cloud keys, endpoint URLs, database DSNs or full local paths.

| JSON field | Meaning |
| --- | --- |
| `schema_version` | Integer 1 |
| `last_attempt_at` | Unix UTC seconds when the current/last locked run started |
| `last_success_at` | Unix UTC seconds after all verification and retention steps succeed, or null before first success |
| `last_remote_success_at` | Unix UTC seconds of the last fully successful verified offsite run, or null |
| `in_progress` | True while the locked run is executing; remains true after an abrupt process kill until the next run |
| `failed` | True after a handled failure; false during a fresh attempt and after success |
| `failure_stage` | Empty on success; `configuration`, `backup`, `verify`, `upload`, `remote_verify` or `retention` on failure |
| `remote_verified` | True only for the most recent complete successful run |
| `local_archive` | Successful archive basename, present after success |
| `sha256`, `byte_size` | Digest and size of the encrypted successful archive, present after success |

Backup/verification subprocess output and provider exceptions are captured rather than forwarded to logs. The CLI emits only a generic failure; authorized operators can inspect the protected status file to identify the stage. `remote_verify` includes the object upload and download verification operations. Alert routing is provided by the deployment monitoring integration; this script itself does not send messages.

## Retention and resource behavior

The default `retain_local` is 7 and values below 2 are rejected. Retention only removes regular files matching `originweave-auto-YYYYMMDDTHHMMSSZ-<12 lowercase hex>.owbackup` when a matching `.verified.json` receipt records remote verification and its size/hash still match the actual file. Other archives, failed or unverified runs, changed files, symlinks and unrelated files are preserved. The current successful archive is always preserved, including after a clock correction.

Failed/unverified files need operator review and still occupy disk. Monitor free disk space; do not blindly delete the only recoverable copy to make room. The underlying business backup and restore tool currently buffer archives in memory. File transfer verification is streamed, but this does not remove the underlying archive creation memory requirement. Capacity-test the deployment with representative database and attachment volume before increasing storage quotas.

Offline tests:

```sh
python -m unittest scripts.test_automated_backup scripts.test_backup_attachments -v
```

The S3 integration test uses boto3 against a temporary loopback HTTP stub; production configuration rejects HTTP endpoints. No real cloud account, mail recipient or paid chain is contacted by those tests.


The service template now uses a two-hour timeout, MemoryHigh=512M, MemoryMax=768M and TasksMax=64. Adjust these limits before operating on a larger archive. ExecStopPost records service_termination failures (including OOM) while preserving the previous successful backup timestamps. A forced termination can leave application writers stopped; inspect the compose service state before manually restarting them. See PRODUCTION_READINESS.md for the monitoring rules and external-host-outage limitation.
