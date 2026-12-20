<#
.SYNOPSIS
    Phuc hoi (restore) co so du lieu PostgreSQL cua NuoiHeoMo CRM Viet Delta va kiem chung du lieu.

.DESCRIPTION
    Kiem tra checksum SHA-256 (neu co), phuc hoi ban sao luu .dump vao PostgreSQL qua Docker Compose
    va chay truy van kiem chung so luong ban ghi cot loi (buyers, buyer_contacts, buyer_activities, audit_logs).

.EXAMPLE
    .\infra\scripts\restore_postgres.ps1 -BackupFile ".\backups\postgres\nuoiheomo_20261215T020000Z.dump" -Force
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$ComposeService = "postgres",
    [string]$PostgresUser = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "nuoiheomo" }),
    [string]$PostgresDb = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "nuoiheomo" }),
    [switch]$Force,
    [switch]$SkipChecksum
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Khong tim thay lenh 'docker' trong PATH."
}

$resolvedFile = (Resolve-Path $BackupFile).Path
$hashFile = "${resolvedFile}.sha256"

if (Test-Path $hashFile) {
    $expectedHash = ((Get-Content $hashFile -Raw).Trim() -split "\s+")[0].ToLowerInvariant()
    $actualHash = (Get-FileHash -Path $resolvedFile -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expectedHash -ne $actualHash) {
        throw "Loi toan ven SHA-256! Ky vong: $expectedHash | Thuc te: $actualHash"
    }
    Write-Host "[RESTORE] Da xac thuc SHA-256 thanh cong." -ForegroundColor Green
}
else {
    if (-not $SkipChecksum) {
        throw "Khong tim thay tep checksum $hashFile! Khong the phuc hoi khi chua xac thuc SHA-256 (chi bo qua khi truyen tuong minh -SkipChecksum)."
    }
    Write-Warning "Bo qua kiem tra SHA-256 theo co tuong minh -SkipChecksum ($hashFile khong ton tai)."
}

if (-not $Force) {
    $confirm = Read-Host "Thao tac nay se ghi de du lieu CSDL '$PostgresDb'. Nhap 'RESTORE' de xac nhan"
    if ($confirm -ne "RESTORE") {
        Write-Host "[RESTORE] Da huy theo yeu cau nguoi dung." -ForegroundColor Yellow
        exit 0
    }
}

$containerId = (docker compose ps -q $ComposeService).Trim()
if (-not $containerId) {
    throw "Khong tim thay container dang chay cho service '$ComposeService'."
}

$fileName = [System.IO.Path]::GetFileName($resolvedFile)
$containerTmp = "/tmp/$fileName"

Write-Host "[RESTORE] Dang nap tep sao luu vao container va phuc hoi CSDL '$PostgresDb'..." -ForegroundColor Cyan

docker cp $resolvedFile "${containerId}:${containerTmp}"
if ($LASTEXITCODE -ne 0) {
    throw "Khong the sao chep tep backup vao container."
}

try {
    docker compose exec -T $ComposeService pg_restore -U $PostgresUser -d $PostgresDb --clean --if-exists --no-owner --no-acl $containerTmp
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore that bai voi ma loi $LASTEXITCODE."
    }
}
finally {
    docker compose exec -T $ComposeService rm -f $containerTmp | Out-Null
}

Write-Host "[RESTORE] Dang kiem chung so luong ban ghi bao toan du lieu + audit log..." -ForegroundColor Cyan

$verifySql = @"
SELECT table_name, row_count FROM (
  SELECT 'buyers' AS table_name, COUNT(*) AS row_count FROM buyers
  UNION ALL
  SELECT 'buyer_contacts', COUNT(*) FROM buyer_contacts
  UNION ALL
  SELECT 'buyer_activities', COUNT(*) FROM buyer_activities
  UNION ALL
  SELECT 'buyer_next_actions', COUNT(*) FROM buyer_next_actions
  UNION ALL
  SELECT 'audit_logs', COUNT(*) FROM audit_logs
) t ORDER BY table_name;
"@

docker compose exec -T $ComposeService psql -U $PostgresUser -d $PostgresDb -c $verifySql
if ($LASTEXITCODE -ne 0) {
    throw "Kiem chung sau phuc hoi that bai."
}

Write-Host "[RESTORE] Phuc hoi va kiem chung hoan tat!" -ForegroundColor Green
