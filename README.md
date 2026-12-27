# QLineMC Social Hub v2.0 — Otonom 15 Kanal, Harita Adaptasyonu & AI Stüdyo

QLineMC (`play.qlinemc.net`) için **5 Konsept × 3 Platform (TikTok, Instagram Reels, YouTube Shorts) = 15 Kanallı** Soft-Flow yönetim paneli, **Evrensel 3D Harita Adaptasyon Motoru (`MapAdapter v2.0`)**, **360° Uçurum/Lav Korumalı Akıllı PvP Aktör Botları**, bağımsız **QLineBotLauncher v2.0** (`0 PrismLauncher`), özel **QLineSoft v1.0 GLSL + MakeUp-UltraFast + Complementary Unbound** shader desteği, **20-TPS `QLineCam` Paper Eklentisi**, **7/24 Otopilot & Discord Webhook** ve **AI Yönetmen Gözü** (`gemini-helium` + `gemini-3.8-flash-tts`) içeren tek-tık kurulabilir otonom stüdyo reposu.

## Tek Tıkla Kurulum (Windows 10/11 & GPU'suz Windows Server VDS)

### 1. En Kolay Yol (Çift Tıklama)
Klasör içindeki **`QLineMC-TekTik-Kurulum.bat`** dosyasına çift tıklayın.
- Donanımınızı otomatik algılar (**Yerel GPU** veya **Ekran Kartsız Windows Server VDS**).
- VDS ise **Mesa3D llvmpipe (Software OpenGL 4.5)** kurar, yerel GPU PC ise atlar.
- Python/Node bağımlılıklarını, FFmpeg (`IMAGEIO_FFMPEG_EXE`), bağımsız `QLineBotLauncher v2.0`, shader'ları, PaperMC 1.21.4 + `QLineCam.jar` eklentisini kurar, masaüstüne **`QLineMC Studio Panel`** kısayolu oluşturur, 10/10 sağlık testini çalıştırır ve **http://localhost:3845** panelini otomatik açar.

### 2. Tek Komut (Windows PowerShell)
```powershell
git clone <REPO_URL> qlinemc-social-hub
cd qlinemc-social-hub
powershell -ExecutionPolicy Bypass -File .\install.ps1 -AutoLaunch
```

### 3. Ubuntu 22.04 / 24.04 Server Tek-Satır Kurulum (GitHub'dan Doğrudan — Önerilen!)
Ubuntu sunucunda tek satırla kur (ana Minecraft sunucuna dokunmaz, `--skip-test-server` modunda `/opt/qlinemc-social-hub` altına kurulur):
```bash
curl -fsSL https://raw.githubusercontent.com/KULLANICI/qlinemc-social-hub/main/ubuntu-one-line.sh | sudo REPO_URL="https://github.com/KULLANICI/qlinemc-social-hub.git" PANEL_PASSWORD="ISTEDIGIN_SIFRE" GEMINI_API_KEY="API_KEYIN" bash
```
Veya zaten klonladıysan:
```bash
git clone <REPO_URL> /opt/qlinemc-social-hub && cd /opt/qlinemc-social-hub
chmod +x install-ubuntu.sh && sudo PANEL_PASSWORD="ISTEDIGIN_SIFRE" GEMINI_API_KEY="API_KEYIN" ./install-ubuntu.sh --skip-test-server
```
- **Sıfır siyah ekran:** `Xvfb :99` (9:16 sanal dikey monitör) + yerleşik **Mesa `llvmpipe`** (`LIBGL_ALWAYS_SOFTWARE=1`) + bağımsız **MC 1.21.4 (Fabric + Sodium + Iris)** + 16 CC0 SFX + `xdotool` + FFmpeg `x11grab` + 4 GB NVMe Swap otomatik kurulur.
- **3 adet 7/24 `systemd` servisi:** `qlinemc-xvfb`, `qlinemc-panel` (`http://<VDS-IP>:3221`, giriş şifreli!) ve `qlinemc-autopilot` sistem açılışında otomatik başlar.
- **Opsiyonel Domain + HTTPS + Çift Şifre (Nginx Proxy Manager):** `sudo /opt/qlinemc-social-hub/deploy/npm-proxy-setup.sh`

