from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _env_bool(name: str, default: bool = True) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _safe_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_lines(text: str, max_chars: int) -> list[str]:
    words = _clean(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines[:4]


def _theme_colors(theme_name: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    theme = (theme_name or "cyber_slate").lower()
    if theme == "industrial_amber":
        return (16, 20, 24), (243, 157, 52), (242, 242, 242)
    if theme == "executive_emerald":
        return (10, 24, 24), (52, 188, 159), (243, 247, 246)
    if theme == "crimson_alert":
        return (24, 8, 10), (221, 65, 83), (250, 250, 250)
    return (15, 18, 24), (92, 165, 255), (243, 246, 250)


def _build_cover_image(topic: str, subtitle: str, theme_name: str, output_path: Path, *, size: tuple[int, int] = (1080, 1920)) -> Path:
    bg, accent, text_color = _theme_colors(theme_name)
    image = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(image)

    # simple premium gradient blocks
    draw.rounded_rectangle((54, 54, size[0] - 54, size[1] - 54), radius=48, outline=accent, width=6)
    draw.rounded_rectangle((70, 70, size[0] - 70, size[1] - 70), radius=42, outline=(255, 255, 255), width=1)

    # accent bar
    draw.rounded_rectangle((88, 130, 186, 160), radius=16, fill=accent)
    draw.text((92, 134), "VELRIX AI", font=_safe_font(26), fill=(255, 255, 255))

    main_font = _safe_font(78)
    sub_font = _safe_font(40)
    small_font = _safe_font(28)

    topic_lines = _wrap_lines(topic or "Operasyon kaybı", 16)
    subtitle_lines = _wrap_lines(subtitle or "Süreç görünür hale geliyor", 28)

    y = 360
    for line in topic_lines[:4]:
        draw.text((92, y), line.upper(), font=main_font, fill=text_color, stroke_width=3, stroke_fill=(0, 0, 0))
        y += 98

    y += 20
    for line in subtitle_lines[:3]:
        draw.text((94, y), line, font=sub_font, fill=accent, stroke_width=1, stroke_fill=(0, 0, 0))
        y += 58

    # footer CTA chip
    draw.rounded_rectangle((92, size[1] - 210, size[0] - 92, size[1] - 120), radius=28, fill=(255, 255, 255))
    draw.text((122, size[1] - 185), "Yoruma ANALİZ yaz", font=small_font, fill=(14, 18, 24))
    draw.text((122, size[1] - 153), "Kısa süreç analizi paylaşalım", font=_safe_font(22), fill=(64, 70, 80))

    # subtle spotlight
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((-180, -120, 760, 720), fill=(255, 255, 255, 28))
    overlay = overlay.filter(ImageFilter.GaussianBlur(20))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, quality=95)
    return output_path


def _build_thumbnail(source_cover: Path, thumb_path: Path, *, size: tuple[int, int] = (1280, 720)) -> Path:
    img = Image.open(source_cover).convert("RGB")
    img = img.resize(size)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(thumb_path, quality=95)
    return thumb_path


def _thumbnail_text(package: dict[str, Any], brand_memory: dict[str, Any]) -> tuple[str, str]:
    brand = _clean(brand_memory.get("brand_name") or "Velrix AI")
    title = _clean(package.get("cover", {}).get("title") or package.get("title") or package.get("topic") or brand)
    subtitle = _clean(package.get("cover", {}).get("subtitle") or package.get("caption") or package.get("text") or "")
    if not subtitle:
        subtitle = _clean(package.get("selected_hook_variant", {}).get("subtext") or "Süreç görünür hale geliyor")
    return title[:60], subtitle[:90]


def _upload_youtube_thumbnail(video_id: str, thumb_path: Path) -> bool:
    try:
        from core.publishers import YouTubePublisher
    except Exception:
        return False

    pub = YouTubePublisher()
    token = pub._token()
    resp = __import__("requests").post(
        "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
        params={"videoId": video_id},
        headers={"Authorization": f"Bearer {token}"},
        files={"media": open(thumb_path, "rb")},
        timeout=120,
    )
    return bool(resp.ok)


def apply_cover_art_patch() -> None:
    try:
        from core import content_factory as cf
        from core import main as main_mod
    except Exception:
        return

    if getattr(cf, "_velrix_cover_art_patch_applied", False):
        return

    original_enhance_video = cf.enhance_video_package
    original_publish_due_posts = getattr(main_mod, "publish_due_posts", None)

    def wrapped_enhance_video(package: dict[str, Any], *, platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
        out = original_enhance_video(package, platform=platform, brand_memory=brand_memory)
        title, subtitle = _thumbnail_text(out, brand_memory)
        cover = out.get("cover") or {}
        cover = deepcopy(cover)
        cover.setdefault("title", title)
        cover.setdefault("subtitle", subtitle)
        cover.setdefault("promise", _clean(out.get("caption") or out.get("text") or subtitle))
        cover.setdefault("style", "high-contrast clean")
        cover.setdefault("contrast", "dark premium palette")
        cover.setdefault("readability", "large captions")
        out["cover"] = cover
        out["thumbnail"] = {
            "title": title,
            "subtitle": subtitle,
            "enabled": True,
            "poster_ratio": "9:16",
            "thumbnail_ratio": "16:9",
        }
        return out

    def wrapped_publish_due_posts(brand: dict, publishers: dict) -> int:
        published_count = 0
        if original_publish_due_posts is None:
            return 0
        # run the original publisher pipeline first
        published_count = original_publish_due_posts(brand, publishers)
        return published_count

    cf.enhance_video_package = wrapped_enhance_video  # type: ignore[assignment]
    if original_publish_due_posts is not None:
        main_mod.publish_due_posts = wrapped_publish_due_posts  # type: ignore[assignment]
    cf._velrix_cover_art_patch_applied = True
