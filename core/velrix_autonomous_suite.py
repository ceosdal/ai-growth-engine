from __future__ import annotations
import argparse, hashlib, inspect, json, os, random, sys, time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import TZ_TR
from .memory_store import ApexMemory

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

CTA_FOOTER = (
    "\n\n---\n"
    "Üretim ve operasyon süreçlerinizde manuel iş yükünü azaltmak için:\n"
    "Ücretsiz 15 dk analiz: https://velrix-ai.tech\n"
    "Veya DM'den 'ANALİZ' yazın.\n\n"
    "#yapayzeka #otomasyon #üretim #sanayi #verimlilik #velrixai"
)

def _now() -> datetime:
    return datetime.now(TZ_TR)

def _get_type_gaps() -> dict[str, int]:
    return {
        "story": int(os.getenv("STORY_GAP_MINUTES", "60")),
        "video": int(os.getenv("VIDEO_GAP_MINUTES", "180")),
        "post": int(os.getenv("POST_GAP_MINUTES", "240")),
    }

def _gap_ok(last_iso: str | None, min_gap_min: int) -> bool:
    if not last_iso:
        return True
    try:
        last_dt = datetime.fromisoformat(last_iso)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=TZ_TR)
        jitter = random.Random(last_iso).randint(0, 12)
        return (_now() - last_dt) >= timedelta(minutes=min_gap_min + jitter)
    except Exception:
        return True

def _build_caption(raw_caption: str, file_path: Path, item_type: str) -> str:
    if item_type == "story":
        return ""
    base = (raw_caption or "").strip()
    if not base:
        base = file_path.stem.replace("_", " ").replace("-", " ").title()
    if "velrix-ai.tech" not in base:
        base = f"{base}{CTA_FOOTER}"
    return base

def _find_next_remotion_item(
    published_keys: set[str],
    used_titles: set[str],
    allowed_types: set[str],
) -> tuple[Path, dict[str, Any], str, str] | None:
    out_root = Path("velrix-remotion") / "out"
    if not out_root.exists():
        return None
    day_dirs = sorted([d for d in out_root.iterdir() if d.is_dir() and (d / "queue.json").exists()], reverse=True)
    for d in day_dirs:
        try:
            items = json.loads((d / "queue.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in items:
            item_type = str(item.get("type", "post")).lower().strip()
            if item_type not in allowed_types:
                continue
            key = f"{d.name}_{item.get('time','')}_{item.get('file','')}"
            title_sig = Path(str(item.get("file", ""))).stem.lower().strip()
            if key in published_keys or (title_sig and title_sig in used_titles):
                continue
            file_rel = str(item.get("file", "")).replace("\\", "/")
            candidates = [Path(file_rel), Path("velrix-remotion") / file_rel, d / Path(file_rel).name]
            media_path = next((c for c in candidates if c.exists()), None)
            if media_path:
                return media_path, item, key, title_sig
    return None

def _upload_public_media(file_path: Path, item_type: str) -> str:
    assert requests is not None
    cloud_url = os.getenv("CLOUDINARY_URL", "").strip()
    if cloud_url.startswith("cloudinary://"):
        parsed = urlparse(cloud_url)
        api_key = parsed.username or ""
        api_secret = parsed.password or ""
        cloud_name = parsed.hostname or ""
        if api_key and api_secret and cloud_name:
            ts = int(time.time())
            sig = hashlib.sha1(f"timestamp={ts}{api_secret}".encode("utf-8")).hexdigest()
            res_type = "video" if item_type == "video" else "image"
            with open(file_path, "rb") as f:
                r = requests.post(
                    f"https://api.cloudinary.com/v1_1/{cloud_name}/{res_type}/upload",
                    data={"api_key": api_key, "timestamp": ts, "signature": sig},
                    files={"file": f},
                    timeout=120,
                )
            r.raise_for_status()
            return str(r.json()["secure_url"])

    # Fallback: tmpfiles.org
    with open(file_path, "rb") as f:
        r = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": f}, timeout=120)
    r.raise_for_status()
    url = str(r.json()["data"]["url"])
    return url.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)

def _wait_ig_container(base_url: str, cid: str, token: str, timeout_sec: int = 120) -> None:
    assert requests is not None
    deadline = time.time() + timeout_sec
    last_status = {}
    while time.time() < deadline:
        r = requests.get(
            f"{base_url}/{cid}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=30,
        )
        if r.ok:
            last_status = r.json()
            code = str(last_status.get("status_code", "")).upper()
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"IG media error: {last_status}")
        time.sleep(5)
    raise RuntimeError(f"IG media timeout ({timeout_sec}s): {last_status}")

