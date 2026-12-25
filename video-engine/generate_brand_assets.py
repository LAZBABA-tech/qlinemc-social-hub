#!/usr/bin/env python3
"""
QLineMC Pro Marka Varlık Üreticisi:
1. Gemini Nano Banana 3 ile şeffaf arka planlı 3D Minecraft tarzı QLineMC amblemi
2. Lyria (lyria-3-clip-preview / lyria-4) ile stüdyo kalitesi telifsiz arka plan müziği
"""

import base64
import os
import sys
from pathlib import Path
from google import genai

ROOT_DIR = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT_DIR / "assets" / "brand"
MUSIC_DIR = ROOT_DIR / "assets" / "music"


def generate_3d_logo(client: genai.Client) -> Path:
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    out = BRAND_DIR / "qlinemc_logo_3d.png"
    print("[1/2] Gemini Nano Banana 3 ile 3D Minecraft QLineMC logosu üretiliyor...", flush=True)
    resp = client.interactions.create(
        model="gemini-nano-banana-3",
        input=(
            "A crisp 3D voxel Minecraft-style gaming emblem icon of a glowing emerald crystal crown "
            "and a bold metallic gold letter 'Q' shield badge, vibrant emerald green and bright gold colors, "
            "clean sharp edges, game UI logo style, no text other than the Q emblem, no drop shadow."
        ),
        response_modalities=["text", "image"],
        generation_config={"thinking_level": "medium"},
        response_format={
            "type": "image",
            "background": "transparent",
            "mime_type": "image/png",
            "aspect_ratio": "1:1",
            "image_size": "1K",
        },
    )
    if not resp.output_image or not resp.output_image.data:
        raise RuntimeError("Logo üretimi boş döndü.")
    out.write_bytes(base64.b64decode(resp.output_image.data))
    print(f"OK -> {out} ({out.stat().st_size} bytes)", flush=True)
    return out


def generate_pro_music(client: genai.Client) -> Path:
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    out = MUSIC_DIR / "qlinemc_pro_bgm.mp3"
    print("[2/2] Lyria ile stüdyo kalitesi Minecraft macera/skeç arka plan müziği üretiliyor...", flush=True)
    prompt = (
        "Upbeat, playful, catchy instrumental Minecraft gaming adventure background music for TikTok Shorts, "
        "crisp marimba, bright plucky pizzicato strings, light modern percussive groove, fun energetic tempo 122 BPM, "
        "clean mix that leaves room for voiceover, purely instrumental, no vocals."
    )
    last_err = None
    for model_name in ("lyria-3-clip-preview", "lyria-4"):
        try:
            resp = client.interactions.create(model=model_name, input=prompt)
            if resp.output_audio and resp.output_audio.data:
                out.write_bytes(base64.b64decode(resp.output_audio.data))
                print(f"OK ({model_name}) -> {out} ({out.stat().st_size} bytes)", flush=True)
                return out
        except Exception as exc:
            last_err = str(exc)
            print(f"Uyarı ({model_name}): {exc}", flush=True)
    raise RuntimeError(f"Müzik üretilemedi: {last_err}")


def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        sys.exit("GEMINI_API_KEY bulunamadı.")
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": 300_000})
    generate_3d_logo(client)
    generate_pro_music(client)


if __name__ == "__main__":
    main()
