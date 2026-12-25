<#
.SYNOPSIS
    QLineMC Otonom Yaşam Alanı — Ekran Kartsız (GPU'suz) Windows Server VDS Tek-Tık Kurulum Scripti
.DESCRIPTION
    Sıfır bir Windows Server (2019/2022/2025) VDS'e kopyalanıp Yönetici PowerShell ile çalıştırıldığında:
      1. Java 21 (Temurin), Node.js 24, Python 3.12, Git, FFmpeg kurar.
      2. GPU'suz sunucuda OpenGL 4.5 açmak için Mesa3D for Windows (llvmpipe opengl32.dll) indirip vds-habitat\mesa içine kurar.
      3. Python AI/Video/TTS/Whisper/YouTube bağımlılıklarını ve Mineflayer aktör botlarını kurar.
      4. QLineSoft_v1.0.zip özel hafif GLSL shader paketini derler.
      5. QLineMC Sosyal Medya & Yaşam Alanı Panelini (Port 3845) Windows Firewall'da açıp otomatik başlangıç görevi (Scheduled Task) olarak kaydeder.
#>

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$MesaDir = Join-Path $PSScriptRoot "mesa"

Write-Host "============================================================" -ForegroundColor Green
Write-Host "  QLineMC Living Core — GPU'suz Windows Server VDS Kurulumu" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green

# 1. Temel Araçlar (winget varsa otomatik, yoksa bilgilendir)
if (Get-Command winget -ErrorAction SilentlyContinue) {
    $pkgs = @(
        "EclipseAdoptium.Temurin.21.JDK",
        "OpenJS.NodeJS.LTS",
        "Python.Python.3.12",
        "Gyan.FFmpeg",
        "Git.Git",
        "PrismLauncher.PrismLauncher"
    )
    foreach ($p in $pkgs) {
        Write-Host "[1/6] Kontrol ediliyor: $p" -ForegroundColor Cyan
        winget install --id $p -e --accept-source-agreements --accept-package-agreements --silent 2>$null
    }
} else {
    Write-Host "[Uyari] winget bulunamadi (Windows Server Core olabilir). Java 21, Node 24, Python 3.12 ve FFmpeg PATH'te olmalidir." -ForegroundColor Yellow
}

# 2. GPU'suz Windows Server için Mesa3D (llvmpipe Software OpenGL 4.5) Kurulumu
Write-Host "[2/6] GPU'suz VDS icin Mesa3D llvmpipe (Software OpenGL 4.5) indiriliyor..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $MesaDir | Out-Null
try {
    $hdr = @{ "User-Agent" = "QLineMC-VDS-Setup/1.0" }
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/pal1000/mesa-dist-win/releases/latest" -Headers $hdr
    $asset = $rel.assets | Where-Object { $_.name -like "*release-msvc.7z" -or $_.name -like "*release-msvc.zip" } | Select-Object -First 1
    if ($asset) {
        $dlFile = Join-Path $MesaDir $asset.name
        Write-Host "      Indiriliyor: $($asset.name)"
        Invoke-WebRequest -Uri $asset.browser_download_url -Headers $hdr -OutFile $dlFile
        if ($dlFile -like "*.zip") {
            Expand-Archive -Path $dlFile -DestinationPath $MesaDir -Force
        } elseif (Get-Command 7z -ErrorAction SilentlyContinue) {
            7z x $dlFile "-o$MesaDir" -y | Out-Null
        } else {
            Write-Host "      Not: .7z arsivini acmak icin 7-Zip kurup x64/opengl32.dll dosyasini $MesaDir icine cikarin." -ForegroundColor Yellow
        }
        $dll = Get-ChildItem $MesaDir -Recurse -Filter "opengl32.dll" | Where-Object { $_.FullName -like "*x64*" } | Select-Object -First 1
        if ($dll) {
            Copy-Item $dll.FullName (Join-Path $MesaDir "opengl32.dll") -Force
            Write-Host "      OK: Mesa3D x64 opengl32.dll hazir!" -ForegroundColor Green
        }
    }
} catch {
    Write-Host "      Mesa3D indirme atlandi: $($_.Exception.Message)" -ForegroundColor Yellow
}

# 3. Python & Node Bağımlılıkları
Write-Host "[3/6] Python video/AI paketleri kuruluyor..." -ForegroundColor Cyan
python -m pip install --upgrade pip | Out-Null
python -m pip install -r (Join-Path $Root "requirements.txt")

Write-Host "[4/6] Mineflayer otonom aktor botlari kuruluyor..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "camera-eye\actor_bots")
npm install
Pop-Location

# 4. QLineSoft v1.0 Özel Shader Paketini Derle & Kilitle
Write-Host "[5/6] QLineSoft v1.0 ozel VDS shader paketi derleniyor..." -ForegroundColor Cyan
python (Join-Path $PSScriptRoot "launcher\qline_launcher.py") --action build-shader

# 5. Windows Server Firewall & 7/24 Otomatik Başlangıç Görevi
Write-Host "[6/6] QLineMC Paneli 7/24 baslangic gorevi ve Firewall (3845) ayarlaniyor..." -ForegroundColor Cyan
try {
    New-NetFirewallRule -DisplayName "QLineMC Social Hub Panel" -Direction Inbound -Protocol TCP -LocalPort 3845 -Action Allow -ErrorAction SilentlyContinue | Out-Null
    $action = New-ScheduledTaskAction -Execute "node.exe" -Argument "`"$Root\dashboard\server.js`"" -WorkingDirectory $Root
    $trigger = New-ScheduledTaskTrigger -AtStartup
    Register-ScheduledTask -TaskName "QLineMC-Living-Panel" -Action $action -Trigger $trigger -RunLevel Highest -Force | Out-Null
    $apAction = New-ScheduledTaskAction -Execute "node.exe" -Argument "`"$Root\vds-habitat\autopilot_daemon.js`"" -WorkingDirectory $Root
    Register-ScheduledTask -TaskName "QLineMC-Autopilot-Daemon" -Action $apAction -Trigger $trigger -RunLevel Highest -Force | Out-Null
    Write-Host "      OK: QLineMC-Living-Panel + QLineMC-Autopilot-Daemon 7/24 gorevleri kuruldu!" -ForegroundColor Green
} catch {
    Write-Host "      Not: Yonetici izni olmadan Firewall/Task atlandi ($($_.Exception.Message))." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "KURULUM TAMAMLANDI! Paneli baslatmak icin:" -ForegroundColor Green
Write-Host "  node `"$Root\dashboard\server.js`"" -ForegroundColor White
Write-Host "Panel Adresi: http://<VDS-IP>:3845" -ForegroundColor Cyan
