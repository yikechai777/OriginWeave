param(
    [Parameter(Mandatory)][ValidateSet('Api', 'Web', 'Mailpit')][string]$Service,
    [string]$Address,
    [string]$PreviewDir,
    [string]$DatabasePath,
    [switch]$LocalMail
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$mailpitSmtpPort = 2525
if ($Service -eq 'Mailpit') {
    $mailpitDir = Join-Path $root '.runtime/mailpit'
    $mailpitExe = Join-Path $mailpitDir 'mailpit.exe'
    if (!(Test-Path -LiteralPath $mailpitExe -PathType Leaf)) {
        throw "Install Mailpit at $mailpitExe. See EMAIL_ACCOUNTS.md."
    }
    $mailpitDb = Join-Path $mailpitDir 'inbox.sqlite3'
    & $mailpitExe --listen 127.0.0.1:8025 --smtp "127.0.0.1:$mailpitSmtpPort" --database $mailpitDb --disable-version-check --smtp-disable-rdns
    exit $LASTEXITCODE
}

if (!$Address) {
    $addresses = @(Get-NetIPConfiguration | Where-Object IPv4DefaultGateway |
        ForEach-Object { $_.IPv4Address.IPAddress } | Sort-Object -Unique)
    if ($addresses.Count -ne 1) { throw 'Select the Wi-Fi IPv4 address with -Address.' }
    $Address = $addresses[0]
}
if (!(Get-NetIPAddress -AddressFamily IPv4 -IPAddress $Address -ErrorAction SilentlyContinue)) {
    throw "IPv4 address is not assigned to this computer: $Address"
}
$site = "http://${Address}:3130"
Write-Host "Passport viewer: $site"

if ($Service -eq 'Api') {
    if ($PreviewDir -and $DatabasePath) { throw 'Use either -PreviewDir or -DatabasePath.' }
    if ($PreviewDir) {
        $DatabasePath = Join-Path $PreviewDir 'e2e.db'
        $env:ATTACHMENT_DIR = (Resolve-Path -LiteralPath (Join-Path $PreviewDir 'blobs')).Path
    }
    if ($DatabasePath) {
        $db = (Resolve-Path -LiteralPath $DatabasePath).Path.Replace('\', '/')
        $env:DATABASE_URL = "sqlite+aiosqlite:///$db"
        $env:LLM_PROVIDER = 'mock'
    }
    if ($LocalMail) {
        $env:AUTH_CODE_SECRET_FILE = (Resolve-Path -LiteralPath (Join-Path $root '.runtime/auth_code_secret')).Path
        $env:SMTP_HOST = '127.0.0.1'
        $env:SMTP_PORT = "$mailpitSmtpPort"
        $env:SMTP_FROM = 'OriginWeave <no-reply@originweave.test>'
        $env:SMTP_USERNAME = ''
        $env:SMTP_PASSWORD_FILE = ''
        $env:SMTP_STARTTLS = 'false'
        $env:SMTP_SSL = 'false'
        $env:EMAIL_TEST_MODE = 'true'
        $env:EMAIL_DELIVERY_MODE = 'inline'
    }
    $env:QR_PUBLIC_BASE_URL = $site
    Set-Location (Join-Path $root 'api')
    $origins = & .\.venv\Scripts\python.exe -c 'from opendpp.config import get_settings; import json; print(json.dumps(get_settings().cors_origins))'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $env:CORS_ORIGINS = ConvertTo-Json -Compress -InputObject @(@(ConvertFrom-Json $origins) + $site | Sort-Object -Unique)
    & .\.venv\Scripts\python.exe -m uvicorn opendpp.main:app --host 127.0.0.1 --port 8080
} else {
    Set-Location (Join-Path $root 'web')
    $env:API_BASE_URL = 'http://127.0.0.1:8080'
    $env:NEXT_PUBLIC_API_BASE_URL = '/passport-api'
    $env:NEXT_PUBLIC_SITE_URL = $site
    $env:SITE_URL = $site
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $webHost = if ([System.Net.IPAddress]::IsLoopback([System.Net.IPAddress]::Parse($Address))) { $Address } else { '0.0.0.0' }
    & npm.cmd run start -- -H $webHost -p 3130
}
exit $LASTEXITCODE
