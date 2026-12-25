#!/usr/bin/env python3
"""
QLineMC Resmi YouTube Data API v3 Shorts Yükleyici.
Kullanım:
  1. Google Cloud Console'dan YouTube Data API v3 OAuth client_secrets.json indirip
     data/credentials/youtube_client_secrets.json konumuna koyun.
  2. Komutla belirli bir YouTube kanalına Shorts yükleyin:
     python youtube_uploader.py --channel ch-main-yt --video outputs/video.mp4 --title "Başlık #shorts"
"""

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CRED_DIR = ROOT_DIR / "data" / "credentials"
CLIENT_SECRETS = CRED_DIR / "youtube_client_secrets.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def upload_short(channel_id: str, video_path: Path, title: str, description: str, tags: list[str], privacy: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    CRED_DIR.mkdir(parents=True, exist_ok=True)
    if not CLIENT_SECRETS.exists():
        raise FileNotFoundError(
            f"OAuth istemci dosyası bulunamadı: {CLIENT_SECRETS}\n"
            "Google Cloud Console > APIs & Services > Credentials üzerinden Desktop OAuth JSON indirip bu konuma koyun."
        )

    token_path = CRED_DIR / f"token_{channel_id}.json"
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
            "categoryId": "20",  # Gaming
            "defaultLanguage": "tr",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"Yükleniyor: %{int(status.progress() * 100)}", flush=True)
    return {
        "video_id": resp.get("id"),
        "url": f"https://www.youtube.com/shorts/{resp.get('id')}",
        "privacy": privacy,
        "channel_id": channel_id,
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC YouTube Shorts Resmi API Yükleyici")
    parser.add_argument("--channel", required=True, help="Kanal ID (örn. ch-main-yt)")
    parser.add_argument("--video", required=True, help="Yüklenecek MP4 yolu")
    parser.add_argument("--title", required=True, help="Video başlığı")
    parser.add_argument("--description", default="🎮 IP: play.qlinemc.net\n#minecraft #qlinemc #shorts")
    parser.add_argument("--tags", default="minecraft,qlinemc,minecrafttürkiye,shorts")
    parser.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    args = parser.parse_args()

    res = upload_short(
        channel_id=args.channel,
        video_path=Path(args.video),
        title=args.title,
        description=args.description,
        tags=[t.strip() for t in args.tags.split(",") if t.strip()],
        privacy=args.privacy,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
