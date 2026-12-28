from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


class YouTubePublisher:
    name = "youtube"

    def __init__(self) -> None:
        self.client_id = _env("YOUTUBE_CLIENT_ID")
        self.client_secret = _env("YOUTUBE_CLIENT_SECRET")
        self.refresh_token = _env("YOUTUBE_REFRESH_TOKEN")
        self.privacy = _env("YOUTUBE_PRIVACY_STATUS", "public") or "public"
        self._access_token: str | None = None

    def _token(self) -> str:
        if self._access_token:
            return self._access_token
        r = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=30,
        )
        if not r.ok:
            raise RuntimeError(f"YouTube token hatasi ({r.status_code}): {r.text[:220]}")
        self._access_token = str(r.json()["access_token"])
        return self._access_token

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> tuple[str, str]:
        file_size = video_path.stat().st_size
        short_title = title.strip()[:85]
        if "#shorts" not in short_title.lower():
            short_title = f"{short_title} #Shorts"
        desc = f"{caption.strip()}\n\n{' '.join(hashtags)} #Shorts".strip()
        meta: dict[str, Any] = {
            "snippet": {
                "title": short_title[:98],
                "description": desc[:4800],
                "tags": [t.lstrip("#") for t in hashtags[:10]] + ["Shorts", "VelrixAI"],
                "categoryId": "28",
                "defaultLanguage": "tr",
            },
            "status": {"privacyStatus": self.privacy, "selfDeclaredMadeForKids": False},
        }
        tok = self._token()
        init_r = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {tok}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(file_size),
                "X-Upload-Content-Type": "video/mp4",
            },
            json=meta,
            timeout=45,
        )
        if not init_r.ok:
            raise RuntimeError(f"YouTube init hatasi ({init_r.status_code}): {init_r.text[:240]}")
        upload_url = init_r.headers.get("Location")
        if not upload_url:
            raise RuntimeError("YouTube resumable Location URL donmedi.")

        video_bytes = video_path.read_bytes()
        last_err = ""
        for attempt in range(3):
            up_r = requests.put(
                upload_url,
                headers={
                    "Authorization": f"Bearer {tok}",
                    "Content-Type": "video/mp4",
                    "Content-Length": str(file_size),
                    "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
                },
                data=video_bytes,
                timeout=240,
            )
            if up_r.ok:
                vid = str((up_r.json() or {}).get("id") or "")
                if vid:
                    return vid, f"https://youtube.com/shorts/{vid}"
            last_err = f"HTTP {up_r.status_code}: {up_r.text[:200]}"
            time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"YouTube upload hatasi: {last_err}")