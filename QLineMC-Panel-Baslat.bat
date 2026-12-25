@echo off
chcp 65001 >nul
title QLineMC 15 Kanal Sosyal Medya Yonetim Paneli
cd /d "C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub"
echo ========================================================
echo   QLineMC Social Hub - 15 Kanal & AI Video Paneli
echo   Adres: http://localhost:3845
echo ========================================================
start "" "http://localhost:3845"
node "C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub\dashboard\server.js"
pause
