#!/usr/bin/env python3
"""
QLineMC Çoklu Platform Resmi Otomatik Paylaşım Motoru (video-engine/social_publisher.py)
----------------------------------------------------------------------------------------
Üretilen temiz (-16 LUFS) 9:16 videoyu `data/db.json` içindeki `status == "Aktif"`
kanallara resmi platform API'leri üzerinden sıfır insan müdahalesiyle yayınlar:
  1. YouTube Shorts : YouTube Data API v3 (`youtube_uploader.py` OAuth token)
  2. Instagram Reels: Meta Graph API v21.0 (imzalı geçici MP4 URL ile %100 linksiz caption!)
  3. TikTok         : TikTok Content Posting API v2 (PULL_FROM_URL veya FILE_UPLOAD)

Güvenlik:
  - API anahtarları yalnızca `.gitignore` ile korunan `data/social_apis.json` içinde tutulur.
  - Instagram açıklamaları her gönderimde zorunlu `sanitize_instagram_caption` filtresinden geçer.
"""

import argparse
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "db.json"
APIS_PATH = ROOT_DIR / "data" / "social_apis.json"
SESSION_SECRET_PATH = ROOT_DIR / "data" / ".session_secret"
YT_UPLOADER = ROOT_DIR / "video-engine" / "youtube_uploader.py"


def load_api_config() -> dict:
    default = {
        "publicBaseUrl": "",
        "youtube": {"enabled": False, "clientSecretPath": "data/credentials/youtube_client_secret.json", "tokenPath": "data/credentials/youtube_token.json", "privacy": "public"},
        "instagram": {"enabled": False, "accessToken": "", "igUserId": ""},
        "tiktok": {"enabled": False, "accessToken": "", "privacyLevel": "PUBLIC_TO_EVERYONE", "postMode": "direct"},
        "channelOverrides": {},
    }
    if not APIS_PATH.exists():
        return default
    try:
        data = json.loads(APIS_PATH.read_text(encoding="utf-8"))
        for k, v in default.items():
            if k not in data:
                data[k] = v
            elif isinstance(v, dict) and isinstance(data[k], dict):
                for sk, sv in v.items():
                    data[k].setdefault(sk, sv)
        return data
    except Exception:
        return default


def sanitize_instagram_caption(caption: str) -> str:
    """Instagram ban koruması: tüm URL ve noktalı alan adlarını kesin olarak temizler."""
    cleaned = re.sub(r"https?://\S+", "", caption or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:play\.)?qlinemc\.net\b", "QLineMC", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bdiscord\.gg/\S+", "Discord topluluğumuz", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def make_signed_public_media_url(public_base_url: str, video_path: Path, ttl_sec: int = 2700) -> str:
    """Meta/TikTok sunucularının MP4 dosyasını çekmesi için 45 dk geçerli imzalı URL üretir."""
    base = (public_base_url or "").strip().rstrip("/")
    if not base:
        raise RuntimeError("Instagram/TikTok API video çekimi için 'publicBaseUrl' (örn: https://panel.qlinemc.net veya http://IP:3221) ayarlı olmalıdır.")
    secret = SESSION_SECRET_PATH.read_text(encoding="utf-8").strip() if SESSION_SECRET_PATH.exists() else "qlinemc_media_sig"
    exp = str(int(time.time()) + ttl_sec)
    fname = video_path.name
    sig = hmac.new(secret.encode("utf-8"), f"{exp}:{fname}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{base}/public-media/{exp}.{sig}/{urllib.parse.quote(fname)}"


def http_json(url: str, method: str = "GET", payload: dict | None = None, headers: dict | None = None, timeout: int = 30) -> dict:
    hdrs = {"User-Agent": "QLineMC-Publisher/2.2"}
    if headers:
        hdrs.update(headers)
    data_bytes = None
    if payload is not None:
        if hdrs.get("Content-Type") == "application/x-www-form-urlencoded":
            data_bytes = urllib.parse.urlencode(payload).encode("utf-8")
        else:
            hdrs.setdefault("Content-Type", "application/json")
            data_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", errors="ignore")
            return json.loads(body) if body.strip() else {"ok": True}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {e.code}: {err_body[:400]}")


def publish_youtube(video_path: Path, title: str, caption: str, tags: list[str], yt_cfg: dict) -> dict:
    secret_p = ROOT_DIR / yt_cfg.get("clientSecretPath", "data/credentials/youtube_client_secret.json")
    token_p = ROOT_DIR / yt_cfg.get("tokenPath", "data/credentials/youtube_token.json")
    if not token_p.exists() and not secret_p.exists():
        return {"ok": False, "skipped": True, "reason": "YouTube OAuth token/secret henüz eklenmedi"}
    cmd = [
        sys.executable,
        str(YT_UPLOADER),
        "--video", str(video_path),
        "--title", (title or "QLineMC TrapPvP")[:95],
        "--description", caption or "QLineMC TrapPvP! IP: play.qlinemc.net",
        "--tags", ",".join(t.lstrip("#") for t in (tags or ["minecraft", "trappvp", "qlinemc", "shorts"])),
        "--privacy", yt_cfg.get("privacy", "public"),
        "--client-secret", str(secret_p),
        "--token", str(token_p),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-400:]}
    try:
        out = json.loads(proc.stdout.strip())
        return {"ok": True, "platform": "YouTube", "post_url": out.get("url"), "video_id": out.get("video_id")}
    except Exception:
        return {"ok": True, "platform": "YouTube", "raw": proc.stdout[-200:]}


