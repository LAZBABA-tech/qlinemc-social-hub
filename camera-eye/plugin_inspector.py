#!/usr/bin/env python3
"""
QLineMC Sunucu Plugin Okuma & Anlama Motoru (camera-eye/plugin_inspector.py)
----------------------------------------------------------------------------
Herhangi bir Minecraft sunucusunun (yerel test-server/plugins veya ana Ubuntu
sunucudaki /root/.../plugins) eklentilerini tarar, JAR metadata'sını ve YAML
konfigürasyonlarını okuyarak sunucunun mimarisini otomatik anlar:
  1. Her .jar içinden `plugin.yml`, `paper-plugin.yml`, `bungee.yml` veya
     `velocity-plugin.json` okur -> ad, sürüm, yazar, açıklama, komutlar & aliaslar.
  2. Eklentiyi işlevine göre sınıflandırır (TrapPvP/PvP, Kamera, Protokol,
     Harita/WorldGuard, Ekonomi/Kasa, Yetki, Anticheat, Giriş/Auth, Genel).
  3. Eklenti config klasörlerinden arena, warp, kit ve bölge adlarını güvenle
     çıkarır (şifre, DB URL, token ve gizli anahtarları KESİNLİKLE okumaz/maskeler).
  4. Çekim & Bot Uyumluluk Uyarıları üretir (AuthMe/nLogin giriş gereksinimi,
     GrimAC/Vulcan/Matrix anticheat whitelist önerisi, QLineCam durumu vb.).

Çıktıyı `data/plugin_intelligence.json` içine kaydeder.
"""

import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PLUGINS_DIR = ROOT_DIR / "test-server" / "plugins"
OUT_FILE = ROOT_DIR / "data" / "plugin_intelligence.json"

SECRET_KEY_RE = re.compile(r"(pass|password|secret|token|apikey|api_key|jdbc|mysql|uri|webhook)", re.I)

CATEGORY_RULES = [
    ("Kamera & Çekim", ["qlinecam", "replay", "camera", "cinematic", "citizens", "npc"]),
    ("Anticheat", ["grim", "vulcan", "matrix", "spartan", "intave", "ncp", "nocheat", "polar", "karhu", "alice"]),
    ("Giriş & Güvenlik", ["authme", "nlogin", "fastlogin", "loginsecurity", "oPEnlogin", "limboauth"]),
    ("TrapPvP & PvP", ["trappvp", "boxpvp", "practice", "strikepractice", "duels", "combatlog", "pvp", "kitpvp", "gens"]),
    ("Harita & Bölge", ["worldguard", "worldedit", "fawe", "multiverse", "voidgen", "plotsquared", "schematics"]),
    ("Protokol & Sürüm", ["viaversion", "viabackwards", "viarewind", "geyser", "floodgate", "protocollib", "packetevents"]),
    ("Yetki & Yönetim", ["luckperms", "essentials", "cmi", "litebans", "spark", "plugman"]),
    ("Ekonomi & Kasa", ["vault", "economy", "crazycrates", "excellentcrates", "shopgui", "auction", "deluxemenus"]),
    ("Sohbet & Görünüm", ["tab", "placeholderapi", "itemsadder", "oraxen", "nexo", "decentholograms", "chat"]),
]


def parse_simple_yaml_meta(text: str) -> dict:
    """PyYAML olmadan dahi `plugin.yml` / `paper-plugin.yml` temel alanlarını + komutlarını okur."""
    meta = {"name": "", "version": "", "main": "", "description": "", "authors": [], "commands": []}
    lines = text.splitlines()
    in_commands = False
    cmd_indent = None

    for raw in lines:
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        s = raw.strip()

        if indent == 0:
            in_commands = False
            if ":" in s:
                k, v = s.split(":", 1)
                k = k.strip().lower()
                v = v.strip().strip('"').strip("'")
                if k == "name":
                    meta["name"] = v
                elif k == "version":
                    meta["version"] = v
                elif k == "main":
                    meta["main"] = v
                elif k == "description":
                    meta["description"] = v
                elif k == "author" and v:
                    meta["authors"].append(v)
                elif k == "authors" and v.startswith("["):
                    meta["authors"].extend([x.strip().strip('"').strip("'") for x in v.strip("[]").split(",") if x.strip()])
                elif k == "commands":
                    in_commands = True
                    cmd_indent = None
            continue

        if in_commands and ":" in s:
            if cmd_indent is None:
                cmd_indent = indent
            if indent == cmd_indent:
                cmd_name = s.split(":", 1)[0].strip().strip('"').strip("'")
                if cmd_name and not cmd_name.startswith("-"):
                    meta["commands"].append(f"/{cmd_name}")
    return meta


