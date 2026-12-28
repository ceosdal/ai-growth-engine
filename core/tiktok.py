from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


class TikTokPublisher:
    name = "tiktok"

    def __init__(self) -> None:
        self.client_key = _env("TIKTOK_CLIENT_KEY")
        self.client_secret = _env("TIKTOK_CLIENT_SECRET")
        self.refresh_token = _env("TIKTOK_REFRESH_TOKEN")
        self.access_token = _env("TIKTOK_ACCESS_TOKEN")
        self.privacy = _env("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE") or "PUBLIC_TO_EVERYONE"
        self.base = "https://open.tiktokapis.com"

    def _refresh(self) -> None:
        if not (self.client_key and self.client_secret and self.refresh_token):
            raise RuntimeError("TikTok refresh bilgileri eksik.")
        r = requests.post(
            f"{self.base}/v2/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=45,
        )
        if not r.ok:
            raise RuntimeError(f"TikTok token yenileme hatasi ({r.status_code}): {r.text[:260]}")
        d = r.json()
        if not d.get("access_token"):
            raise RuntimeError(f"TikTok token yaniti bos: {r.text[:260]}")
        self.access_token = str(d["access_token"]).strip()
        if d.get("refresh_token"):
            self.refresh_token = str(d["refresh_token"]).strip()

    def _headers(self) -> dict[str, str]:
        if not self.access_token:
            self._refresh()
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        file_size = video_path.stat().st_size
        full_title = f"{caption} {' '.join(hashtags[:5])}".strip()[:150] or title[:150]
        payload: dict[str, Any] = {
            "post_info": {
                "title": full_title,
                "privacy_level": self.privacy,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": file_size,
                "chunk_size": file_size,
                "total_chunk_count": 1,
            },
        }
        init_r = requests.post(f"{self.base}/v2/post/publish/video/init/", headers=self._headers(), json=payload, timeout=60)
        if init_r.status_code == 401 and self.refresh_token:
            self._refresh()
            init_r = requests.post(f"{self.base}/v2/post/publish/video/init/", headers=self._headers(), json=payload, timeout=60)
        if not init_r.ok:
            raise RuntimeError(f"TikTok init hatasi ({init_r.status_code}): {init_r.text[:260]}")
        data = (init_r.json().get("data") or {})
        upload_url = data.get("upload_url")
        publish_id = data.get("publish_id")
        if not upload_url or not publish_id:
            raise RuntimeError(f"TikTok upload_url alinamadi: {init_r.text[:260]}")

        put_r = requests.put(
            upload_url,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(file_size),
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
            },
            data=video_path.read_bytes(),
            timeout=240,
        )
        if put_r.status_code not in {200, 201}:
            raise RuntimeError(f"TikTok PUT hatasi ({put_r.status_code}): {put_r.text[:240]}")
        return str(publish_id)