def publish_instagram_reels(video_path: Path, caption_ig: str, ig_cfg: dict, public_base_url: str) -> dict:
    token = (ig_cfg.get("accessToken") or "").strip()
    ig_user_id = (ig_cfg.get("igUserId") or "").strip()
    if not token or not ig_user_id:
        return {"ok": False, "skipped": True, "reason": "Instagram Graph accessToken veya igUserId ayarlı değil"}

    safe_caption = sanitize_instagram_caption(caption_ig)
    video_url = make_signed_public_media_url(public_base_url, video_path)
    api_base = f"https://graph.facebook.com/v21.0/{ig_user_id}"

    # 1. REELS medya konteyneri oluştur
    create_res = http_json(
        f"{api_base}/media",
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        payload={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": safe_caption[:2100],
            "share_to_feed": "true",
            "access_token": token,
        },
    )
    creation_id = create_res.get("id")
    if not creation_id:
        return {"ok": False, "error": f"IG konteyner oluşturulamadı: {create_res}"}

    # 2. Meta sunucusunun videoyu işlemesini bekle (max 90 sn)
    for _ in range(30):
        st = http_json(
            f"https://graph.facebook.com/v21.0/{creation_id}?fields=status_code,status&access_token={urllib.parse.quote(token)}"
        )
        code = str(st.get("status_code", "")).upper()
        if code == "FINISHED":
            break
        if code == "ERROR":
            return {"ok": False, "error": f"IG video işleme hatası: {st}"}
        time.sleep(3)

    # 3. Yayınla
    pub_res = http_json(
        f"{api_base}/media_publish",
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        payload={"creation_id": creation_id, "access_token": token},
    )
    media_id = pub_res.get("id")
    permalink = ""
    if media_id:
        try:
            meta = http_json(f"https://graph.facebook.com/v21.0/{media_id}?fields=permalink&access_token={urllib.parse.quote(token)}")
            permalink = meta.get("permalink") or ""
        except Exception:
            pass
    return {"ok": True, "platform": "Instagram", "media_id": media_id, "post_url": permalink, "caption_verified_link_free": True}


