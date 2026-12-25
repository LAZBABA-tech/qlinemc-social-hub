@echo off
chcp 65001 >nul
title QLineMC Studio Panel Baslatiliyor...
color 0B

set "ROOT=%~dp0"
echo [QLineMC] Soft-Flow Yonetim Paneli ve 7/24 Otopilot kontrol ediliyor...

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = '%ROOT%'.TrimEnd('\'); " ^
  "$panelUp = $false; try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:3221/api/auth/status' -TimeoutSec 2; if ($r.StatusCode -eq 200) { $panelUp = $true } } catch {}; " ^
  "if (-not $panelUp) { Write-Host '[+] Yonetim Paneli baslatiliyor (Port 3221)...' -ForegroundColor Green; Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList \"`\"$root\dashboard\server.js`\"\" -WorkingDirectory $root }; " ^
  "$apRunning = Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*autopilot_daemon.js*' }; " ^
  "if (-not $apRunning) { Write-Host '[+] 7/24 Otopilot servisi baslatiliyor...' -ForegroundColor Cyan; Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList \"`\"$root\vds-habitat\autopilot_daemon.js`\"\" -WorkingDirectory $root }; " ^
  "for ($i=0; $i -lt 15; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:3221/api/auth/status' -TimeoutSec 1; if ($r.StatusCode -eq 200) { break } } catch { Start-Sleep -Milliseconds 400 } }; " ^
  "Start-Process 'http://localhost:3221'"

exit /b 0
