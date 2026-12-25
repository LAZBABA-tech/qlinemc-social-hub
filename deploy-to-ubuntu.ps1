<#
.SYNOPSIS
    QLineMC Living Core — Tek Komutla Uzak Ubuntu Server'a Yükle & Kur (API Key Otomatik Taşınır!)
.DESCRIPTION
    1. Bilgisayarındaki mevcut GEMINI_API_KEY ortam değişkenini otomatik okur (Git'e asla yazmaz!).
    2. Temiz repo paketini (`git archive`) oluşturup SSH/SCP ile Ubuntu sunucusuna (/opt/qlinemc-social-hub) gönderir.
    3. Sunucuda .env dosyasını GEMINI_API_KEY + PANEL_PASSWORD + PORT=3221 + HOST=0.0.0.0 ile oluşturur.
    4. `sudo ./install-ubuntu.sh` çalıştırıp Xvfb + Mesa llvmpipe + Port 3221 Panel + 7/24 Otopilot'u ayağa kaldırır!
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\deploy-to-ubuntu.ps1 -ServerIp 1.2.3.4 -User root -PanelPassword "BenimGucluSifrem"
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$ServerIp,

    [string]$User = "root",
    [int]$SshPort = 22,
    [string]$PanelPassword = "",
    [int]$PanelPort = 3221,
    [string]$RemoteDir = "/opt/qlinemc-social-hub"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

# 1. Mevcut bilgisayardaki GEMINI_API_KEY'i otomatik al (.env veya User env)
$apiKey = $env:GEMINI_API_KEY
if (-not $apiKey) { $apiKey = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY", "User") }
if (-not $apiKey -and (Test-Path (Join-Path $Root ".env"))) {
    $line = Get-Content (Join-Path $Root ".env") | Where-Object { $_ -match '^GEMINI_API_KEY=' } | Select-Object -First 1
    if ($line) { $apiKey = $line.Split("=", 2)[1].Trim() }
}
if (-not $apiKey) {
    throw "Bilgisayarda GEMINI_API_KEY bulunamadı! Önce ortam değişkenini ayarlayın."
}

if (-not $PanelPassword) {
    $bytes = New-Object byte[] 6
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $PanelPassword = "QLine-" + ([BitConverter]::ToString($bytes).Replace("-", "").ToLower().Substring(0, 8))
}

$masked = $apiKey.Substring(0, [Math]::Min(6, $apiKey.Length)) + "..." + $apiKey.Substring([Math]::Max(0, $apiKey.Length - 4))
Write-Host "==================================================================" -ForegroundColor Green
Write-Host "  QLineMC Ubuntu VDS Tek-Komut Kurulum -> ${User}@${ServerIp}:${SshPort}" -ForegroundColor Green
Write-Host "  GEMINI_API_KEY : $masked (otomatik tasiniyor)" -ForegroundColor Cyan
Write-Host "  Panel Adresi   : http://${ServerIp}:${PanelPort}" -ForegroundColor Cyan
Write-Host "  Panel Sifresi  : $PanelPassword" -ForegroundColor Yellow
Write-Host "==================================================================" -ForegroundColor Green

# 2. Temiz repo arşivi oluştur (sadece Git'te takip edilen temiz dosyalar, 0 çöp!)
$tmpTar = Join-Path $env:TEMP "qlinemc-deploy-$(Get-Date -Format 'yyyyMMddHHmmss').tar.gz"
Push-Location $Root
git archive --format=tar.gz -o $tmpTar HEAD
Pop-Location

$tmpEnv = Join-Path $env:TEMP "qlinemc-remote-$(Get-Date -Format 'yyyyMMddHHmmss').env"
$envBody = @(
    "GEMINI_API_KEY=$apiKey",
    "PANEL_PASSWORD=$PanelPassword",
    "HOST=0.0.0.0",
    "PORT=$PanelPort"
) -join "`n"
[System.IO.File]::WriteAllText($tmpEnv, $envBody + "`n", [System.Text.UTF8Encoding]::new($false))

try {
    Write-Host "[1/3] Sunucuda hedef klasor hazirlaniyor ($RemoteDir)..." -ForegroundColor Cyan
    ssh -p $SshPort "${User}@${ServerIp}" "sudo mkdir -p $RemoteDir && sudo chown -R `$USER:`$USER $RemoteDir"

    Write-Host "[2/3] Temiz QLineMC paketi ve .env (API Key + Sifre) yukleniyor..." -ForegroundColor Cyan
    scp -P $SshPort $tmpTar "${User}@${ServerIp}:/tmp/qlinemc-deploy.tar.gz"
    scp -P $SshPort $tmpEnv "${User}@${ServerIp}:${RemoteDir}/.env"

    Write-Host "[3/3] Ubuntu VDS kurulumu calistiriliyor (Xvfb + Mesa + Port $PanelPort + 7/24 systemd)..." -ForegroundColor Cyan
    $remoteCmd = "tar -xzf /tmp/qlinemc-deploy.tar.gz -C $RemoteDir && rm -f /tmp/qlinemc-deploy.tar.gz && chmod 600 $RemoteDir/.env && chmod +x $RemoteDir/install-ubuntu.sh $RemoteDir/start-ubuntu.sh && cd $RemoteDir && sudo ./install-ubuntu.sh"
    ssh -t -p $SshPort "${User}@${ServerIp}" $remoteCmd
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $tmpTar, $tmpEnv
}

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Green
Write-Host "  TAMAMLANDI! Tarayicidan ac: http://${ServerIp}:${PanelPort}" -ForegroundColor Green
Write-Host "  Giris Sifresi            : $PanelPassword" -ForegroundColor Yellow
Write-Host "==================================================================" -ForegroundColor Green
