# QLineMC Social Hub — Otonom 15 Kanal & AI Video Yaşam Alanı

QLineMC (`play.qlinemc.net`) için **5 Konsept × 3 Platform (TikTok, Instagram Reels, YouTube Shorts) = 15 Kanallı** sosyal medya yönetim paneli, özel **QLineSoft v1.0 GLSL Shader**, yalnızca kodla açılan **QLineBotLauncher**, **20-TPS `QLineCam` Paper Kamera Eklentisi**, **Mineflayer Aktör Botları** ve **AI Yönetmen Gözü** (`gemini-helium` Video Analizi + `gemini-3.8-flash-tts`) içeren tek-komut kurulabilir otonom stüdyo reposu.

## Tek Komutla Kurulum (Windows 11 / GPU'suz Windows Server VDS)

```powershell
git clone <REPO_URL> qlinemc-social-hub
cd qlinemc-social-hub
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Kurulum tamamlandıktan sonra ortam değişkenini ayarlayın ve paneli açın:
```powershell
$env:GEMINI_API_KEY = "BURAYA_API_ANAHTARINIZ"
node .\dashboard\server.js
```
Panel adresi: **http://localhost:3845** (VDS üzerinde `http://<VDS-IP>:3845`)

## Mimari & Modüller

| Klasör / Dosya | Açıklama |
|---|---|
| `dashboard/` | Sıfır dış npm bağımlılıklı Node.js REST API + Soft-Flow Yaşam Alanı & 15 Kanal Paneli |
| `vds-habitat/shaders/QLineSoft_v1.0/` | GPU'suz VDS (Mesa3D `llvmpipe`) dostu özel ACES + Soft Bloom GLSL shader paketi |
| `vds-habitat/launcher/qline_launcher.py` | Yalnızca dahili SHA-256 token ile açılan izole kamera başlatıcı (`QLineBotLauncher`) |
| `vds-habitat/setup-vds-windows-server.ps1` | Ekran kartsız Windows Server VDS için Mesa3D + Firewall + 7/24 servis kurulumu |
| `qlinecam-plugin/` | Paper 1.21.4 sunucusu için 20 TPS Catmull-Rom smooth spline + Look-At kamera eklentisi |
| `camera-eye/` | RCON yönetmeni, DWM OpenGL yakalayıcı, Mineflayer aktör botları (`ZenginPvP`, `TuzakciPRO`) ve tam otonom çekim orkestratörü |
| `video-engine/` | `ai_director.py` (Gemini Video Vision), `pro_studio.py` (`gemini-3.8-flash-tts`), `cinematic_scenes.py`, `script_generator.py`, `youtube_uploader.py` |
| `self_test.py` | Shader, Launcher kilidi, Instagram ban-koruma denetimi, API ve Gemini senaryo uçtan uca test paketi |

## Güvenlik & Platform Kuralları
- **Instagram Ban Koruması:** 5 Instagram kanalının biyografi ve açıklamalarında hiçbir URL veya noktalı alan adı (`play.qlinemc.net` / `qlinemc.net`) kullanılmaz.
- **Kod Kilitli Launcher:** `QLineBotLauncher` dışarıdan yetkisiz açılımları `PermissionError` ile engeller.
- **Gizli Dosyalar:** `.launcher_secret`, `camera_config.json` ve OAuth tokenları `.gitignore` ile repo dışındadır.
