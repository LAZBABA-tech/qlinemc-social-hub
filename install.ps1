<#
.SYNOPSIS
    QLineMC Social Hub — Tek Komut Kurulum (GPU'suz Windows Server VDS & Masaüstü Uyumlu)
.EXAMPLE
    git clone <REPO_URL> qlinemc-social-hub; cd qlinemc-social-hub; powershell -ExecutionPolicy Bypass -File .\install.ps1
#>

param(
    [switch]$SkipServerDownload,
    [switch]$SkipMesa
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

Write-Host "=============================================================" -ForegroundColor Green
Write-Host "  QLineMC Living Core — Tek Komut Otonom Kurulum Basliyor" -ForegroundColor Green
Write-Host "=============================================================" -ForegroundColor Green

# 1. VDS Temel Altyapı + Mesa3D + Python + Mineflayer + QLineSoft Shader + Firewall/Service
if (-not $SkipMesa) {
    & (Join-Path $Root "vds-habitat\setup-vds-windows-server.ps1")
} else {
    python -m pip install -r (Join-Path $Root "requirements.txt")
    Push-Location (Join-Path $Root "camera-eye\actor_bots"); npm install; Pop-Location
    python (Join-Path $Root "vds-habitat\launcher\qline_launcher.py") --action build-shader
}

# 2. PaperMC 1.21.4 + ViaVersion + ViaBackwards + QLineCam.jar (20 TPS Kamera Eklentisi)
if (-not $SkipServerDownload) {
    $srv = Join-Path $Root "test-server"
    $plg = Join-Path $srv "plugins"
    New-Item -ItemType Directory -Force -Path $plg | Out-Null
    $hdr = @{ "User-Agent" = "QLineMC-Installer/1.0" }

    if (-not (Test-Path "$srv\paper.jar")) {
        Write-Host "[PaperMC] 1.21.4 indiriliyor..." -ForegroundColor Cyan
        $builds = Invoke-RestMethod -Uri "https://fill.papermc.io/v3/projects/paper/versions/1.21.4/builds" -Headers $hdr
        $dlUrl = $builds[0].downloads.'server:default'.url
        Invoke-WebRequest -Uri $dlUrl -Headers $hdr -OutFile "$srv\paper.jar"
        Set-Content -Path "$srv\eula.txt" -Value "eula=true"
    }

    foreach ($slug in @("viaversion", "viabackwards")) {
        $existing = Get-ChildItem $plg -Filter "$slug*.jar" -ErrorAction SilentlyContinue
        if (-not $existing) {
            Write-Host "[Plugin] $slug indiriliyor..." -ForegroundColor Cyan
            $vers = Invoke-RestMethod -Uri "https://api.modrinth.com/v2/project/$slug/version" -Headers $hdr
            $pick = $vers | Where-Object { $_.loaders -contains "paper" -or $_.loaders -contains "spigot" } | Select-Object -First 1
            if (-not $pick) { $pick = $vers[0] }
            $f = $pick.files | Where-Object { $_.filename -like "*.jar" } | Select-Object -First 1
            Invoke-WebRequest -Uri $f.url -Headers $hdr -OutFile "$plg\$($f.filename)"
        }
    }

    # QLineCam.jar derleme (Paper libraries mevcutsa)
    $jars = Get-ChildItem "$srv\versions", "$srv\libraries" -Recurse -Filter "*.jar" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
    if ($jars) {
        Write-Host "[Plugin] QLineCam 20-TPS kamera eklentisi derleniyor..." -ForegroundColor Cyan
        $src = Join-Path $Root "qlinecam-plugin"
        $out = Join-Path $src "build"
        New-Item -ItemType Directory -Force -Path $out | Out-Null
        javac --release 21 -cp ($jars -join ";") -d $out "$src\src\main\java\net\qlinemc\cam\QLineCamPlugin.java"
        Copy-Item "$src\src\main\resources\plugin.yml" "$out\plugin.yml" -Force
        jar cf "$plg\QLineCam.jar" -C $out .
    }
}

# 3. Otomatik Sistem Sağlık & Güvenlik Denemeleri
Write-Host "[Self-Test] Tum moduller dogrulaniyor..." -ForegroundColor Cyan
python (Join-Path $Root "self_test.py")

Write-Host ""
Write-Host "HER SEY HAZIR! Paneli baslatmak icin:" -ForegroundColor Green
Write-Host "  node `"$Root\dashboard\server.js`"" -ForegroundColor White