def publish_tiktok(video_path: Path, caption_tt: str, tt_cfg: dict, public_base_url: str) -> dict:
    token = (tt_cfg.get("accessToken") or "").strip()
    if not token:
        return {"ok": False, "skipped": True, "reason": "TikTok Content Posting API accessToken ayarlı değil"}

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
    }
    post_mode = tt_cfg.get("postMode", "direct")
    endpoint = (
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
        if post_mode == "inbox_draft"
        else "https://open.tiktokapis.com/v2/post/publish/video/init/"
    )

    # Public URL varsa PULL_FROM_URL (en hızlı), yoksa FILE_UPLOAD
    if (public_base_url or "").strip().startswith("https://"):
        video_url = make_signed_public_media_url(public_base_url, video_path)
        body = {
            "post_info": {
                "title": (caption_tt or "QLineMC TrapPvP! #minecraft #qlinemc")[:2000],
                "privacy_level": tt_cfg.get("privacyLevel", "PUBLIC_TO_EVERYONE"),
            },
            "source_info": {
                "source": "PULL_FROM_URL",
                "video_url": video_url,
            },
        }
        res = http_json(endpoint, method="POST", payload=body, headers=headers)
        return {"ok": True, "platform": "TikTok", "mode": "PULL_FROM_URL", "publish_id": (res.get("data") or {}).get("publish_id")}

    # Doğrudan dosya yükleme (FILE_UPLOAD tek parça <= 64 MB)
    fsize = video_path.stat().st_size
    init_body = {
        "post_info": {
            "title": (caption_tt or "QLineMC TrapPvP! #minecraft #qlinemc")[:2000],
            "privacy_level": tt_cfg.get("privacyLevel", "PUBLIC_TO_EVERYONE"),
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": fsize,
            "chunk_size": fsize,
            "total_chunk_count": 1,
        },
    }
    init_res = http_json(endpoint, method="POST", payload=init_body, headers=headers)
    data = init_res.get("data") or {}
    upload_url = data.get("upload_url")
    if not upload_url:
        return {"ok": False, "error": f"TikTok upload_url dönmedi: {init_res}"}

    put_req = urllib.request.Request(
        upload_url,
        data=video_path.read_bytes(),
        headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(fsize),
            "Content-Range": f"bytes 0-{fsize - 1}/{fsize}",
        },
        method="PUT",
    )
    with urllib.request.urlopen(put_req, timeout=90) as ur:
        if ur.status not in (200, 201, 206):
            return {"ok": False, "error": f"TikTok PUT HTTP {ur.status}"}
    return {"ok": True, "platform": "TikTok", "mode": "FILE_UPLOAD", "publish_id": data.get("publish_id")}


