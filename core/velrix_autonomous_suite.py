from __future__ import annotations
import argparse, json, os, random, sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .config import TZ_TR
from .memory_store import ApexMemory

# Mevcut yayinlayici modulleri (varsa)
try:
    from .linkedin import LinkedInPublisher
except Exception:
    LinkedInPublisher = None

try:
    from .tiktok import TikTokPublisher
except Exception:
    TikTokPublisher = None

try:
    import requests
except Exception:
    requests = None

def _now() -> datetime:
    return datetime.now(TZ_TR)

def _gap_ok(last_iso: str | None, min_gap_min: int) -> bool:
    if not last_iso:
        return True
    try:
        last_dt = datetime.fromisoformat(last_iso)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=TZ_TR)
        # Insan gibi rastgele sapma (+0..18 dk)
        jitter = random.Random(last_iso).randint(0, 18)
        return (_now() - last_dt) >= timedelta(minutes=min_gap_min + jitter)
    except Exception:
        return True

def _find_next_remotion_item(published_keys: set[str]) -> tuple[Path, dict[str, Any], str] | None:
    out_root = Path("velrix-remotion") / "out"
    if not out_root.exists():
        return None
    # En guncel gunden baslayarak queue.json ara
    day_dirs = sorted([d for d in out_root.iterdir() if d.is_dir() and (d / "queue.json").exists()], reverse=True)
    for d in day_dirs:
        q_path = d / "queue.json"
        try:
            items = json.loads(q_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in items:
            key = f"{d.name}_{item.get('time','')}_{item.get('file','')}"
            if key in published_keys:
                continue
            file_rel = str(item.get("file", "")).replace("\\", "/")
            # Dosya yolu hem 'out/...' hem 'velrix-remotion/out/...' olarak gelebilir
            candidates = [Path(file_rel), Path("velrix-remotion") / file_rel, d / Path(file_rel).name]
            media_path = next((c for c in candidates if c.exists()), None)
            if media_path:
                return media_path, item, key
    return None

def _upload_catbox(file_path: Path) -> str:
    assert requests is not None
    with open(file_path, "rb") as f:
        r = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": f},
            timeout=90,
        )
    r.raise_for_status()
    return r.text.strip()

def _publish_ig(media_path: Path, item: dict[str, Any]) -> str | None:
    ig_id = os.getenv("IG_BUSINESS_ID", "").strip() or os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("META_ACCESS_TOKEN", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    version = os.getenv("META_GRAPH_VERSION", "v21.0").strip()
    if not (ig_id and token and requests):
        return None
    public_url = _upload_catbox(media_path)
    api = f"https://graph.facebook.com/{version}/{ig_id}"
    itype = item.get("type", "post")
    caption = item.get("caption", "")
    payload: dict[str, Any] = {"access_token": token}
    if itype == "video":
        payload.update({"media_type": "REELS", "video_url": public_url, "caption": caption})
    elif itype == "story":
        payload.update({"media_type": "STORIES", "image_url": public_url})
    else:
        payload.update({"image_url": public_url, "caption": caption})
    r1 = requests.post(f"{api}/media", data=payload, timeout=60)
    r1.raise_for_status()
    cid = r1.json()["id"]
    import time
    time.sleep(8 if itype == "video" else 3)
    r2 = requests.post(f"{api}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    r2.raise_for_status()
    return str(r2.json().get("id"))

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    mem = ApexMemory()
    data = mem.data if hasattr(mem, "data") else {}
    published_keys: set[str] = set(data.get("remotion_published_keys", []))
    min_gap = int(os.getenv("MIN_PUBLISH_GAP_MINUTES", "150"))

    result: dict[str, Any] = {"at": _now().isoformat(), "mode": "dry_run" if args.dry_run else "publish", "status": "idle"}

    if not _gap_ok(data.get("last_publish_at"), min_gap):
        result["status"] = "waiting_gap"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    nxt = _find_next_remotion_item(published_keys)
    if not nxt:
        # Kalitesiz/otomatik uretim KAPALI: Remotion icerigi yoksa bekle.
        result["status"] = "no_remotion_content"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    media_path, item, key = nxt
    result.update({"item": str(media_path), "type": item.get("type"), "platforms": {}})

    if args.dry_run or not args.publish:
        result["status"] = "dry_run_ready"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    # Instagram (Story / Post / Reels)
    try:
        ig_res = _publish_ig(media_path, item)
        result["platforms"]["instagram"] = ig_res or "skipped_missing_token"
    except Exception as e:
        result["platforms"]["instagram"] = f"error: {e}"

    # TikTok (sadece video)
    if item.get("type") == "video" and TikTokPublisher and os.getenv("TIKTOK_ACCESS_TOKEN", "").strip():
        try:
            tt = TikTokPublisher()
            result["platforms"]["tiktok"] = str(tt.publish_video(str(media_path), item.get("caption", "")))
        except Exception as e:
            result["platforms"]["tiktok"] = f"error: {e}"

    # LinkedIn (post / video)
    if item.get("type") in ("post", "video") and LinkedInPublisher and os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip():
        try:
            li = LinkedInPublisher()
            result["platforms"]["linkedin"] = str(li.publish_post(item.get("caption", ""), str(media_path)))
        except Exception as e:
            result["platforms"]["linkedin"] = f"error: {e}"

    published_keys.add(key)
    data["remotion_published_keys"] = sorted(published_keys)
    data["last_publish_at"] = _now().isoformat()
    if hasattr(mem, "save"):
        mem.save()

    result["status"] = "published"
    print(json.dumps(result, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
