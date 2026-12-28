from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

DAILY_ROOT = Path("output/daily_pack")
MEMORY_FILE = Path("data/apex_memory.json")
GRAPH_BASE = "https://graph.facebook.com/" + (os.getenv("META_GRAPH_VERSION") or "v21.0").strip().lstrip("/")


def _load_memory() -> dict[str, Any]:
    if MEMORY_FILE.exists():
        try:
            return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"episode": 0, "published_files": [], "performance_feedback": []}


def _save_memory(mem: dict[str, Any]) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")


def _upload_temp_public_url(file_path: Path) -> str:
    """Meta Graph API icin dogrudan medya sunan gecici HTTPS URL dondurur (4 yedekli)."""
    errors: list[str] = []
    headers = {"User-Agent": "VelrixCloudBot/1.0"}

    def _try_accept(name: str, url: str) -> str | None:
        try:
            chk = requests.get(
                url,
                headers={"User-Agent": "facebookexternalhit/1.1"},
                stream=True,
                timeout=15,
                allow_redirects=True,
            )
            ctype = (chk.headers.get("Content-Type") or "").lower()
            code = chk.status_code
            chk.close()
            if code == 200 and "text/html" not in ctype and "application/json" not in ctype:
                print(f"[Upload] SECILDI ({name}): {url} | {ctype}")
                return url
            errors.append(f"{name}:dogrulama_http{code}:{ctype}")
        except Exception as e:
            errors.append(f"{name}:dogrulama:{str(e)[:60]}")
        return None

    # 1) litterbox.catbox.moe (24h)
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "24h"},
                files={"fileToUpload": (file_path.name, f)},
                headers=headers,
                timeout=90,
            )
        cand = r.text.strip()
        if r.status_code == 200 and cand.startswith("https://"):
            ok = _try_accept("litterbox", cand)
            if ok:
                return ok
        else:
            errors.append(f"litterbox:http{r.status_code}:{cand[:60]}")
    except Exception as e:
        errors.append(f"litterbox:{str(e)[:60]}")

    # 2) uguu.se
    try:
        with open(file_path, "rb") as f:
            r = requests.post("https://uguu.se/upload", files={"files[]": (file_path.name, f)}, headers=headers, timeout=90)
        if r.status_code == 200:
            files_list = r.json().get("files") or []
            cand = files_list[0].get("url", "") if files_list else ""
            if cand.startswith("https://"):
                ok = _try_accept("uguu", cand)
                if ok:
                    return ok
            else:
                errors.append(f"uguu:gecersiz_url:{cand[:60]}")
        else:
            errors.append(f"uguu:http{r.status_code}")
    except Exception as e:
        errors.append(f"uguu:{str(e)[:60]}")

    # 3) 0x0.st
    try:
        with open(file_path, "rb") as f:
            r = requests.post("https://0x0.st", files={"file": (file_path.name, f)}, headers=headers, timeout=90)
        cand = r.text.strip()
        if r.status_code == 200 and cand.startswith("https://"):
            ok = _try_accept("0x0", cand)
            if ok:
                return ok
        else:
            errors.append(f"0x0:http{r.status_code}:{cand[:60]}")
    except Exception as e:
        errors.append(f"0x0:{str(e)[:60]}")

    # 4) tmpfiles.org (/dl/ dogrudan erisim)
    try:
        with open(file_path, "rb") as f:
            r = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": (file_path.name, f)}, headers=headers, timeout=90)
        if r.status_code == 200:
            url = (r.json().get("data") or {}).get("url", "")
            if url.startswith("http"):
                url = url.replace("http://", "https://")
                if "/dl/" not in url:
                    url = url.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)
                ok = _try_accept("tmpfiles", url)
                if ok:
                    return ok
            else:
                errors.append(f"tmpfiles:gecersiz_url:{url[:60]}")
        else:
            errors.append(f"tmpfiles:http{r.status_code}")
    except Exception as e:
        errors.append(f"tmpfiles:{str(e)[:60]}")

    raise RuntimeError("Gecici HTTPS yukleme/dogrulama basarisiz: " + " | ".join(errors))