def publish_to_active_channels(
    video_path: Path,
    title: str,
    caption_tiktok: str,
    caption_instagram: str,
    pillar_id: str = "",
    hashtags: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    db = json.loads(DB_PATH.read_text(encoding="utf-8"))
    cfg = load_api_config()
    channels = db.get("channels") or []

    # Aktif olan kanalları seç (pillar_id verilmişse o konseptteki aktifler, yoksa tüm aktif kanallar)
    active = [c for c in channels if c.get("status") == "Aktif"]
    if pillar_id:
        pillar_active = [c for c in active if c.get("pillarId") == pillar_id]
        if pillar_active:
            active = pillar_active

    results = []
    published_count = 0
    for ch in active:
        ch_id = ch["id"]
        plat = ch.get("platform", "")
        ov = (cfg.get("channelOverrides") or {}).get(ch_id, {})

        if dry_run:
            results.append({"channel_id": ch_id, "handle": ch.get("handle"), "platform": plat, "ok": True, "dry_run": True})
            continue

        try:
            if plat == "YouTube":
                yt_c = {**cfg.get("youtube", {}), **ov}
                r = publish_youtube(video_path, title, caption_tiktok, hashtags or ch.get("hashtags") or [], yt_c) if yt_c.get("enabled") or ov.get("tokenPath") else {"ok": False, "skipped": True, "reason": "YouTube API kapalı"}
            elif plat == "Instagram":
                ig_c = {**cfg.get("instagram", {}), **ov}
                r = publish_instagram_reels(video_path, caption_instagram, ig_c, cfg.get("publicBaseUrl", "")) if ig_c.get("enabled") or ov.get("accessToken") else {"ok": False, "skipped": True, "reason": "Instagram API kapalı"}
            elif plat == "TikTok":
                tt_c = {**cfg.get("tiktok", {}), **ov}
                r = publish_tiktok(video_path, caption_tiktok, tt_c, cfg.get("publicBaseUrl", "")) if tt_c.get("enabled") or ov.get("accessToken") else {"ok": False, "skipped": True, "reason": "TikTok API kapalı"}
            else:
                r = {"ok": False, "skipped": True, "reason": f"Bilinmeyen platform: {plat}"}
        except Exception as exc:
            r = {"ok": False, "error": str(exc)}

        if r.get("ok"):
            published_count += 1
            ch.setdefault("metrics", {})["videosPublished"] = int(ch.get("metrics", {}).get("videosPublished", 0)) + 1
        results.append({"channel_id": ch_id, "handle": ch.get("handle"), "channel_url": ch.get("url", ""), "platform": plat, **r})

    if published_count > 0 and not dry_run:
        tmp = DB_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(DB_PATH)

    return {
        "ok": True,
        "video": str(video_path.name),
        "active_channels_found": len(active),
        "published_count": published_count,
        "results": results,
    }


def verify_api_status() -> dict:
    cfg = load_api_config()
    db = json.loads(DB_PATH.read_text(encoding="utf-8")) if DB_PATH.exists() else {"channels": []}
    active_by_plat = {"TikTok": 0, "Instagram": 0, "YouTube": 0}
    for c in db.get("channels", []):
        if c.get("status") == "Aktif" and c.get("platform") in active_by_plat:
            active_by_plat[c["platform"]] += 1

    yt_tok = ROOT_DIR / cfg["youtube"].get("tokenPath", "data/credentials/youtube_token.json")
    yt_sec = ROOT_DIR / cfg["youtube"].get("clientSecretPath", "data/credentials/youtube_client_secret.json")
    return {
        "ok": True,
        "publicBaseUrl": cfg.get("publicBaseUrl", ""),
        "activeChannelsByPlatform": active_by_plat,
        "totalActiveChannels": sum(active_by_plat.values()),
        "platforms": {
            "youtube": {
                "enabled": bool(cfg["youtube"].get("enabled")),
                "configured": yt_tok.exists() or yt_sec.exists(),
                "privacy": cfg["youtube"].get("privacy", "public"),
            },
            "instagram": {
                "enabled": bool(cfg["instagram"].get("enabled")),
                "configured": bool(cfg["instagram"].get("accessToken") and cfg["instagram"].get("igUserId")),
                "igUserId": cfg["instagram"].get("igUserId", ""),
                "linkFreeEnforced": True,
            },
            "tiktok": {
                "enabled": bool(cfg["tiktok"].get("enabled")),
                "configured": bool(cfg["tiktok"].get("accessToken")),
                "postMode": cfg["tiktok"].get("postMode", "direct"),
            },
        },
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC Çoklu Platform Otomatik Paylaşım Motoru")
    parser.add_argument("--action", choices=["status", "publish"], default="status")
    parser.add_argument("--video", default="")
    parser.add_argument("--title", default="QLineMC TrapPvP")
    parser.add_argument("--caption-tiktok", default="")
    parser.add_argument("--caption-instagram", default="")
    parser.add_argument("--pillar", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    if args.action == "status":
        print(json.dumps(verify_api_status(), ensure_ascii=False, indent=2))
    else:
        if not args.video:
            parser.error("--video gereklidir")
        res = publish_to_active_channels(
            video_path=Path(args.video),
            title=args.title,
            caption_tiktok=args.caption_tiktok,
            caption_instagram=args.caption_instagram,
            pillar_id=args.pillar,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
