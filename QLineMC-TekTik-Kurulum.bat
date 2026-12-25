@echo off
chcp 65001 >nul
title QLineMC Living Core — Tek Tikla Kurulum
color 0A

echo ========================================================================
echo   QLineMC LIVING CORE — TEK TIKLA KURULUM (PC & GPU'suz VDS Uyumlu)
echo ========================================================================
echo.
echo   [i] Donanim otomatik algilaniyor, tum bagimliliklar, harita adaptasyon
echo       motoru, 7/24 otopilot ve Soft-Flow Yonetim Paneli kuruluyor...
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -AutoLaunch
set EXITCODE=%ERRORLEVEL%

echo.
if %EXITCODE% NEQ 0 (
    color 0C
    echo [HATA] Kurulum sirasinda bir sorun olustu (Kod: %EXITCODE%).
    echo Yukaridaki mesajlari kontrol edip tekrar deneyin.
    pause
    exit /b %EXITCODE%
)

echo ========================================================================
echo   KURULUM TAMAMLANDI! Paneliniz acildi: http://localhost:3221
echo   Sonraki acilislar icin masaustundeki "QLineMC Studio Panel"
echo   kisayoluna veya "QLineMC-Baslat.bat" dosyasina cift tiklayabilirsiniz.
echo ========================================================================
timeout /t 4 >nul
exit /b 0
