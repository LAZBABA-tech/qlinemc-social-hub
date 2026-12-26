<#
.SYNOPSIS
    QLineMC Living Core v2.0 — Akıllı Tek-Tık Kurulum (Yerel PC & GPU'suz Windows Server VDS)
.DESCRIPTION
    Tek tıklama (`QLineMC-TekTik-Kurulum.bat`) veya tek PowerShell komutu ile:
      1. Donanımı algılar (Yerel GPU vs GPU'suz VDS) -> VDS ise Mesa3D llvmpipe OpenGL 4.5 kurar.
      2. FFmpeg & IMAGEIO_FFMPEG_EXE ortam değişkenini kalıcı olarak ayarlar.
      3. Python AI/Video/TTS, Mineflayer + Pathfinder 3D Harita Adaptasyon botlarını kurar.
      4. Bağımsız QLineBotLauncher v2.0 (0 PrismLauncher) & QLineSoft v1.0 GLSL shader'ını derler.
      5. PaperMC 1.21.4 + ViaVersion + ViaBackwards + QLineCam 20-TPS eklentisini hazırlar.
      6. Masaüstüne "QLineMC Studio Panel" tek-tık kısayolu oluşturur.
      7. Tüm sistemi `self_test.py` ile doğrular ve isteğe bağlı (`-AutoLaunch`) paneli açar.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -AutoLaunch
#>

param(
    [switch]$SkipServerDownload,
    [switch]$SkipMesa,
    [switch]$ForceMesa,
    [switch]$AutoLaunch
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

Write-Host "=================================================================" -ForegroundColor Green
Write-Host "  QLineMC Living Core v2.0 — Akilli Tek-Tik Kurulum Basliyor" -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Green

# 1. Akıllı Donanım Algılama (Yerel GPU vs GPU'suz Windows Server VDS)
$gpus = @()
try {
    $gpus = (Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
} catch {}
$gpuText = ($gpus -join ", ")
$isGpuLessVds = (-not $gpuText) -or ($gpuText -match "Microsoft Basic Display|Standard VGA|QEMU|Red Hat|VMware|Hyper-V|Remote Display|Virtual")
Write-Host "[1/7] Donanim: $(if ($gpuText) { $gpuText } else { 'GPU Algilanamadi' }) -> $(if ($isGpuLessVds) { 'GPU-suz VDS Modu' } else { 'Yerel GPU Modu' })" -ForegroundColor Cyan

# 2. FFmpeg & IMAGEIO_FFMPEG_EXE Kalıcı Ayarlama
$ffCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ffCmd) {
    $ffExe = $ffCmd.Source
    [Environment]::SetEnvironmentVariable("IMAGEIO_FFMPEG_EXE", $ffExe, "User")
    $env:IMAGEIO_FFMPEG_EXE = $ffExe
    Write-Host "[2/7] FFmpeg hazir ve IMAGEIO_FFMPEG_EXE ayarlandi: $ffExe" -ForegroundColor Green
} else {
    Write-Host "[2/7] FFmpeg PATH'te bulunamadi — winget ile kuruluyor..." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements --silent 2>$null
    }
}

# 3. VDS / Yerel Bağımlılıklar + Mesa3D (sadece GPU-suz VDS veya -ForceMesa ise)
if ((-not $SkipMesa) -and ($isGpuLessVds -or $ForceMesa)) {
    Write-Host "[3/7] GPU'suz VDS altyapisi + Mesa3D + 7/24 servisler kuruluyor..." -ForegroundColor Cyan
    & (Join-Path $Root "vds-habitat\setup-vds-windows-server.ps1")
} else {
    Write-Host "[3/7] Python, Mineflayer Harita Adaptasyon botlari ve QLineSoft Shader kuruluyor..." -ForegroundColor Cyan
    python -m pip install --quiet --disable-pip-version-check -r (Join-Path $Root "requirements.txt")
    Push-Location (Join-Path $Root "camera-eye\actor_bots")
    if (-not (Test-Path "node_modules\mineflayer-pathfinder")) {
        npm install --no-audit --no-fund
    }
    Pop-Location
    python (Join-Path $Root "vds-habitat\launcher\qline_launcher.py") --action build-shader | Out-Null
    python (Join-Path $Root "video-engine\sfx_pack_manager.py") --action sync | Out-Null
}

# 4. PaperMC 1.21.4 + ViaVersion + ViaBackwards + QLineCam.jar (20 TPS Kamera Eklentisi)
if (-not $SkipServerDownload) {
    Write-Host "[4/7] PaperMC 1.21.4 Stüdyo Sunucusu ve QLineCam eklentisi kontrol ediliyor..." -ForegroundColor Cyan
    $srv = Join-Path $Root "test-server"
    $plg = Join-Path $srv "plugins"
    New-Item -ItemType Directory -Force -Path $plg | Out-Null
    $hdr = @{ "User-Agent" = "QLineMC-Installer/2.0" }

    if (-not (Test-Path "$srv\paper.jar")) {
        Write-Host "      PaperMC 1.21.4 indiriliyor..."
        $builds = Invoke-RestMethod -Uri "https://fill.papermc.io/v3/projects/paper/versions/1.21.4/builds" -Headers $hdr
        $dlUrl = $builds[0].downloads.'server:default'.url
        Invoke-WebRequest -Uri $dlUrl -Headers $hdr -OutFile "$srv\paper.jar"
        Set-Content -Path "$srv\eula.txt" -Value "eula=true"
    }

    foreach ($slug in @("viaversion", "viabackwards")) {
        $existing = Get-ChildItem $plg -Filter "$slug*.jar" -ErrorAction SilentlyContinue
        if (-not $existing) {
            Write-Host "      Plugin indiriliyor: $slug"
            $vers = Invoke-RestMethod -Uri "https://api.modrinth.com/v2/project/$slug/version" -Headers $hdr
            $pick = $vers | Where-Object { $_.loaders -contains "paper" -or $_.loaders -contains "spigot" } | Select-Object -First 1
            if (-not $pick) { $pick = $vers[0] }
            $f = $pick.files | Where-Object { $_.filename -like "*.jar" } | Select-Object -First 1
            Invoke-WebRequest -Uri $f.url -Headers $hdr -OutFile "$plg\$($f.filename)"
        }
    }

    $jars = Get-ChildItem "$srv\versions", "$srv\libraries" -Recurse -Filter "*.jar" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
    if ($jars -and (-not (Test-Path "$plg\QLineCam.jar"))) {
        Write-Host "      QLineCam 20-TPS kamera eklentisi derleniyor..."
        $src = Join-Path $Root "qlinecam-plugin"
        $out = Join-Path $src "build"
        New-Item -ItemType Directory -Force -Path $out | Out-Null
        javac --release 21 -cp ($jars -join ";") -d $out "$src\src\main\java\net\qlinemc\cam\QLineCamPlugin.java"
        Copy-Item "$src\src\main\resources\plugin.yml" "$out\plugin.yml" -Force
        jar cf "$plg\QLineCam.jar" -C $out .
    }
}

# 5. Masaüstü Tek-Tık Kısayolu Oluştur ("QLineMC Studio Panel.lnk")
Write-Host "[5/7] Masaustu tek-tik kisayolu hazirlaniyor..." -ForegroundColor Cyan
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    if ($desktop -and (Test-Path $desktop)) {
        $shortcutPath = Join-Path $desktop "QLineMC Studio Panel.lnk"
        $wsh = New-Object -ComObject WScript.Shell
        $sc = $wsh.CreateShortcut($shortcutPath)
        $sc.TargetPath = Join-Path $Root "QLineMC-Baslat.bat"
        $sc.WorkingDirectory = $Root
        $sc.Description = "QLineMC 15-Kanal Soft-Flow AI Studio & Harita Adaptasyon Paneli"
        $sc.Save()
        Write-Host "      OK: $shortcutPath" -ForegroundColor Green
    }
} catch {
    Write-Host "      Kisayol atlandi: $($_.Exception.Message)" -ForegroundColor Yellow
}

# 6. Panel & 7/24 Otopilot Başlatma (AutoLaunch seçiliyse veya self-test için)
if ($AutoLaunch) {
    Write-Host "[6/7] Soft-Flow Yonetim Paneli ve 7/24 Otopilot baslatiliyor..." -ForegroundColor Cyan
    & (Join-Path $Root "QLineMC-Baslat.bat")
    Start-Sleep -Seconds 2
} else {
    Write-Host "[6/7] Servis baslatma atlandi (-AutoLaunch ile otomatik acilabilir)." -ForegroundColor Gray
}

# 7. Kapsamlı Sistem Sağlık & Güvenlik Testi
Write-Host "[7/7] Tum moduller (self_test.py) dogrulaniyor..." -ForegroundColor Cyan
python (Join-Path $Root "self_test.py")

Write-Host ""
Write-Host "=================================================================" -ForegroundColor Green
Write-Host "  HER SEY HAZIR! Panel: http://localhost:3221" -ForegroundColor Green
Write-Host "  Tek-tik acilis: QLineMC-Baslat.bat veya Masaustu Kisayolu" -ForegroundColor White
Write-Host "=================================================================" -ForegroundColor Green
