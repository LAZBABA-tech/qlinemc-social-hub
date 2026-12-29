#!/usr/bin/env python3
"""
QLineMC Sosyal Medya AI Senaryo ve İçerik Üreticisi.
@craftavia rakip analizinden çıkarılan 5 viral formata göre
Gemini API kullanarak Türkçe TikTok/Reels/Shorts senaryoları üretir.
"""

import argparse
import json
import os
import sys
from pathlib import Path

FORMAT_SPECS = {
    "skit": {
        "name": "TrapPvP Tuzak Skeci (Canlandırma)",
        "duration": "17-25 saniye",
        "canlandirma": True,
        "badge_sub": "QLINEMC TRAPPVP",
        "guide": (
            "1. saniyede merak uyandıran bir TrapPvP tuzak olayıyla başla (örn. 'Tam set Netherite oyuncuyu tek piston tuzağıyla düşürdüm'). "
            "Hızlı aksiyon ve şaşırtıcı ganimet/twist ekle. Son 3 saniyede QLineMC TrapPvP çağrısı yap."
        ),
        "hashtags": ["#minecraft", "#trappvp", "#minecraftpvp", "#qlinemc", "#fyp"],
    },
    "pvp_promo": {
        "name": "BoxPvP / TrapPvP / Practice Tanıtımı",
        "duration": "22-30 saniye",
        "canlandirma": False,
        "badge_sub": "BOXPVP & PRACTICE",
        "guide": (
            "'Türk Minecraft PvP sunucusu arıyorsan buna bak' gibi doğrudan hedefleyici kanca ile başla. "
            "Sıfır lag, özel kitler, TrapPvP ve BoxPvP aksiyonunu kısa vurucu cümlelerle anlat. "
            "IP ve yorum sorusuyla bitir."
        ),
        "hashtags": ["#minecraft", "#minecraftpvp", "#boxpvp", "#minecraftsunucu", "#qlinemc"],
    },
    "record_story": {
        "name": "Oyuncu Rekoru & Sunucu İstatistiği",
        "duration": "25-35 saniye",
        "canlandirma": False,
        "badge_sub": "SUNUCU REKORLARI",
        "guide": (
            "Belirli çarpıcı bir sayı ile başla (örn. 'Tek adada 500.000 elmas bloğu' veya '48 saatte kırılan rekor'). "
            "Belgesel/spor özeti temposunda olayı anlat. İzleyiciye meydan okuyan bir yorum sorusuyla kapat."
        ),
        "hashtags": ["#minecraft", "#minecrafttürkiye", "#skyblock", "#qlinemc", "#keşfet"],
    },
    "rich_vs_poor": {
        "name": "Zengin vs Fakir Rol Yapma Dizisi",
        "duration": "40-55 saniye",
        "canlandirma": True,
        "badge_sub": "ZENGİN vs FAKİR",
        "guide": (
            "Aynı sunucuda yan yana başlayan iki oyuncunun (zengin vs fakir) dramatik/komik kontrastını anlat. "
            "Bölüm numarası hissi ver, sonunda '2. bölüm için takip et' ve play.qlinemc.net çağrısı yap."
        ),
        "hashtags": ["#minecraft", "#minecrafttürkiye", "#zenginvsfakir", "#minecrafthikaye", "#qlinemc"],
    },
    "guide": {
        "name": "Hızlı Rehber & İlk Gün Taktiği",
        "duration": "22-30 saniye",
        "canlandirma": False,
        "badge_sub": "HIZLI REHBER",
        "guide": (
            "Yeni başlayan bir oyuncunun QLineMC'de ilk 10 dakikada nasıl hızla gelişeceğini 3 net adımda anlat. "
            "Özel ekonomi, görevler ve zindan sistemini vurgula."
        ),
        "hashtags": ["#minecraft", "#minecraftrehber", "#minecraftsunucu", "#qlinemc", "#shorts"],
    },
}


