from __future__ import annotations

import io
import os
import time
import uuid
from pathlib import Path
from typing import Any

import requests
from PIL import Image


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _safe_json(resp: requests.Response) -> dict[str, Any]:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


def _join_text(*parts: str) -> str:
    return "\n\n".join(part.strip() for part in parts if part and part.strip()).strip()


class InstagramPublisher:
    name = "instagram"

    def __init__(self) -> None:
        self.token = _env("META_ACCESS_TOKEN")
        self.ig_id = _env("IG_BUSINESS_ID")
        self.version = _env("META_GRAPH_VERSION", "v22.0") or "v22.0"
        self.base = f"https://graph.facebook.com/{self.version}"

    def _verify_media_url(self, url: str, expect_prefix: str) -> tuple[bool, str]:
        if not url.startswith("https://"):
            return False, "not_https"
        try:
            r = requests.get(
                url,
                headers={"User-Agent": "facebookexternalhit/1.1"},
                stream=True,
                timeout=20,
                allow_redirects=True,
            )
            ctype = (r.headers.get("Content-Type") or "").lower()
            code = r.status_code
            r.close()
            if code == 200 and "text/html" not in ctype and "application/json" not in ctype:
                if expect_prefix in ctype or "application/octet-stream" in ctype or not ctype:
                    return True, ctype or "ok"
            return False, f"http{code}:{ctype}"
        except Exception as exc:
            return False, str(exc)[:80]

    def _upload_temp_public_url(self, file_name: str, payload: bytes, mime: str, expect_prefix: str) -> str:
        headers = {"User-Agent": "VelrixCloudBot/1.0"}
        errors: list[str] = []

        # 1) litterbox.catbox.moe (24h)
        try:
            r = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "24h"},
                files={"fileToUpload": (file_name, payload, mime)},
                headers=headers,
                timeout=90,
            )
            cand = r.text.strip()
            if r.ok and cand.startswith("https://"):
                ok, info = self._verify_media_url(cand, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi (litterbox): {cand} ({info})")
                    return cand
                errors.append(f"litterbox:{info}")
            else:
                errors.append(f"litterbox:http{r.status_code}")
        except Exception as exc:
            errors.append(f"litterbox:{str(exc)[:60]}")

        # 2) uguu.se
        try:
            r = requests.post(
                "https://uguu.se/upload",
                files={"files[]": (file_name, payload, mime)},
                headers=headers,
                timeout=90,
            )
            if r.ok:
                files = (_safe_json(r).get("files") or [])
                cand = str(files[0].get("url", "")).strip() if files else ""
                ok, info = self._verify_media_url(cand, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi (uguu): {cand} ({info})")
                    return cand
                errors.append(f"uguu:{info}")
            else:
                errors.append(f"uguu:http{r.status_code}")
        except Exception as exc:
            errors.append(f"uguu:{str(exc)[:60]}")

        # 3) 0x0.st
        try:
            r = requests.post(
                "https://0x0.st",
                files={"file": (file_name, payload, mime)},
                headers=headers,
                timeout=90,
            )
            cand = r.text.strip()
            if r.ok and cand.startswith("https://"):
                ok, info = self._verify_media_url(cand, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi (0x0): {cand} ({info})")
                    return cand
                errors.append(f"0x0:{info}")
            else:
                errors.append(f"0x0:http{r.status_code}")
        except Exception as exc:
            errors.append(f"0x0:{str(exc)[:60]}")

        # 4) tmpfiles.org (/dl/)
        try:
            r = requests.post(
                "https://tmpfiles.org/api/v1/upload",
                files={"file": (file_name, payload, mime)},
                headers=headers,
                timeout=90,
            )
            if r.ok:
                cand = str((_safe_json(r).get("data") or {}).get("url") or "").strip()
                cand = cand.replace("http://", "https://")
                if cand.startswith("https://tmpfiles.org/") and "/dl/" not in cand:
                    cand = cand.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
                ok, info = self._verify_media_url(cand, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi (tmpfiles): {cand} ({info})")
                    return cand
                errors.append(f"tmpfiles:{info}")
            else:
                errors.append(f"tmpfiles:http{r.status_code}")
        except Exception as exc:
            errors.append(f"tmpfiles:{str(exc)[:60]}")

        raise RuntimeError("Gecici HTTPS medya yukleme basarisiz: " + " | ".join(errors))

    def _to_jpeg(self, image_path: Path) -> tuple[str, bytes]:
        with Image.open(image_path) as im:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=94, optimize=True)
            return f"velrix_{uuid.uuid4().hex[:10]}.jpg", buf.getvalue()

    def _wait_container(self, creation_id: str, max_wait: int = 300) -> None:
        deadline = time.time() + max_wait
        prev_st = None
        last_info = ""
        while time.time() < deadline:
            r = requests.get(
                f"{self.base}/{creation_id}",
                params={"fields": "status_code,status", "access_token": self.token},
                timeout=20,
            )
            if r.ok:
                d = _safe_json(r)
                st = str(d.get("status_code") or "").upper()
                last_info = f"{st} | {d.get('status', '')}"
                if st != prev_st:
                    print(f"[Instagram] Container ({creation_id}): {last_info}")
                    prev_st = st
                if st in {"FINISHED", "PUBLISHED"}:
                    return
                if st in {"ERROR", "EXPIRED"}:
                    raise RuntimeError(f"IG container basarisiz ({creation_id}): {last_info}")
            else:
                last_info = f"HTTP {r.status_code}: {r.text[:180]}"
            time.sleep(5)
        raise RuntimeError(f"IG container zaman asimi ({creation_id}): {last_info}")

    def _publish_container(self, creation_id: str) -> str:
        pub = requests.post(
            f"{self.base}/{self.ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
            timeout=60,
        )
        if not pub.ok:
            raise RuntimeError(f"IG media_publish hatasi ({pub.status_code}): {pub.text[:300]}")
        return str(_safe_json(pub).get("id") or creation_id)

    def publish_video(self, video_path: Path, caption: str, hashtags: list[str]) -> str:
        full_caption = _join_text(caption, " ".join(hashtags))[:2150]
        public_url = self._upload_temp_public_url(video_path.name, video_path.read_bytes(), "video/mp4", "video/")
        c_resp = requests.post(
            f"{self.base}/{self.ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": public_url,
                "caption": full_caption,
                "share_to_feed": "true",
                "access_token": self.token,
            },
            timeout=60,
        )
        if not c_resp.ok:
            raise RuntimeError(f"IG Reel container hatasi ({c_resp.status_code}): {c_resp.text[:300]}")
        cid = str(_safe_json(c_resp).get("id") or "")
        if not cid:
            raise RuntimeError("IG Reel container ID bos dondu.")
        self._wait_container(cid, max_wait=300)
        return self._publish_container(cid)

    def publish_image(self, image_path: Path, caption: str, hashtags: list[str]) -> str:
        full_caption = _join_text(caption, " ".join(hashtags))[:2150]
        fname, jpg = self._to_jpeg(image_path)
        public_url = self._upload_temp_public_url(fname, jpg, "image/jpeg", "image/")
        c_resp = requests.post(
            f"{self.base}/{self.ig_id}/media",
            data={"image_url": public_url, "caption": full_caption, "access_token": self.token},
            timeout=60,
        )
        if not c_resp.ok:
            raise RuntimeError(f"IG Post container hatasi ({c_resp.status_code}): {c_resp.text[:300]}")
        cid = str(_safe_json(c_resp).get("id") or "")
        if not cid:
            raise RuntimeError("IG Post container ID bos dondu.")
        self._wait_container(cid, max_wait=90)
        return self._publish_container(cid)

    def publish_story(self, image_path: Path) -> str:
        fname, jpg = self._to_jpeg(image_path)
        public_url = self._upload_temp_public_url(fname, jpg, "image/jpeg", "image/")
        c_resp = requests.post(
            f"{self.base}/{self.ig_id}/media",
            data={"image_url": public_url, "media_type": "STORIES", "access_token": self.token},
            timeout=60,
        )
        if not c_resp.ok:
            raise RuntimeError(f"IG Story container hatasi ({c_resp.status_code}): {c_resp.text[:300]}")
        cid = str(_safe_json(c_resp).get("id") or "")
        if not cid:
            raise RuntimeError("IG Story container ID bos dondu.")
        self._wait_container(cid, max_wait=90)
        return self._publish_container(cid)

    def fetch_top_media(self, limit: int = 5) -> list[dict[str, Any]]:
        r = requests.get(
            f"{self.base}/{self.ig_id}/media",
            params={"fields": "id,caption,like_count,comments_count,media_type", "limit": 20, "access_token": self.token},
            timeout=25,
        )
        if not r.ok:
            return []
        rows = _safe_json(r).get("data") or []
        ranked = sorted(
            rows,
            key=lambda x: int(x.get("like_count") or 0) + 3 * int(x.get("comments_count") or 0),
            reverse=True,
        )
        return [
            {
                "id": item.get("id", ""),
                "type": item.get("media_type", ""),
                "likes": int(item.get("like_count") or 0),
                "comments": int(item.get("comments_count") or 0),
                "caption": str(item.get("caption") or "")[:140],
            }
            for item in ranked[:limit]
        ]