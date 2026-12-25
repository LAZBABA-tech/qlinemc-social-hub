#!/usr/bin/env python3
"""
QLineMC Toplu (Batch) 9:16 Video Üretim Aracı.
data/db.json içindeki henüz render edilmemiş videoları tek komutla
sırayla 1080x1920 MP4 olarak üretir ve veritabanını günceller.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from video_composer import compose_video

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "db.json"
OUTPUTS_DIR = ROOT_DIR / "outputs"


def slugify(text: str) -> str:
    s = (
        text.lower()
        .replace("ı", "i")
        .replace("İ", "i")
        .replace("ğ", "g")
        .replace("ü", "u")
        .replace("ş", "s")
        .replace("ö", "o")
        .replace("ç", "c")
    )
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:36] or "qlinemc_video"


def main():
    parser = argparse.ArgumentParser(description="QLineMC Batch Video Producer")
    parser.add_argument("--mode", default="demo", choices=["demo", "gameplay", "ai"])
    parser.add_argument("--voice", default="male", help="male | female")
    parser.add_argument("--limit", type=int, default=5, help="En fazla kaç video üretilsin")
    parser.add_argument("--force", action="store_true", help="Zaten render edilmişleri de yeniden üret")
    args = parser.parse_args()

    db = json.loads(DB_PATH.read_text(encoding="utf-8"))
    produced = []

    for v in db.get("videos", []):
        if len(produced) >= args.limit:
            break
        if v.get("outputFile") and not args.force:
            continue
        script_text = (v.get("scriptText") or "").strip()
        if not script_text:
            continue

        file_name = f"{v['id']}_{slugify(v.get('title', 'video'))}.mp4"
        out_path = OUTPUTS_DIR / file_name
        print(f"[RENDER] {v['id']} -> {file_name}", flush=True)

        meta = compose_video(
            script_text=script_text,
            output_mp4=out_path,
            mode=args.mode,
            game_mode=v.get("gameMode", "Skyblock"),
            badge_top=v.get("badgeTop", "PLAY.QLINEMC.NET"),
            badge_sub=v.get("badgeSub", "QLINEMC"),
            canlandirma=bool(v.get("canlandirma", False)),
            voice=args.voice,
            ai_prompt=v.get("videoPrompt", ""),
        )
        v["outputFile"] = f"/outputs/{file_name}"
        v["status"] = "Render Hazır"
        produced.append({"id": v["id"], "file": file_name, "duration": meta["duration"]})

    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"produced_count": len(produced), "items": produced}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
