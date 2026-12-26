from __future__ import annotations

from pathlib import Path
from typing import Any

import requests


def _safe_json(resp: requests.Response) -> dict[str, Any]:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def _env(name: str, default: str = "") -> str:
    import os

    return (os.getenv(name, default) or "").strip()


def apply_tiktok_patch() -> None:
    """Patch TikTok publishing to prefer direct public posting when the account/app allows it."""
    try:
        from core.publishers import TikTokPublisher, _join_text
    except Exception:
        return

    if getattr(TikTokPublisher, "_velrix_tiktok_patch_applied", False):
        return

    def _creator_info(self) -> dict[str, Any]:
        resp = requests.post(
            f"{self.BASE_URL}/post/publish/creator_info/query/",
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            timeout=30,
        )
        payload = _safe_json(resp)
        if not resp.ok:
            raise RuntimeError(f"TikTok creator info hatası ({resp.status_code}): {str(payload)[:300] or resp.text[:300]}")
        if payload.get("error", {}).get("code") not in (None, "ok", "OK"):
            raise RuntimeError(f"TikTok creator info reddedildi: {payload.get('error', {})}")
        return payload.get("data") or {}

    def _preferred_privacy_level(self) -> str:
        requested = _env("TIKTOK_PRIVACY_LEVEL", "PUBLIC_TO_EVERYONE") or "PUBLIC_TO_EVERYONE"
        try:
            info = _creator_info(self)
            options = [str(x) for x in (info.get("privacy_level_options") or []) if str(x).strip()]
            if requested in options:
                return requested
            if "PUBLIC_TO_EVERYONE" in options:
                return "PUBLIC_TO_EVERYONE"
            if options:
                return options[0]
        except Exception:
            pass
        return requested

    def _direct_publish_video(self, video_path, title="", caption="", hashtags=None, **kwargs):
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video dosyası bulunamadı: {video_path}")
        video_size = video_path.stat().st_size
        if video_size <= 0:
            raise RuntimeError(f"Video dosyası boş: {video_path}")

        creator = {}
        try:
            creator = _creator_info(self)
        except Exception:
            creator = {}

        privacy_level = _preferred_privacy_level(self)
        if creator.get("privacy_level_options") and privacy_level not in creator.get("privacy_level_options", []):
            privacy_level = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in creator.get("privacy_level_options", []) else creator["privacy_level_options"][0]

        tags = " ".join(f"#{str(t).lstrip('#')}" for t in (hashtags or []))
        full_caption = _join_text(title, caption, tags)

        init_body = {
            "post_info": {
                "title": full_caption[:2200],
                "privacy_level": privacy_level,
                "disable_duet": bool(creator.get("duet_disabled", False)),
                "disable_comment": bool(creator.get("comment_disabled", False)),
                "disable_stitch": bool(creator.get("stitch_disabled", False)),
                "brand_content_toggle": False,
                "brand_organic_toggle": True,
                "is_aigc": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": video_size,
                "chunk_size": video_size,
                "total_chunk_count": 1,
            },
        }

        init_resp = requests.post(
            f"{self.BASE_URL}/post/publish/video/init/",
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json=init_body,
            timeout=30,
        )
        init_payload = _safe_json(init_resp)
        if not init_resp.ok:
            raise RuntimeError(f"TikTok direct-post init hatası ({init_resp.status_code}): {str(init_payload)[:300] or init_resp.text[:300]}")
        if init_payload.get("error", {}).get("code") not in (None, "ok", "OK"):
            raise RuntimeError(f"TikTok direct-post init reddedildi: {init_payload.get('error', {})}")

        data = init_payload.get("data") or {}
        upload_url = data.get("upload_url")
        publish_id = data.get("publish_id")
        if not upload_url or not publish_id:
            raise RuntimeError(f"TikTok init cevabı eksik: {init_payload}")

        with open(video_path, "rb") as f:
            video_bytes = f.read()

        upload_resp = requests.put(
            upload_url,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(video_size),
                "Content-Range": f"bytes 0-{video_size - 1}/{video_size}",
            },
            data=video_bytes,
            timeout=120,
        )
        if not upload_resp.ok:
            raise RuntimeError(f"TikTok video yükleme hatası ({upload_resp.status_code}): {upload_resp.text[:300]}")

        return {
            "status": "uploaded",
            "publish_id": publish_id,
            "mode": "direct_post",
            "privacy_level": privacy_level,
        }

    TikTokPublisher._velrix_tiktok_patch_applied = True
    TikTokPublisher._creator_info = _creator_info  # type: ignore[attr-defined]
    TikTokPublisher._preferred_privacy_level = _preferred_privacy_level  # type: ignore[attr-defined]
    TikTokPublisher.publish_video = _direct_publish_video  # type: ignore[assignment]
