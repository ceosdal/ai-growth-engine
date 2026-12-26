from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

INBOX_DIR = Path("content_inbox")
PUBLISHED_DIR = INBOX_DIR / "published"
TR_TZ = timezone(timedelta(hours=3))

MEDIA_EXTS = {".mp4", ".mov", ".png", ".jpg", ".jpeg"}


def _clean_title_from_filename(name: str) -> str:
    stem = Path(name).stem
    for prefix in ("video_", "post_", "reel_", "short_"):
        if prefix in stem:
            stem = stem.split(prefix, 1)[-1]
    parts = [p for p in stem.replace("-", "_").split("_") if p and not p.isdigit()]
    return " ".join(parts).strip().capitalize() or "Velrix AI Otomasyon"


def _build_viral_caption(title: str, kind: str) -> tuple[str, list[str]]:
    base_tags = [
        "#velrixai",
        "#yapayzeka",
        "#otomasyon",
        "#isdunyasimemes",
        "#excel",
        "#fabrika",
        "#kurumsalhayat",
        "#kesfet",
    ]
    if kind == "video":
        caption = (
            f"{title} 😅\n\n"
            "2026'da hâlâ aynı döngüdeysen bu videoyu ofisteki tek mantıklı arkadaşına gönder.\n"
            "Biz bunları tek akışta otomatikleştiriyoruz.\n\n"
            "Sizde de böyleyse yoruma 'EXCEL' yaz, örnek akışı DM'den atalım."
        )
    else:
        caption = (
            f"{title} — 2026'da hâlâ böyle mi ilerliyoruz?\n\n"
            "Sorun ekipte değil; manuel onay ve dağınık dosyalarda.\n"
            "Kaydet, pazartesi toplantısında masaya koyarsın.\n\n"
            "Yoruma 'ANALİZ' yaz, hangi süreçleriniz otomatikleşir bakalım."
        )
    return caption, base_tags


def list_pending_inbox_files() -> list[Path]:
    if not INBOX_DIR.exists():
        return []
    files = [
        p for p in sorted(INBOX_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS
    ]
    return files


def scan_and_report_inbox() -> dict[str, Any]:
    pending = list_pending_inbox_files()
    items = []
    for p in pending:
        kind = "video" if p.suffix.lower() in {".mp4", ".mov"} else "image"
        title = _clean_title_from_filename(p.name)
        caption, tags = _build_viral_caption(title, kind)
        items.append(
            {
                "file": str(p),
                "kind": kind,
                "title": title,
                "caption": caption,
                "hashtags": tags,
                "detected_at": datetime.now(TR_TZ).isoformat(),
            }
        )
    return {"count": len(items), "items": items}


def mark_as_published(path: Path) -> Path:
    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    target = PUBLISHED_DIR / f"{datetime.now(TR_TZ).strftime('%Y%m%d_%H%M%S')}_{path.name}"
    shutil.move(str(path), str(target))
    return target
