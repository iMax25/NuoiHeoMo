<#
.SYNOPSIS
    Sao luu (backup) co so du lieu PostgreSQL cua NuoiHeoMo CRM Viet Delta.

.DESCRIPTION
    Su dung pg_dump dinh dang custom (-Fc) thong qua container Docker Compose `postgres`,
    sinh tep checksum SHA-256 va tu dong don dep ban sao luu cu vuot qua so ngay luu tru.

.EXAMPLE
    .\infra\scripts\backup_postgres.ps1
    .\infra\scripts\backup_postgres.ps1 -BackupDir "D:\Backups\NuoiHeoMo" -RetentionDays 30
#>
[CmdletBinding()]
param(
    [string]$ComposeService = "postgres",
    [string]$PostgresUser = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "nuoiheomo" }),
    [string]$PostgresDb = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "nuoiheomo" }),
    [string]$BackupDir = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path "backups\postgres"),
    [int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Khong tim thay lenh 'docker' trong PATH. Hay cai dat/khoi dong Docker Desktop truoc khi sao luu."
}

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$timestampUtc = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$dumpFile = Join-Path $BackupDir "${PostgresDb}_${timestampUtc}.dump"
$hashFile = "${dumpFile}.sha256"

Write-Host "[BACKUP] Bat dau sao luu CSDL '$PostgresDb' (UTC: $timestampUtc)..." -ForegroundColor Cyan

# Chay pg_dump ben trong container va ghi binary ra host an toan tren PowerShell 5.1
$containerTmp = "/tmp/${PostgresDb}_${timestampUtc}.dump"
docker compose exec -T $ComposeService pg_dump -U $PostgresUser -d $PostgresDb -Fc --no-owner --no-acl -f $containerTmp
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump that bai voi ma loi $LASTEXITCODE."
}

$containerId = (docker compose ps -q $ComposeService).Trim()
if (-not $containerId) {
    throw "Khong tim thay container dang chay cho service '$ComposeService'."
}

try {
    docker cp "${containerId}:${containerTmp}" $dumpFile
    if ($LASTEXITCODE -ne 0) {
        throw "Khong the sao chep tep backup tu container ra host."
    }
}
finally {
    docker compose exec -T $ComposeService rm -f $containerTmp | Out-Null
}

$fileInfo = Get-Item $dumpFile
if ($fileInfo.Length -le 0) {
    throw "Tep backup rong: $dumpFile"
}

$sha256 = (Get-FileHash -Path $dumpFile -Algorithm SHA256).Hash.ToLowerInvariant()
"$sha256  $($fileInfo.Name)" | Set-Content -Path $hashFile -Encoding UTF8

Write-Host "[BACKUP] Hoan tat: $dumpFile ($($fileInfo.Length) bytes)" -ForegroundColor Green
Write-Host "[BACKUP] SHA-256 : $sha256" -ForegroundColor Green

if ($RetentionDays -gt 0) {
    $cutoff = (Get-Date).AddDays(-$RetentionDays)
    $expired = Get-ChildItem -Path $BackupDir -Filter "${PostgresDb}_*.dump*" | Where-Object { $_.LastWriteTime -lt $cutoff }
    foreach ($item in $expired) {
        Remove-Item -Path $item.FullName -Force
        Write-Host "[BACKUP] Da xoa ban sao luu cu: $($item.Name)" -ForegroundColor Yellow
    }
}
