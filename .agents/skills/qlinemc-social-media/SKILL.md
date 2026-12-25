---
name: qlinemc-social-media
description: >-
  QLineMC Minecraft sunucusu (play.qlinemc.net) için 15 kanallı (5 konsept x 3 platform:
  TikTok, Instagram Reels, YouTube Shorts) AI video üretim, @craftavia formüllü senaryo
  yazımı, 9:16 kinetik altyazılı video render ve yönetim paneli operasyon becerisi.
---

# QLineMC Sosyal Medya Uzmanı & AI Video Pipeline

Bu beceri, QLineMC Minecraft sunucusunun (`play.qlinemc.net` / `qlinemc.net`) TikTok, Instagram Reels ve YouTube Shorts ekosistemindeki **5 Konsept × 3 Platform = 15 Kanal** stratejisini ve AI video üretim hattını yönetmek için kullanılır.

## Marka & Sunucu Bilgileri
- **Sunucu Adı:** QLineMC
- **IP:** `play.qlinemc.net`
- **Web:** `qlinemc.net`
- **Ana Odak & Oyun Modları:** **TrapPvP** (birincil odak), BoxPvP, Practice, GensPvP, Parkour
- **Resmi Logo:** `assets/brand/qlinemc_logo_3d.png` (Kış/Zümrüt QLINE resmi sunucu logosu)
- **Hedef Kitle:** Türkiye Minecraft Java & Bedrock PvP oyuncuları

## Instagram Ban Koruması (ZORUNLU KURAL)
- Instagram biyografilerinde ve Reels açıklamalarında **asla** `https://`, `qlinemc.net`, `play.qlinemc.net` gibi tıklanabilir link veya noktalı alan adı kullanma (yeni hesaplarda otomatik ban/kısıtlamaya yol açar).
- Instagram'da sadece düz metin marka adı kullan (`🎮 Sunucu: QLineMC • TrapPvP & BoxPvP`). IP bilgisini yalnızca video görseli içinde veya öne çıkan hikayelerde paylaş.

## @craftavia Analizinden Çıkarılan 5 Viral İçerik Sütunu
1. **Absürt Skyblock / Sunucu Skeçleri (`skit`)**: 17-25 sn, 1. saniyede merak kancası, sürpriz son, sol altta `Canlandırma` etiketi.
2. **BoxPvP / TrapPvP / Practice Hızlı Tanıtım (`pvp_promo`)**: 22-30 sn, `"Türk Minecraft PvP Sunucusu Arıyorsan Buna Bak"` kancası, hızlı PvP aksiyonu.
3. **Oyuncu Rekoru & Sunucu İstatistiği (`record_story`)**: 25-35 sn, çarpıcı gerçek sayı/rekor odaklı belgesel anlatımı + yoruma çeken meydan okuma.
4. **Zengin vs Fakir Rol Yapma Dizisi (`rich_vs_poor`)**: 40-55 sn, bölümlü hikaye anlatımı (`Bölüm 1`, `Bölüm 2`...), takip etmeye teşvik eden cliffhanger.
5. **Hızlı Rehber & İlk Gün Taktiği (`guide`)**: 22-30 sn, 3 net adımda gelişim rehberi.

## Görsel Standartlar (9:16 — 1080×1920)
- **Üst Marka Rozeti:** Koyu zümrüt/altın çerçeveli pill rozet (`PLAY.QLINEMC.NET`) + altında oyun modu alt rozeti.
- **Altyazı:** Kalın siyah konturlu, büyük harf, 3'lü kelime gruplarında konuşulan kelime parlak sarı vurgulu kinetik ASS altyazı.
- **Seslendirme:** `edge-tts` (`tr-TR-AhmetNeural` / `tr-TR-EmelNeural`, `+10%` tempo) veya `gemini-3.8-flash-tts`.
- **Video Kaynağı:** `assets/gameplay/` içindeki Minecraft kayıtları (önerilen), `gemini-omni-1.2-flash` 9:16 AI klipleri veya yerleşik Minecraft temalı demo sahneler.

## CLI Komutları

### 1. Senaryo Üretme (Gemini API + Offline Yedek)
```powershell
python C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub\video-engine\script_generator.py `
  --topic "Skyblock adasında gizli zümrüt odası" `
  --format skit `
  --mode Skyblock `
  --platform TikTok
```

### 2. 9:16 Video Render Etme
```powershell
python C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub\video-engine\video_composer.py `
  --script "Adanın altında gizli bir oda buldum..." `
  --mode demo `
  --game-mode Skyblock `
  --badge-sub "QLINEMC SKYBLOCK" `
  --canlandirma `
  --output C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub\outputs\test_skit.mp4
```

### 3. 15 Kanal Yönetim Panelini Başlatma
```powershell
node C:\Users\yusuf\.gemini\antigravity\scratch\qlinemc-social-hub\dashboard\server.js
```
Panel varsayılan olarak `http://localhost:3845` adresinde açılır.