def fallback_script(topic: str, fmt: str, game_mode: str, platform: str = "TikTok") -> dict:
    spec = FORMAT_SPECS.get(fmt, FORMAT_SPECS["skit"])
    templates = {
        "skit": {
            "title": f"{topic or 'Adada gizli bir zindan kapısı buldum'}",
            "hook": "Adanın altında kimsenin görmediği bir kapı buldum.",
            "script_text": (
                "Adanın altında kimsenin görmediği bir kapı buldum. "
                "İçinden efsanevi bir boss çıkacak sandım. "
                "Kapıyı kırdım, karşıma elli tane zümrüt sandığı çıktı! "
                "Böyle sürpriz etkinlikler için QLineMC Skyblock'a gel, IP ekranda!"
            ),
            "cta_question": "Sen olsan sandıkları paylaşır mıydın yoksa tek başına mı alırdın? Yorumlara yaz!",
            "video_prompt": (
                "Vertical 9:16 cinematic Minecraft Skyblock gameplay scene in bright crisp daylight shaders, "
                "player discovering a glowing emerald secret vault door beneath a floating island, dynamic camera zoom, vibrant colors"
            ),
        },
        "pvp_promo": {
            "title": f"{topic or 'Türk Minecraft BoxPvP Sunucusu Arıyorsan Buna Bak'}",
            "hook": "Türk Minecraft PvP sunucusu arıyorsan hemen dur ve buna bak.",
            "script_text": (
                "Türk Minecraft PvP sunucusu arıyorsan hemen dur ve buna bak. "
                "QLineMC'de sıfır lag BoxPvP, tuzaklı TrapPvP ve rekabetçi Practice arenaları seni bekliyor. "
                "Özel büyülerle rakibini tek komboyla uçur, sıralamada zirveye çık. "
                "IP play nokta qlinemc nokta net, hemen katıl!"
            ),
            "cta_question": "BoxPvP mi yoksa TrapPvP mi? Tarafını yorumlarda seç!",
            "video_prompt": (
                "Vertical 9:16 high-energy Minecraft PvP arena battle with glowing diamond and netherite swords, "
                "dramatic particle effects, fast cinematic camera swoop over a medieval PvP colosseum"
            ),
        },
        "record_story": {
            "title": f"{topic or 'QLineMC Skyblock kasasında 420.000 elmas bloğu birikti'}",
            "hook": "Tek bir gecede sunucu ekonomisini sallayan o rekoru gördün mü?",
            "script_text": (
                "Tek bir gecede sunucu ekonomisini sallayan o rekoru gördün mü? "
                "QLineMC Skyblock'ta üç kişilik bir ekip tam dört yüz yirmi bin elmas bloğu topladı. "
                "Özel zindan görevlerini durmadan dönerek liderlik tablosunda birinci sıraya yerleştiler. "
                "Bu rekoru kırabilir misin? play nokta qlinemc nokta net adresine gel ve dene!"
            ),
            "cta_question": "Sence bu rekor kaç günde kırılır? Tahminini yaz!",
            "video_prompt": (
                "Vertical 9:16 cinematic aerial flyover of a massive floating Minecraft Skyblock kingdom "
                "made of glowing diamond and emerald blocks, floating islands, golden sunset lighting"
            ),
        },
        "rich_vs_poor": {
            "title": f"{topic or 'Zengin vs Fakir Bölüm 1: İlk Gün'}",
            "hook": "Aynı sunucu, aynı ada, ama iki tamamen farklı kader.",
            "script_text": (
                "Aynı sunucu, aynı ada, ama iki tamamen farklı kader. "
                "Zengin oyuncu ilk dakikada elmas kazmayla zindana inerken, fakir oyuncu tek bir tahta kazmayla başladı. "
                "Fakat kimsenin bilmediği gizli görev NPC'sini ilk bulan fakir oyuncu oldu. "
                "Bir sonraki bölümde dengeler tamamen değişiyor! İkinci bölüm için takip et, IP play nokta qlinemc nokta net."
            ),
            "cta_question": "2. bölümde sence kim kazanacak? Zengin mi Fakir mi?",
            "video_prompt": (
                "Vertical 9:16 split contrast Minecraft cinematic scene showing a tiny wooden starter hut next to a giant glowing emerald mansion "
                "on a Skyblock island, warm dramatic shaders, storytelling atmosphere"
            ),
        },
        "guide": {
            "title": f"{topic or 'QLineMC İlk 10 Dakikada Zengin Olma Rehberi'}",
            "hook": "QLineMC'ye yeni başladıysan bu üç adımı sakın kaçırma.",
            "script_text": (
                "QLineMC'ye yeni başladıysan bu üç adımı sakın kaçırma. "
                "Bir: lobiden Skyblock veya BoxPvP modunu seçip başlangıç görevini al. "
                "İki: günlük zindan ödüllerini toplayıp özel ekonomide hızlıca yüksel. "
                "Üç: takımını kur ve haftalık etkinlik ödüllerini kap. IP ekranda!"
            ),
            "cta_question": "En sevdiğin QLineMC oyun modu hangisi? Yorumlara bırak!",
            "video_prompt": (
                "Vertical 9:16 crisp Minecraft tutorial showcase flying through a vibrant emerald medieval server lobby, "
                "custom quest NPCs and glowing portals, clean cinematic lighting"
            ),
        },
    }
    base = templates.get(fmt, templates["skit"])
    if (platform or "").lower() == "instagram":
        caption = (
            f"{base['title']}\n\n"
            f"{base['cta_question']}\n\n"
            f"🎮 Sunucu: QLineMC ({game_mode})\n"
            f"⚔️ Modlar: TrapPvP • BoxPvP • Practice • GensPvP • Parkour\n\n"
            f"{' '.join(spec['hashtags'])}"
        )
    else:
        caption = (
            f"{base['title']}\n\n"
            f"{base['cta_question']}\n\n"
            f"🎮 IP: play.qlinemc.net\n"
            f"🌐 Site: qlinemc.net\n"
            f"⚔️ Modlar: TrapPvP • BoxPvP • Practice • GensPvP • Parkour\n\n"
            f"{' '.join(spec['hashtags'])}"
        )
    return {
        "format": fmt,
        "format_name": spec["name"],
        "game_mode": game_mode,
        "title": base["title"],
        "hook": base["hook"],
        "script_text": base["script_text"],
        "badge_top": "PLAY.QLINEMC.NET",
        "badge_sub": f"QLINEMC {game_mode.upper()}" if game_mode else spec["badge_sub"],
        "canlandirma": spec["canlandirma"],
        "cta_question": base["cta_question"],
        "hashtags": spec["hashtags"],
        "caption": caption,
        "video_prompt": base["video_prompt"],
        "source": "template_fallback",
    }