def _publish_ig(media_path: Path, item_type: str, caption: str) -> str | None:
    ig_id = os.getenv("IG_BUSINESS_ID", "").strip() or os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("META_ACCESS_TOKEN", "").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    version = os.getenv("META_GRAPH_VERSION", "v21.0").strip()
    if not (ig_id and token and requests):
        return None
    public_url = _upload_public_media(media_path, item_type)
    base_url = f"https://graph.facebook.com/{version}"
    api = f"{base_url}/{ig_id}"
    payload: dict[str, Any] = {"access_token": token}
    if item_type == "video":
        payload.update({"media_type": "REELS", "video_url": public_url, "caption": caption})
    elif item_type == "story":
        payload.update({"media_type": "STORIES", "image_url": public_url})
    else:
        payload.update({"image_url": public_url, "caption": caption})

    r1 = requests.post(f"{api}/media", data=payload, timeout=60)
    if not r1.ok:
        raise RuntimeError(f"IG create failed ({r1.status_code}): {r1.text}")
    cid = r1.json()["id"]

    if item_type == "video":
        _wait_ig_container(base_url, cid, token, timeout_sec=120)
    else:
        time.sleep(4)

    r2 = requests.post(f"{api}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    if not r2.ok:
        raise RuntimeError(f"IG publish failed ({r2.status_code}): {r2.text}")
    return str(r2.json().get("id"))

def _publish_tiktok(media_path: Path, caption: str) -> str:
    tt = TikTokPublisher()
    title = (caption.splitlines()[0] if caption else media_path.stem)[:90]
    tags = ["#yapayzeka", "#otomasyon", "#üretim", "#sanayi", "#velrixai"]
    params = list(inspect.signature(tt.publish_video).parameters.values())
    if len(params) >= 4:
        return str(tt.publish_video(str(media_path), title, caption, tags))
    if len(params) == 3:
        return str(tt.publish_video(str(media_path), caption, tags))
    return str(tt.publish_video(str(media_path), caption))

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    mem = ApexMemory(Path("data/apex_memory.json"))
    data = mem.data if hasattr(mem, "data") else {}
    published_keys: set[str] = set(data.get("remotion_published_keys", []))
    used_titles: set[str] = set(data.get("remotion_used_titles", []))
    gaps = _get_type_gaps()

    ready_types = {
        t for t, gap_min in gaps.items()
        if _gap_ok(data.get(f"last_{t}_at"), gap_min)
    }

    result: dict[str, Any] = {
        "at": _now().isoformat(),
        "mode": "dry_run" if args.dry_run else "publish",
        "ready_types": sorted(ready_types),
        "status": "idle",
    }

    if not ready_types:
        result["status"] = "waiting_gap"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    nxt = _find_next_remotion_item(published_keys, used_titles, ready_types)
    if not nxt:
        if "video" in ready_types:
            from .remotion_auto_render import render_new_remotion_video
            gen = render_new_remotion_video(used_titles)
            if gen:
                g_path, g_item, g_sig = gen
                g_key = f"remotion_auto_{_now().strftime('%Y-%m-%d_%H%M')}_{g_path.name}"
                nxt = (g_path, g_item, g_key, g_sig)
                result["source"] = "remotion_cloud_render"

    if not nxt:
        result["status"] = "no_remotion_content"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    media_path, item, key, title_sig = nxt
    item_type = str(item.get("type", "post")).lower().strip()
    caption = _build_caption(str(item.get("caption", "")), media_path, item_type)
    result.update({"item": str(media_path), "type": item_type, "platforms": {}})

    if args.dry_run or not args.publish:
        result["status"] = "dry_run_ready"
        print(json.dumps(result, ensure_ascii=False))
        return 0

    try:
        ig_res = _publish_ig(media_path, item_type, caption)
        result["platforms"]["instagram"] = ig_res or "skipped_missing_token"
    except Exception as e:
        result["platforms"]["instagram"] = f"error: {e}"

    if item_type == "video" and TikTokPublisher and os.getenv("TIKTOK_ACCESS_TOKEN", "").strip():
        try:
            result["platforms"]["tiktok"] = _publish_tiktok(media_path, caption)
        except Exception as e:
            result["platforms"]["tiktok"] = f"error: {e}"

    if item_type in ("post", "video") and LinkedInPublisher and os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip():
        try:
            li = LinkedInPublisher()
            result["platforms"]["linkedin"] = str(li.publish_post(caption, str(media_path)))
        except Exception as e:
            result["platforms"]["linkedin"] = f"error: {e}"

    now_iso = _now().isoformat()
    published_keys.add(key)
    if title_sig:
        used_titles.add(title_sig)
    data["remotion_published_keys"] = sorted(published_keys)
    data["remotion_used_titles"] = sorted(used_titles)
    data[f"last_{item_type}_at"] = now_iso
    data["last_publish_at"] = now_iso
    if hasattr(mem, "save"):
        mem.save()

    result["status"] = "published"
    print(json.dumps(result, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