# ========================== 1. INSTAGRAM (META GRAPH API) ==========================
def _wait_ig_container(creation_id: str, token: str, max_wait: int = 300) -> bool:
    import time
    last_info = ""
    prev_st = None
    for _ in range(max_wait // 5):
        r = requests.get(
            f"{GRAPH_BASE}/{creation_id}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=15,
        )
        if r.status_code == 200:
            data = r.json()
            st = data.get("status_code")
            last_info = f"{st} | {data.get('status', '')}"
            if st != prev_st:
                print(f"[Instagram] Durum ({creation_id}): {last_info}")
                prev_st = st
            if st == "FINISHED":
                return True
            if st in {"ERROR", "EXPIRED"}:
                print(f"[Instagram] Container basarisiz ({creation_id}): {last_info}")
                return False
        else:
            last_info = f"HTTP {r.status_code}: {r.text[:160]}"
            print(f"[Instagram] Status sorgu hatasi: {last_info}")
        time.sleep(5)
    print(f"[Instagram] Son durum ({creation_id}): {last_info}")
    return False


def publish_instagram(file_path: Path, media_kind: str, caption: str = "") -> str | None:
    ig_user_id = os.getenv("IG_BUSINESS_ID", "").strip()
    token = (os.getenv("META_ACCESS_TOKEN") or os.getenv("FB_PAGE_ACCESS_TOKEN") or "").strip()
    if not ig_user_id or not token:
        print("[Instagram] Secret eksik, atlandi.")
        return None
    try:
        public_url = _upload_temp_public_url(file_path)
        print(f"[Instagram] Gecici URL: {public_url}")
        payload: dict[str, Any] = {"access_token": token}
        if media_kind == "REELS":
            payload.update({"media_type": "REELS", "video_url": public_url, "caption": caption})
        elif media_kind == "STORIES":
            key = "video_url" if file_path.suffix.lower() == ".mp4" else "image_url"
            payload.update({"media_type": "STORIES", key: public_url})
        else:
            payload.update({"image_url": public_url, "caption": caption})

        c_resp = requests.post(f"{GRAPH_BASE}/{ig_user_id}/media", data=payload, timeout=30)
        if c_resp.status_code != 200:
            print(f"[Instagram] Container hatasi: {c_resp.text[:200]}")
            return None

        creation_id = c_resp.json()["id"]
        if media_kind in {"REELS", "STORIES"} and not _wait_ig_container(creation_id, token):
            print(f"[Instagram] Isleme zaman asimi: {file_path.name}")
            return None

        p_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=30,
        )
        if p_resp.status_code == 200:
            mid = p_resp.json().get("id")
            print(f"[Instagram] YAYINLANDI ({media_kind}): {file_path.name} -> ID={mid}")
            return mid
        print(f"[Instagram] Yayinlama hatasi: {p_resp.text[:200]}")
    except Exception as exc:
        print(f"[Instagram] Hata: {exc}")
    return None


