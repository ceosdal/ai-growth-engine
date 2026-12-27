from __future__ import annotations
import re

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


EARLY_WINDOW_MINUTES = 20
QUIET_START_HM = (23, 50)


def _active_slot_info(now: datetime) -> tuple[str, datetime] | None:
    if (now.hour, now.minute) >= QUIET_START_HM:
        return None
    active: tuple[str, datetime] | None = None
    for hh, mm in PRIME_SLOTS_TR:
        slot_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if now >= slot_dt - timedelta(minutes=EARLY_WINDOW_MINUTES):
            active = (f"{now.strftime('%Y-%m-%d')}_{hh:02d}{mm:02d}", slot_dt)
    return active


def can_publish_now(now_tr: datetime | None = None, force: bool = False) -> tuple[bool, str]:
    if force:
        return True, "forced"
    now = now_tr or datetime.now(TR_TZ)
    slot_info = _active_slot_info(now)
    if slot_info is None:
        return False, f"Su an ({now.strftime('%H:%M')} TR) yayin saatleri disinda (09:10-23:50 TR)."

    slot_key, slot_dt = slot_info
    log = _load_log()

    last_dt = None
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
            last_dt = None

    if log.get("last_slot") == slot_key:
        return False, f"{slot_dt.strftime('%H:%M')} TR slotu zaten kullanildi."
    if last_dt is not None and last_dt >= slot_dt - timedelta(minutes=EARLY_WINDOW_MINUTES):
        return False, f"{slot_dt.strftime('%H:%M')} TR slotu icin paylasim zaten yapildi."

    delay_min = int((now - slot_dt).total_seconds() // 60)
    if delay_min > 35:
        return True, f"Telafi slot {slot_dt.strftime('%H:%M')} TR ({delay_min} dk gecikme)"
    return True, f"Aktif slot {slot_dt.strftime('%H:%M')} TR"


def _clean_title_from_filename(name: str) -> str:
    stem = Path(name).stem
    for prefix in ("video_", "post_", "reel_", "short_"):
        if prefix in stem:
            stem = stem.split(prefix, 1)[-1]
    parts = [p for p in stem.replace("-", "_").split("_") if p and not p.isdigit()]
    return " ".join(parts).strip().capitalize() or "Velrix AI Otomasyon"


def build_platform_caption(title: str, kind: str, platform: str) -> tuple[str, list[str]]:
    """Her platformun algoritmasina ozel, dosya konusuna duyarli kesfet caption ve hashtag uretir."""
    p = platform.lower()
    clean_title = re.sub(r"_[0-9a-f]{6,}$", "", title.strip(), flags=re.IGNORECASE)
    clean_title = clean_title.replace("…", "").replace("_", " ").strip()
    t_low = clean_title.lower()

    if "eski" in t_low and "çalışan" in t_low:
        hook = "Eski çalışanın bilgisayarında kalan o tek kritik dosya…"
        cta_word = "DEVİR"
        ig_extra = "İşten ayrılma sürecinde hafıza kaybı yaşamamak için kaydet."
    elif "tedarikçi" in t_low or "teklif" in t_low:
        hook = "5 farklı tedarikçi teklifini hâlâ tek tek Excel'de mi karşılaştırıyorsun?"
        cta_word = "TEKLİF"
        ig_extra = "Satın alma ve onay ekibindeki arkadaşına DM'den gönder."
    elif "toplantı" in t_low or "özet" in t_low:
        hook = "1 saatlik toplantı bitti… Kim neyi yapacak yine belli değil."
        cta_word = "ÖZET"
        ig_extra = "Pazartesi toplantısından önce bu Reels'i kaydet."
    else:
        hook = clean_title
        cta_word = "ANALİZ"
        ig_extra = "Kaydet, ekibinle paylaş."

    if p == "tiktok":
        tags = ["#kesfet", "#fyp", "#turkiye", "#isdunyasimemes", "#ofis", "#yapayzeka", "#velrixai"]
        caption = f"{hook} 😂\nBunu ofiste bu derdi yaşayan arkadaşına etiketle 👇\nBiz bu kaosu yapay zekayla 10 saniyede çözüyoruz. Yorumlara '{cta_word}' yaz."
    elif p == "youtube":
        tags = ["#shorts", "#yapayzeka", "#otomasyon", "#isdunyasi", "#turkiye", "#velrixai"]
        caption = f"{hook} | 2026'da Hâlâ Manuel mi?\n\nOfislerde ve fabrikalarda her gün yaşanan o klasik sahne. Otomasyon akışını görmek için yorumlara '{cta_word}' yaz."
    elif p == "linkedin":
        tags = ["#yapayzeka", "#otomasyon", "#dijitaldonusum", "#sanayi", "#verimlilik", "#velrixai"]
        caption = f"{hook}\n\nBirçok işletmede sorun ekip değil; manuel onay zincirleri ve dağınık dosyalar.\nSizde de benzer darboğazlar varsa yorumlarda paylaşın, hangi adımların otomatikleşebileceğini konuşalım."
    elif p == "facebook":
        tags = ["#yapayzeka", "#otomasyon", "#isdunyasi", "#kesfet", "#velrixai"]
        caption = f"{hook} 😅\n\nSizin iş yerinde de böyle oluyor mu? Yorumlara yazın, bakalım en çok kimde aynı kriz var!"
    else:
        tags = ["#velrixai", "#yapayzeka", "#otomasyon", "#isdunyasimemes", "#kurumsalhayat", "#kesfet", "#verimlilik"]
        if kind == "video":
            caption = f"{hook} 😅\n\n{ig_extra}\nYoruma '{cta_word}' yaz, örnek otomasyon akışını DM'den atalım."
        else:
            caption = f"{hook} — 2026'da hâlâ böyle mi ilerliyoruz?\n\n{ig_extra}\nYoruma '{cta_word}' yaz, hangi süreçleriniz otomatikleşir bakalım."

    return caption, tags


def _current_slot_kind(now: datetime | None = None) -> str | None:
    """09:30 ve 18:30 TR -> image (post), 13:00 ve 21:15 TR -> video."""
    cur = now or datetime.now(TR_TZ)
    mins = cur.hour * 60 + cur.minute
    # Slot pencereleri (+/- 45 dk tolerans)
    image_slots = [9 * 60 + 30, 18 * 60 + 30]
    video_slots = [13 * 60 + 0, 21 * 60 + 15]
    for s in image_slots:
        if abs(mins - s) <= 45:
            return "image"
    for s in video_slots:
        if abs(mins - s) <= 45:
            return "video"
    return None


def list_pending_inbox_files(respect_slot: bool = True) -> list[Path]:
    if not INBOX_DIR.exists():
        return []
    files = [
        p for p in sorted(INBOX_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS and not is_already_published(p)
    ]
    if not respect_slot:
        return files
    slot_kind = _current_slot_kind()
    if slot_kind == "image":
        return [p for p in files if p.suffix.lower() not in {".mp4", ".mov"}]
    if slot_kind == "video":
        return [p for p in files if p.suffix.lower() in {".mp4", ".mov"}]
    return files


def scan_and_report_inbox(single_item_only: bool = True) -> dict[str, Any]:
    pending = list_pending_inbox_files()
    if single_item_only and pending:
        pending = pending[:1]
    items = []
    for p in pending:
        kind = "video" if p.suffix.lower() in {".mp4", ".mov"} else "image"
        CUSTOM_TITLES = {
            "74f69cd2": "Excel raporlar?n? saniyeler i?inde analiz eden yapay zek?",
            "0fa5094d": "Fabrika yat?r?m?nda h?l? WhatsApp'tan onay m? bekleniyor?",
            "df7c2db3": "Plaza toplant?lar?ndaki bitmeyen Excel krizi",
            "b7840ef3": "Fabrika s?re?lerinde manuel takibe son",
            "78a4c0d8": "T?m onay bildirimlerini tek ekrandan y?netin",
            "ddbb6731": "Kurumsal ekipler i?in otomasyon d?nemi",
        }
        title = next(
            (v for k, v in CUSTOM_TITLES.items() if k in p.name),
            _clean_title_from_filename(p.name),
        )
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
    stamp = now.strftime('%Y%m%d_%H%M%S')
    target = PUBLISHED_DIR / f"{stamp}_{path.name}"
    shutil.move(str(path), str(target))

    # Sidecar kapak, LinkedIn PDF ve meta dosyalarini da birlikte arsivle
    if ASSETS_SUBDIR.exists():
        pub_assets = PUBLISHED_DIR / "_assets"
        pub_assets.mkdir(parents=True, exist_ok=True)
        for side in ASSETS_SUBDIR.glob(f"{path.stem}.*"):
            try:
                shutil.move(str(side), str(pub_assets / f"{stamp}_{side.name}"))
            except Exception:
                pass

    log = _load_log()
    digest = file_sha256(target)
    hashes = list(dict.fromkeys((log.get("published_hashes") or []) + [digest]))
    log["published_hashes"] = hashes
    log["last_published_at"] = now.isoformat()
    slot_info = _active_slot_info(now)
    if slot_info is not None:
        log["last_slot"] = slot_info[0]
    slot_info = _active_slot_info(now)
    if slot_info is not None:
        log["last_slot"] = slot_info[0]
    log["history"] = (log.get("history") or [])[-199:] + [
        {"file": path.name, "sha256": digest, "published_at": now.isoformat()}
    ]
    _save_log(log)
    return target