def classify_plugin(name: str, desc: str, commands: list[str]) -> str:
    blob = f"{name} {desc} {' '.join(commands)}".lower()
    for cat, keywords in CATEGORY_RULES:
        if any(kw.lower() in blob for kw in keywords):
            return cat
    return "Genel Eklenti"


def read_jar_plugin(jar_path: Path) -> dict:
    info = {
        "file": jar_path.name,
        "size_kb": round(jar_path.stat().st_size / 1024, 1),
        "name": jar_path.stem,
        "version": "?",
        "description": "",
        "authors": [],
        "commands": [],
        "descriptor": "none",
    }
    try:
        with zipfile.ZipFile(jar_path, "r") as zf:
            names = set(zf.namelist())
            for candidate in ("paper-plugin.yml", "plugin.yml", "bungee.yml"):
                if candidate in names:
                    raw = zf.read(candidate).decode("utf-8", errors="ignore")
                    parsed = parse_simple_yaml_meta(raw)
                    info["descriptor"] = candidate
                    if parsed["name"]:
                        info["name"] = parsed["name"]
                    if parsed["version"]:
                        info["version"] = parsed["version"]
                    if parsed["description"]:
                        info["description"] = parsed["description"][:180]
                    info["authors"] = parsed["authors"][:4]
                    info["commands"] = sorted(set(parsed["commands"]))[:20]
                    break
            else:
                if "velocity-plugin.json" in names:
                    vd = json.loads(zf.read("velocity-plugin.json").decode("utf-8", errors="ignore"))
                    info["descriptor"] = "velocity-plugin.json"
                    info["name"] = vd.get("name") or vd.get("id") or info["name"]
                    info["version"] = str(vd.get("version") or "?")
                    info["description"] = str(vd.get("description") or "")[:180]
                    info["authors"] = list(vd.get("authors") or [])[:4]
    except Exception as exc:
        info["error"] = str(exc)

    info["category"] = classify_plugin(info["name"], info["description"], info["commands"])
    return info


