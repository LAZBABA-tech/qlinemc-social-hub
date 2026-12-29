@echo off
chcp 65001 >nul
title QLineMC — Ubuntu Server Tek-Tik Kurulum (API Key Otomatik Tasinir)
color 0A

echo ========================================================================
echo   QLineMC Living Core — Ubuntu Server Tek-Tik Kurulum
echo   Bilgisayarindaki GEMINI_API_KEY otomatik sunucuya tasinir (0 kopyala!)
echo ========================================================================
echo.

set "DEFAULT_IP=87.76.136.48"
set /p SERVER_IP="Ubuntu Sunucu IP [%DEFAULT_IP%]: "
if "%SERVER_IP%"=="" set "SERVER_IP=%DEFAULT_IP%"

set /p SSH_USER="SSH Kullanici [root]: "
if "%SSH_USER%"=="" set "SSH_USER=root"

set /p PANEL_PASS="Panel Giris Sifresi (bos = otomatik guclu sifre): "

echo.
if "%PANEL_PASS%"=="" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy-to-ubuntu.ps1" -ServerIp "%SERVER_IP%" -User "%SSH_USER%"
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy-to-ubuntu.ps1" -ServerIp "%SERVER_IP%" -User "%SSH_USER%" -PanelPassword "%PANEL_PASS%"
)

echo.
pause
