from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

INBOX_DIR = Path("content_inbox")
PUBLISHED_DIR = INBOX_DIR / "published"
STATE_FILE = INBOX_DIR / "publish_log.json"
TR_TZ = timezone(timedelta(hours=3))

MEDIA_EXTS = {".mp4", ".mov", ".png", ".jpg", ".jpeg"}

# Turkiye'de en aktif 4 insan slotu (saat, dakika) - tum platformlar ayni slotta paylasilir
PRIME_SLOTS_TR = [(9, 30), (13, 0), (18, 30), (21, 15)]
MIN_GAP_MINUTES = 150


def _load_log() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"last_published_at": None, "history": [], "published_hashes": []}


def _save_log(data: dict[str, Any]) -> None:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_already_published(path: Path) -> bool:
    if not path.exists():
        return True
    log = _load_log()
    hashes = set(log.get("published_hashes") or [])
    if file_sha256(path) in hashes:
        return True
    if (PUBLISHED_DIR / path.name).exists():
        return True
    return False


def can_publish_now(now_tr: datetime | None = None, force: bool = False) -> tuple[bool, str]:
    if force:
        return True, "forced"
    now = now_tr or datetime.now(TR_TZ)
    log = _load_log()

    last_iso = log.get("last_published_at")
    if last_iso:
        try:
            last_dt = datetime.fromisoformat(last_iso)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=TR_TZ)
            diff_min = (now - last_dt).total_seconds() / 60.0
            if diff_min < MIN_GAP_MINUTES:
                return False, f"Son paylasimdan {int(diff_min)} dk gecti (min {MIN_GAP_MINUTES} dk)."
        except Exception:
            pass

    for hh, mm in PRIME_SLOTS_TR:
        slot_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if abs((now - slot_dt).total_seconds()) <= 35 * 60:
            return True, f"Aktif slot {hh:02d}:{mm:02d} TR"

    return False, f"Su an ({now.strftime('%H:%M')} TR) aktif paylasim slotu disinda."


def _clean_title_from_filename(name: str) -> str:
    stem = Path(name).stem
    for prefix in ("video_", "post_", "reel_", "short_"):
        if prefix in stem:
            stem = stem.split(prefix, 1)[-1]
    parts = [p for p in stem.replace("-", "_").split("_") if p and not p.isdigit()]
    return " ".join(parts).strip().capitalize() or "Velrix AI Otomasyon"


def build_platform_caption(title: str, kind: str, platform: str) -> tuple[str, list[str]]:
    """Her platformun algoritmasina ozel kesfet caption ve hashtag uretir."""
    p = platform.lower()

    if p == "tiktok":
        tags = ["#kesfet", "#fyp", "#turkiye", "#isdunyasimemes", "#ofis", "#yapayzeka", "#velrixai"]
        caption = (
            f"{title} 😂\n"
            "Bunu ofisteki o tek mantıklı arkadaşına etiketle 👇\n"
            "Biz bu kaosu yapay zekayla 10 saniyede çözüyoruz."
        )
    elif p == "youtube":
        tags = ["#shorts", "#yapayzeka", "#otomasyon", "#isdunyasi", "#turkiye", "#velrixai"]
        caption = (
            f"{title} | 2026'da Hâlâ Manuel mi?\n\n"
            "Ofislerde ve fabrikalarda her gün yaşanan o klasik sahne. "
            "Süreçlerini tek akışta otomatikleştirmek için yorumlara 'ANALİZ' yaz."
        )
    elif p == "linkedin":
        tags = ["#yapayzeka", "#otomasyon", "#dijitaldonusum", "#sanayi", "#verimlilik", "#velrixai"]
        caption = (
            f"{title}\n\n"
            "Birçok işletmede sorun ekip değil; manuel onay zincirleri ve dağınık dosyalar.\n"
            "Sizde de aynı darboğazlar yaşanıyorsa yorumlarda paylaşın, hangi adımların otomatikleşebileceğini konuşalım."
        )
    elif p == "facebook":
        tags = ["#yapayzeka", "#otomasyon", "#isdunyasi", "#kesfet", "#velrixai"]
        caption = (
            f"{title} 😅\n\n"
            "Sizin iş yerinde de böyle oluyor mu? Yorumlara yazın, bakalım en çok kimde aynı kriz var!"
        )
    else:  # instagram
        tags = ["#velrixai", "#yapayzeka", "#otomasyon", "#isdunyasimemes", "#kurumsalhayat", "#excel", "#fabrika", "#kesfet"]
        if kind == "video":
            caption = (
                f"{title} 😅\n\n"
                "2026'da hâlâ aynı döngüdeysen bu Reels'i ofisteki arkadaşına DM'den at.\n"
                "Kaydetmeyi unutma, yoruma 'EXCEL' yaz örnek akışı gönderelim."
            )
        else:
            caption = (
                f"{title} — 2026'da hâlâ böyle mi ilerliyoruz?\n\n"
                "Kaydet, pazartesi toplantısında masaya koyarsın.\n"
                "Yoruma 'ANALİZ' yaz, hangi süreçleriniz otomatikleşir bakalım."
            )

    return caption, tags


def list_pending_inbox_files() -> list[Path]:
    if not INBOX_DIR.exists():
        return []
    return [
        p for p in sorted(INBOX_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS and not is_already_published(p)
    ]


def scan_and_report_inbox(single_item_only: bool = True) -> dict[str, Any]:
    pending = list_pending_inbox_files()
    if single_item_only and pending:
        pending = pending[:1]
    items = []
    for p in pending:
        kind = "video" if p.suffix.lower() in {".mp4", ".mov"} else "image"
        title = _clean_title_from_filename(p.name)
        caption, tags = build_platform_caption(title, kind, "instagram")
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
    now = datetime.now(TR_TZ)
    target = PUBLISHED_DIR / f"{now.strftime('%Y%m%d_%H%M%S')}_{path.name}"
    shutil.move(str(path), str(target))

    log = _load_log()
    digest = file_sha256(target)
    hashes = list(dict.fromkeys((log.get("published_hashes") or []) + [digest]))
    log["published_hashes"] = hashes
    log["last_published_at"] = now.isoformat()
    log["history"] = (log.get("history") or [])[-199:] + [
        {"file": path.name, "sha256": digest, "published_at": now.isoformat()}
    ]
    _save_log(log)
    return target