def generate_with_gemini(topic: str, fmt: str, game_mode: str, platform: str) -> dict:
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("BURAYA_"):
        return fallback_script(topic, fmt, game_mode, platform)

    spec = FORMAT_SPECS.get(fmt, FORMAT_SPECS["skit"])
    prompt = f"""
Sen QLineMC (Türk Minecraft sunucusu, IP: play.qlinemc.net, Modlar: TrapPvP, BoxPvP, Practice, GensPvP, Parkour, Özel Ekonomi, Görevler ve Zindanlar) için viral kısa video senaryoları yazan üst düzey bir sosyal medya uzmanısın.

Viral kısa video kuralları:
- İlk 2 saniyede çok güçlü kanca (hook) olmalı (merak, spesifik sayı veya doğrudan oyuncu hedefleme).
- Cümleler kısa, akıcı, seslendirmeye (TTS) uygun doğal Türkçe olmalı.
- Süre hedefi: {spec['duration']} (yaklaşık 40-85 kelime).
- Son 3 saniyede mutlaka 'play nokta qlinemc nokta net' veya 'QLineMC'ye gel' çağrısı olmalı.
- Açıklamada izleyiciyi yoruma çekecek ikili tartışma sorusu olmalı.

Görev:
- Format: {spec['name']} ({fmt})
- Format Rehberi: {spec['guide']}
- Oyun Modu: {game_mode}
- Hedef Platform: {platform}
- Konu / İstek: {topic}

SADECE geçerli bir JSON objesi döndür (markdown kod bloğu olmadan):
{{
  "title": "Kısa dikkat çekici video başlığı",
  "hook": "İlk 2 saniye kanca cümlesi",
  "script_text": "TTS seslendirme için tam Türkçe konuşma metni (emoji veya parantez içi not olmadan, sade akıcı cümleler)",
  "badge_top": "PLAY.QLINEMC.NET",
  "badge_sub": "Üst alt başlık örn. QLINEMC SKYBLOCK",
  "canlandirma": {str(spec['canlandirma']).lower()},
  "cta_question": "Yorumlarda etkileşim yaratacak kısa soru",
  "hashtags": ["#minecraft", "#qlinemc", "#minecrafttürkiye", "...en fazla 5 etiket"],
  "video_prompt": "English visual prompt for 9:16 vertical Minecraft cinematic AI video matching this script"
}}
""".strip()

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        last_err = None
        for model_name in ("gemini-helium", "gemini-3.5-flash-lite", "gemini-4-neon"):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                raw = (resp.text or "").strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1]
                    if raw.endswith("```"):
                        raw = raw[:-3]
                data = json.loads(raw.strip())
                hashtags = data.get("hashtags") or spec["hashtags"]
                if platform.lower() == "instagram":
                    # Instagram ban koruması: açıklamada asla link veya noktalı domain koyma
                    caption = (
                        f"{data['title']}\n\n"
                        f"{data.get('cta_question', '')}\n\n"
                        f"🎮 Sunucu: QLineMC ({game_mode})\n\n"
                        f"{' '.join(hashtags)}"
                    )
                else:
                    caption = (
                        f"{data['title']}\n\n"
                        f"{data.get('cta_question', '')}\n\n"
                        f"🎮 IP: play.qlinemc.net\n"
                        f"⚔️ Mod: {game_mode}\n\n"
                        f"{' '.join(hashtags)}"
                    )
                data["format"] = fmt
                data["format_name"] = spec["name"]
                data["game_mode"] = game_mode
                data["caption"] = caption
                data["source"] = f"gemini:{model_name}"
                return data
            except Exception as exc:
                last_err = str(exc)
                continue
        res = fallback_script(topic, fmt, game_mode, platform)
        res["warning"] = f"Gemini fallback kullanıldı: {last_err}"
        return res
    except Exception as exc:
        res = fallback_script(topic, fmt, game_mode, platform)
        res["warning"] = f"SDK fallback kullanıldı: {exc}"
        return res


def main():
    parser = argparse.ArgumentParser(description="QLineMC AI Senaryo Üretici")
    parser.add_argument("--topic", default="", help="Video konusu")
    parser.add_argument("--format", default="skit", choices=list(FORMAT_SPECS.keys()))
    parser.add_argument("--mode", default="TrapPvP", help="Oyun modu")
    parser.add_argument("--platform", default="TikTok", help="Hedef platform")
    parser.add_argument("--offline", action="store_true", help="API çağırmadan şablon üret")
    parser.add_argument("--out", default="", help="JSON çıktı dosya yolu")
    args = parser.parse_args()

    result = (
        fallback_script(args.topic, args.format, args.mode, args.platform)
        if args.offline
        else generate_with_gemini(args.topic, args.format, args.mode, args.platform)
    )

    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(payload, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