def scan_plugin_configs(plugins_dir: Path) -> dict:
    """Eklenti klasörlerindeki warp, arena, kit ve bölge isimlerini şifreleri atlayarak özetler."""
    discovered = {"warps": [], "arenas": [], "kits": [], "regions": [], "config_folders": []}
    for sub in sorted(plugins_dir.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        discovered["config_folders"].append(sub.name)
        low_dir = sub.name.lower()

        # Essentials / CMI warps
        warp_dir = sub / "warps"
        if warp_dir.is_dir():
            for wf in warp_dir.glob("*.yml"):
                discovered["warps"].append(wf.stem)

        # WorldGuard regions.yml
        if "worldguard" in low_dir:
            for rf in sub.rglob("regions.yml"):
                txt = rf.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(r"^\s{4}([a-zA-Z0-9_-]+):\s*$", txt, re.M):
                    reg = m.group(1)
                    if reg not in ("__global__", "flags", "owners", "members", "min", "max"):
                        discovered["regions"].append(reg)

        # Arena / Kit YAML dosyaları
        for yml in list(sub.glob("*.yml"))[:12]:
            lname = yml.name.lower()
            if not any(k in lname for k in ("arena", "kit", "warp", "trap", "duel", "map")):
                continue
            txt = yml.read_text(encoding="utf-8", errors="ignore")
            for ln in txt.splitlines()[:120]:
                if SECRET_KEY_RE.search(ln):
                    continue
                m = re.match(r"^\s{0,2}([a-zA-Z0-9_-]{3,28}):\s*$", ln)
                if m:
                    key = m.group(1)
                    if key.lower() in ("arenas", "kits", "warps", "settings", "messages", "config", "default", "enabled"):
                        continue
                    if "arena" in lname or "trap" in lname or "duel" in lname or "map" in lname:
                        discovered["arenas"].append(key)
                    elif "kit" in lname:
                        discovered["kits"].append(key)
                    elif "warp" in lname:
                        discovered["warps"].append(key)

    for k in ("warps", "arenas", "kits", "regions"):
        discovered[k] = sorted(set(discovered[k]))[:30]
    discovered["config_folders"] = discovered["config_folders"][:40]
    return discovered


def build_compatibility_insights(plugins: list[dict], configs: dict) -> list[dict]:
    insights = []
    cats = {}
    for p in plugins:
        cats.setdefault(p["category"], []).append(p["name"])

    if "Kamera & Çekim" in cats:
        insights.append({
            "level": "ok",
            "title": f"Kamera Eklentisi Algılandı ({', '.join(cats['Kamera & Çekim'])})",
            "detail": "20-TPS smooth spline kamera komutları doğrudan kullanılabilir.",
        })
    else:
        insights.append({
            "level": "warn",
            "title": "QLineCam Eklentisi Bu Klasörde Yok",
            "detail": "Akıcı 20-TPS spline kamera için test-server/plugins/QLineCam.jar eklentisini sunucuya atabilir veya spectator teleport modu kullanabilirsiniz.",
        })

    if "Anticheat" in cats:
        insights.append({
            "level": "warn",
            "title": f"Anticheat Tespit Edildi ({', '.join(cats['Anticheat'])})",
            "detail": "Canlı sunucuda çekim yapılacaksa QLineCam ve aktör botları için anticheat bypass/whitelist gerekir; harita kopyasıyla stüdyoda çekim daha güvenlidir.",
        })

    if "Giriş & Güvenlik" in cats:
        insights.append({
            "level": "warn",
            "title": f"Giriş Eklentisi Tespit Edildi ({', '.join(cats['Giriş & Güvenlik'])})",
            "detail": "Offline/cracked canlı sunucuda botların /login komutu girmesi veya muaf tutulması gerekir.",
        })

    if "Protokol & Sürüm" in cats:
        insights.append({
            "level": "ok",
            "title": f"Çoklu Sürüm Desteği ({', '.join(cats['Protokol & Sürüm'])})",
            "detail": "Bağımsız 1.21.4 QLineBotLauncher ve 1.21.11 istemciler sorunsuz bağlanabilir.",
        })

    if configs["warps"] or configs["arenas"] or configs["regions"]:
        parts = []
        if configs["arenas"]:
            parts.append(f"{len(configs['arenas'])} arena")
        if configs["warps"]:
            parts.append(f"{len(configs['warps'])} warp")
        if configs["regions"]:
            parts.append(f"{len(configs['regions'])} WorldGuard bölgesi")
        insights.append({
            "level": "ok",
            "title": "Harita Noktaları Konfigürasyonlardan Okundu",
            "detail": "Tespit edilenler: " + ", ".join(parts),
        })

    return insights


def inspect_plugins(plugins_dir: Path) -> dict:
    plugins_dir = plugins_dir.expanduser().resolve()
    if not plugins_dir.exists():
        raise FileNotFoundError(f"Plugins klasörü bulunamadı: {plugins_dir}")

    jars = sorted(plugins_dir.glob("*.jar"))
    plugins = [read_jar_plugin(j) for j in jars]
    configs = scan_plugin_configs(plugins_dir)
    insights = build_compatibility_insights(plugins, configs)

    all_commands = sorted({c for p in plugins for c in p.get("commands", [])})
    by_category = {}
    for p in plugins:
        by_category[p["category"]] = by_category.get(p["category"], 0) + 1

    report = {
        "ok": True,
        "scanned_at": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
        "plugins_dir": str(plugins_dir),
        "plugin_count": len(plugins),
        "command_count": len(all_commands),
        "categories": by_category,
        "commands": all_commands[:60],
        "configs": configs,
        "insights": insights,
        "plugins": plugins,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="QLineMC Sunucu Plugin Okuma & Anlama Motoru")
    parser.add_argument("--dir", default=str(DEFAULT_PLUGINS_DIR), help="Taranacak Minecraft plugins/ klasörü")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    res = inspect_plugins(Path(args.dir))
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