### 4. Sonraki Açılışlar (Tek Tık)
Masaüstündeki **`QLineMC Studio Panel`** kısayoluna veya **`QLineMC-Baslat.bat`** dosyasına çift tıklayın — Panel (`3845`) + 7/24 Otopilot servisi arka planda açılır ve tarayıcı otomatik yönlenir.

## Soft-Flow Studio UX v2.0 Özellikleri
- **3 Ambient Soft Tema:** Üst bardan tek tıkla `Emerald Aurora`, `Midnight Sky` ve `Obsidian Gold` arasında geçiş.
- **Hızlı Komut Paleti (`Ctrl+K`):** Tüm sekmelere, harita taramasına, ortam dengelemeye ve bildirim testine klavyeden anında erişim.
- **Canlı 27×27 Harita Adaptasyon Radarı:** Taranan herhangi bir Minecraft haritasının güvenli zemin, köprü, tuzak, lav ve açık kamera açılarını (LOS) canlı radar canvas'ında görselleştirir.
- **9:16 Video Önizleme Lightbox'ı:** Üretilen videoları panel içinden izleyin, tek tıkla **TikTok** ve **%100 linksiz Instagram** açıklamalarını kopyalayın.

## Mimari & Modüller

| Klasör / Dosya | Açıklama |
|---|---|
| `QLineMC-TekTik-Kurulum.bat` / `install.ps1` | Akıllı donanım algılamalı tek-tık kurulum & masaüstü kısayolu oluşturucu |
| `QLineMC-Baslat.bat` | Panel + 7/24 Otopilot tek-tık başlatıcı |
| `dashboard/` | Sıfır harici npm bağımlılıklı Node.js REST API + Şifreli Soft-Flow Studio SPA (`http://<IP>:3221`) |
| `camera-eye/actor_bots/terrain_mapper.js` | Evrensel 3D Harita Tarayıcı v2.0 (7 harita sınıfı, 27×27 radar, taktik & açık kamera açıları) |
| `camera-eye/actor_bots/smart_actors.js` | 360° uçurum/lav korumalı, harita taktiğine adapte olan Pathfinder PvP aktör botları |
| `camera-eye/map_adapter.py` | Çoklu bölge harita adaptasyon köprüsü + QLineCam/Spectator kamera planı üretici |
| `vds-habitat/launcher/qline_launcher.py` | %100 bağımsız (`minecraft-launcher-lib`) SHA-256 kod kilitli `QLineBotLauncher v2.0` |
| `vds-habitat/autopilot_daemon.js` | 7/24 zamanlayıcı (`12:00 / 17:00 / 21:00 TR`) + Discord Webhook & Panel Bildirim Motoru |
| `vds-habitat/adaptive_governor.py` | RAM/CPU/GPU yüküne göre `ULTRA_GPU` / `BALANCED_VDS` / `ECO_SAFE` otomatik ortam dengeleyici |
| `qlinecam-plugin/` | Paper 1.21.4 sunucusu için 20 TPS Catmull-Rom smooth spline + Look-At kamera eklentisi |
| `video-engine/` | `ai_director.py`, `pro_studio.py` (`gemini-3.8-flash-tts`), `cinematic_scenes.py`, `script_generator.py` |
| `self_test.py` | 10 uçtan uca sağlık, güvenlik, Instagram ban-koruma, MapAdapter ve Otopilot test paketi |

## Güvenlik & Platform Kuralları
- **Instagram Ban Koruması:** 5 Instagram kanalının biyografi ve açıklamalarında hiçbir URL veya noktalı alan adı (`play.qlinemc.net` / `qlinemc.net`) kullanılmaz.
- **Kod Kilitli Launcher:** `QLineBotLauncher v2.0` yetkisiz açılımları `PermissionError` ile engeller; hile/ESP modu barındırmaz.
- **Gizli Dosyalar:** `.launcher_secret`, `camera_config.json` ve OAuth tokenları `.gitignore` ile repo dışındadır.
