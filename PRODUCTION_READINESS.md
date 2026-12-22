# Production readiness and remaining live checks

This deployment targets a Linux server with Docker Compose and systemd. No public server, mailbox, object-storage destination or external notification recipient has been configured by this development run. The commands below prepare and verify those integrations after their exact settings are supplied. Never paste passwords or private keys into chat or command-line arguments.

## Preparation

1. Follow `OPERATIONS.md` for the domain, HTTPS proxy, production secrets, database migration and initial administrator. The current migration head is `e129_anchor_spend`.
2. Review `compose.production.yml` resource settings against the actual server. Every service now has a memory ceiling, CPU ceiling, process limit and rotating `json-file` logs (10 MB × 3 files per container by default). These are starting limits, not measured sizing or reserved memory. API/web images should be built before the first public launch; changing the public hostname requires rebuilding the web image. The bundled Geist fonts no longer require Google Fonts downloads during builds.
3. Run `scripts/prepare_production.py` to generate missing secrets. Existing secrets are preserved. Put a generic Alertmanager-compatible HTTPS receiver URL in `RUNTIME_DIR/alert_webhook_url`, or set `ALERT_EMAIL_TO` with the actual recipient. Run `python scripts/configure_alerts.py --env-file .env.production`. The email notifier requires STARTTLS, including when registration email uses a different SMTP transport; use an appropriate relay or generic webhook if the sender only supports implicit TLS. A generic webhook is the Alertmanager JSON protocol, not an arbitrary chat robot API.
4. Validate the generated configuration with the pinned Alertmanager image: `amtool check-config /run/secrets/alertmanager_config` inside that container. The generated config and webhook secret remain outside Git. Recreate the Alertmanager service after changing secret files. Keep any SMTP password in its mounted secret file.
5. Configure and run one full off-host backup as described in `BACKUP_AUTOMATION.md`, then enable its systemd timer. Set `BACKUP_STATUS_DIR` to the exact parent directory of the configured `status_file`, and `BACKUP_ARCHIVE_DIR` to its exact `backup_dir`. The API mounts these directories read-only; it has no backup decryption key. Never enable the timer using the unfilled example settings.
6. Run `python scripts/check_production.py --launch`. This requires a configured notification receiver and a fully verified remote backup within the preceding 26 hours. It validates local configuration/status; it does not prove external inbox delivery or public reachability.
7. Run the interactive live acceptance in `LAUNCH_ACCEPTANCE.md`. Unexecuted mail, account, file and QR checks remain pending and cause an incomplete report. Verify notification delivery to the selected real recipient separately.

## Monitoring and notification behavior

Prometheus now sends alert groups to Alertmanager. Both services have persistent data volumes and no published host ports. Because file-backed Compose secrets retain root-only host permissions, these two services run as UID 0 with all capabilities dropped except DAC_OVERRIDE (needed for existing data-volume ownership), a read-only root filesystem, a bounded temporary filesystem and no-new-privileges. They mount only their own required secrets, never signing keys or the Docker socket. The API exports filesystem capacity for the attachment volume and the configured backup archive directory, plus memory figures read from the Linux-visible /proc/meminfo. It reads capacity only, without scanning archive contents. It mounts no host root filesystem or Docker socket. These metrics describe the filesystems holding project data and Linux-visible memory; they are not a survey of every host mount or Windows physical memory. Missing or invalid capacity inputs alert explicitly.

Alerts cover API/DB availability, server errors, unavailable storage/memory measurements, low project filesystem space, low Linux-visible available memory, backup failure, invalid/missing backup state, backup freshness, stuck backup tasks, notification failure, chain-wallet observations, low wallet reserve and daily chain limits. Space/memory thresholds are a starting policy (ten percent, sustained five minutes); adjust them after measuring the chosen server. Backup freshness allows 26 hours for the daily timer; operations in progress for two hours alert.

An Alertmanager process cannot notify while its own host or network is completely down. Configure an independent external HTTPS uptime monitor with a real recipient before relying on whole-server outage notifications. Internal alerting does not replace this independent check. Notification retries prove a receiver accepted a request; mailbox spam filtering and a person's receipt still require live acceptance.

To send an explicit test alert after configuring a real destination:

```sh
docker compose --project-name originweave --env-file .env.production -f compose.production.yml exec -T alertmanager amtool --alertmanager.url=http://localhost:9093 alert add alertname=OriginWeaveDeliveryTest severity=info --annotation=summary="OriginWeave notification delivery test"
```

Wait for the notification at the configured destination. Alertmanager's `alertmanager_notifications_failed_total` records failed sends, and notification-service scrape failures also alert. The monitoring stack must be running for these alerts to be evaluated and delivered.

## Backup service termination

The systemd template bounds backup-process memory (512 MB high watermark, 768 MB maximum) and runtime (two hours). Its `ExecStopPost` hook records a failure when OOM or termination bypasses the Python cleanup path. Tune these limits for the actual dataset and available RAM. The current encryption/archive implementation buffers data in memory; larger datasets require streaming backups or a larger recovery machine.

Backups briefly stop application writers for a consistent snapshot. If the backup process is forcefully terminated during that interval, inspect the service state and persistent data before restarting writers. API-down and backup freshness alerts expose this condition. Do not delete an unverified archive to hide a failed backup.

## Chain spending protection

See `ANCHOR_BUDGETS.md`. All five real-chain limits default to zero, so new paid signatures stay disabled until explicitly configured. Production hardcodes the development exemption off. The worker stores maximum execution-fee reservations alongside the raw transaction and nonce; rebroadcast does not consume another reservation. The Operations page shows exact integer text for wei quantities, daily usage and wallet health. Those values are conservative reservations, not actual gas receipts; additional chain-specific fees need an explicit accounting policy.

## Local validation

```sh
docker compose run --rm --no-deps -T api uv run --no-sync pytest -q
docker compose run --rm --no-deps -T api uv run --no-sync ruff check src tests
python -m unittest scripts.test_automated_backup scripts.test_backup_attachments scripts.test_launch_acceptance scripts.test_configure_alerts scripts.test_backup_service_failure scripts.test_production_gate
docker run --rm --entrypoint /bin/promtool -v "$PWD/deployment:/etc/prometheus:ro" prom/prometheus:v3.2.1 test rules /etc/prometheus/alerts.test.yml
```

The host-side tests require the dependencies in `scripts/requirements-backup.txt`. Local SMTP/HTTP/S3 fixtures must never be described as a completed public-domain or real-mailbox acceptance.
