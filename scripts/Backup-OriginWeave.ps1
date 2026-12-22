param(
    [Parameter(Mandatory=$true)][ValidateSet("backup", "verify", "restore")][string]$Action,
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$KeyFile,
    [string]$ComposeFile="compose.production.yml",
    [string]$EnvFile=".env.production",
    [string]$Project="originweave",
    [string]$SecretDirectory=".runtime/production",
    [string]$ConfirmRestore=""
)
$ErrorActionPreference = "Stop"
$scriptPath = Join-Path $PSScriptRoot "backup_restore.py"
$arguments = @($scriptPath, $Action, "--archive", $Archive, "--key-file", $KeyFile, "--compose", $ComposeFile, "--env-file", $EnvFile, "--project", $Project, "--secret-dir", $SecretDirectory)
if ($ConfirmRestore) { $arguments += @("--confirm-restore", $ConfirmRestore) }
& python @arguments
if ($LASTEXITCODE -ne 0) { throw "Backup/restore operation failed (exit $LASTEXITCODE)." }