def sync_instagram_insights() -> None:
    ig_user_id = os.getenv("IG_BUSINESS_ID", "").strip()
    token = (os.getenv("META_ACCESS_TOKEN") or os.getenv("FB_PAGE_ACCESS_TOKEN") or "").strip()
    if not ig_user_id or not token:
        return
    try:
        r = requests.get(
            f"{GRAPH_BASE}/{ig_user_id}/media",
            params={"fields": "id,caption,media_type,like_count,comments_count,timestamp", "limit": 10, "access_token": token},
            timeout=20,
        )
        if r.status_code != 200:
            return
        results = []
        for item in r.json().get("data", []):
            score = int(item.get("like_count", 0)) + int(item.get("comments_count", 0)) * 3
            results.append({
                "id": item.get("id"),
                "type": item.get("media_type"),
                "caption_head": (item.get("caption") or "")[:70],
                "likes": item.get("like_count", 0),
                "comments": item.get("comments_count", 0),
                "score": score,
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        mem = _load_memory()
        mem["performance_feedback"] = results[:5]
        mem["last_analytics_sync"] = datetime.now().isoformat(timespec="seconds")
        _save_memory(mem)
        print(f"[Instagram-Analytics] En iyi {len(results[:5])} icerik hafizaya islendi.")
    except Exception as exc:
        print(f"[Instagram-Analytics] Uyari: {exc}")


# ========================== 2. TIKTOK (CONTENT POSTING API v2 - DIRECT FILE_UPLOAD) ==========================
def publish_tiktok(video_path: Path, title: str) -> str | None:
    """Domain dogrulamasi gerektirmeyen dogrudan FILE_UPLOAD yontemiyle TikTok'a yukler."""
    token = os.getenv("TIKTOK_ACCESS_TOKEN", "").strip()
    if not token:
        print("[TikTok] TIKTOK_ACCESS_TOKEN eksik, atlandi.")
        return None
    if video_path.suffix.lower() != ".mp4":
        return None

    try:
        file_size = video_path.stat().st_size
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        }
        init_payload = {
            "post_info": {
                "title": title[:150],
                "privacy_level": os.getenv("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE"),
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
        init_r = requests.post(
            "https://open.tiktokapis.com/v2/post/publish/video/init/",
            headers=headers,
            json=init_payload,
            timeout=30,
        )
        if init_r.status_code != 200:
            print(f"[TikTok] Init hatasi ({init_r.status_code}): {init_r.text[:250]}")
            return None

        data = init_r.json().get("data") or {}
        upload_url = data.get("upload_url")
        publish_id = data.get("publish_id")
        if not upload_url:
            print(f"[TikTok] upload_url alinamadi: {init_r.text[:250]}")
            return None

        video_bytes = video_path.read_bytes()
        put_headers = {
            "Content-Type": "video/mp4",
            "Content-Length": str(file_size),
            "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
        }
        put_r = requests.put(upload_url, headers=put_headers, data=video_bytes, timeout=120)
        if put_r.status_code in {200, 201}:
            print(f"[TikTok] YAYINLANDI: {video_path.name} -> publish_id={publish_id}")
            return str(publish_id)
        print(f"[TikTok] Video yukleme hatasi ({put_r.status_code}): {put_r.text[:200]}")
    except Exception as exc:
        print(f"[TikTok] Hata: {exc}")
    return None


# ========================== 3. YOUTUBE SHORTS (DATA API v3) ==========================
def publish_youtube_shorts(video_path: Path, title: str, description: str) -> str | None:
    cid = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not (cid and csec and rtok) or video_path.suffix.lower() != ".mp4":
        return None
    try:
        tok_r = requests.post(
            "https://oauth2.googleapis.com/token",
            data={"client_id": cid, "client_secret": csec, "refresh_token": rtok, "grant_type": "refresh_token"},
            timeout=20,
        )
        if tok_r.status_code != 200:
            print(f"[YouTube] Token yenileme hatasi: {tok_r.text[:180]}")
            return None
        access_token = tok_r.json()["access_token"]

        meta = {
            "snippet": {
                "title": f"{title[:85]} #Shorts",
                "description": description,
                "tags": ["velrixai", "yapayzeka", "ofishayati", "shorts"],
                "categoryId": "28",
            },
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
        }
        init_r = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"},
            json=meta,
            timeout=25,
        )
        upload_url = init_r.headers.get("Location")
        if not upload_url:
            print(f"[YouTube] Upload URL alinamadi: {init_r.text[:180]}")
            return None

        up_r = requests.put(
            upload_url,
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "video/mp4"},
            data=video_path.read_bytes(),
            timeout=120,
        )
        if up_r.status_code in {200, 201}:
            vid_id = up_r.json().get("id")
            print(f"[YouTube] YAYINLANDI: {video_path.name} -> https://youtube.com/shorts/{vid_id}")
            return vid_id
        print(f"[YouTube] Yukleme hatasi: {up_r.text[:180]}")
    except Exception as exc:
        print(f"[YouTube] Hata: {exc}")
    return None


# ========================== 4. LINKEDIN (B2B TEXT/POST API) ==========================
def publish_linkedin_post(caption: str) -> str | None:
    token = os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip()
    urn = os.getenv("LINKEDIN_PERSON_URN", "").strip()
    if not (token and urn):
        return None
    try:
        r = requests.post(
            "https://api.linkedin.com/v2/ugcPosts",
            headers={"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"},
            json={
                "author": urn,
                "lifecycleState": "PUBLISHED",
                "specificContent": {
                    "com.linkedin.ugc.ShareContent": {
                        "shareCommentary": {"text": caption},
                        "shareMediaCategory": "NONE",
                    }
                },
                "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
            },
            timeout=20,
        )
        if r.status_code in {200, 201}:
            print("[LinkedIn] B2B gonderi yayinlandi.")
            return r.headers.get("x-restli-id", "ok")
        print(f"[LinkedIn] Hata: {r.text[:180]}")
    except Exception as exc:
        print(f"[LinkedIn] Hata: {exc}")
    return None


# ========================== ANA YAYIN ORKESTRATORU ==========================
def publish_next_pending_item() -> None:
    packs = sorted([p for p in DAILY_ROOT.iterdir() if p.is_dir()], key=lambda x: x.stat().st_mtime, reverse=True)
    if not packs:
        print("[Orkestrator] Yayinlanacak paket yok.")
        return

    latest = packs[0]
    mem = _load_memory()
    published = set(mem.get("published_files") or [])

    queue: list[tuple[Path, str]] = []
    for p in sorted(latest.glob("REEL_*.mp4")):
        queue.append((p, "REELS"))
    for p in sorted(latest.glob("POST_*.png")):
        queue.append((p, "IMAGE"))
    for p in sorted(latest.glob("STORY_*.png")):
        queue.append((p, "STORIES"))

    for fpath, kind in queue:
        sig = f"{latest.name}/{fpath.name}"
        if sig in published:
            continue

        title = f"Mesai Savaslari | Velrix AI ({fpath.stem})"
        caption = (
            "Cuma 17:55 krizi mi? 😅 Velrix AI ile 4 saatlik iş 8 saniyede biter.\n"
            "Kurumsal demo için yorumlara 'VELRIX' yazın.\n\n"
            "#velrixai #yapayzeka #ofishayati #mesaisavaslari #reels #tiktok"
        )

        any_ok = False
        if publish_instagram(fpath, kind, caption=caption):
            any_ok = True
        if kind == "REELS":
            if False and publish_tiktok(fpath, title=caption):
                any_ok = True
            if publish_youtube_shorts(fpath, title=title, description=caption):
                any_ok = True
        elif kind == "IMAGE":
            if publish_linkedin_post(caption):
                any_ok = True

        if any_ok:
            mem.setdefault("published_files", []).append(sig)
            _save_memory(mem)
        break



def notify_telegram(msg: str) -> None:
    tok = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not (tok and chat):
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{tok}/sendMessage",
            json={"chat_id": chat, "text": msg[:4000]},
            timeout=15,
        )
    except Exception:
        pass

if __name__ == "__main__":
    sync_instagram_insights()
    publish_next_pending_item()
    notify_telegram("Velrix 7/24 bulut dongusu tamamlandi.")
