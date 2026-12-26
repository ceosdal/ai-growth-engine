from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


def _env_bool(name: str, default: bool = True) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _slugify(text: str, fallback: str = "thumb") -> str:
    cleaned = _clean(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned[:48] or fallback


def _theme_from_copy(title: str, caption: str) -> str:
    low = f"{title} {caption}".lower()
    if any(key in low for key in ("maliyet", "kayıp", "roi", "verim", "süre", "onay")):
        return "executive_emerald"
    if any(key in low for key in ("önce", "sonra", "karşı", "vs", "fark")):
        return "industrial_amber"
    if any(key in low for key in ("trend", "viral", "curiosity", "hook")):
        return "crimson_alert"
    return (os.getenv("VELRIX_VIDEO_THEME") or "").strip() or "cyber_slate"


def _build_thumbnail_assets(title: str, caption: str, theme: str, work_dir: Path) -> Path:
    from core.cover_art_patch import _build_cover_image, _build_thumbnail

    work_dir.mkdir(parents=True, exist_ok=True)
    stem = _slugify(title or caption)
    cover_path = work_dir / f"{stem}_cover.png"
    thumb_path = work_dir / f"{stem}_thumb.jpg"

    cover_title = _clean(title) or "VELRIX AI"
    cover_subtitle = _clean(caption) or "Süreci daha görünür hale getir"

    _build_cover_image(
        topic=cover_title,
        subtitle=cover_subtitle,
        theme_name=theme,
        output_path=cover_path,
        size=(1080, 1920),
    )
    _build_thumbnail(cover_path, thumb_path, size=(1280, 720))
    return thumb_path


def _upload_youtube_thumbnail(video_id: str, thumb_path: Path) -> bool:
    from core.cover_art_patch import _upload_youtube_thumbnail as _raw_upload

    return bool(_raw_upload(video_id, thumb_path))


def apply_youtube_thumbnail_patch() -> None:
    """Upload a high-quality thumbnail to YouTube right after the video is published."""
    try:
        from core.publishers import YouTubePublisher
    except Exception:
        return

    if getattr(YouTubePublisher, "_velrix_thumbnail_patch_applied", False):
        return

    original_publish_video = YouTubePublisher.publish_video

    def wrapped_publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        video_id = original_publish_video(self, video_path, title, caption, hashtags)

        if not _env_bool("VELRIX_ENABLE_THUMBNAIL_UPLOAD", True):
            return video_id

        try:
            theme = _theme_from_copy(title, caption)
            work_dir = Path("data") / "thumbnail_cache"
            thumb_path = _build_thumbnail_assets(title=title, caption=caption, theme=theme, work_dir=work_dir)
            ok = _upload_youtube_thumbnail(video_id, thumb_path)
            if ok:
                print(f"[YouTube] Thumbnail uploaded: {thumb_path}")
            else:
                print(f"[YouTube] Thumbnail upload failed silently: {thumb_path}")
        except Exception as exc:
            print(f"[YouTube] Thumbnail upload skipped: {exc}")

        return video_id

    YouTubePublisher.publish_video = wrapped_publish_video  # type: ignore[assignment]
    YouTubePublisher._velrix_thumbnail_patch_applied = True
