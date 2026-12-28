from __future__ import annotations

import hashlib
import io
import os
import time
import urllib.parse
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
        self.gh_token = _env("GITHUB_TOKEN") or _env("GH_SECRETS_PAT")
        self.gh_repo = _env("GITHUB_REPOSITORY")
        self.cloudinary_url = _env("CLOUDINARY_URL")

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

    def _gh_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.gh_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _delete_github_asset(self, asset_id: int | None) -> None:
        if not (asset_id and self.gh_token and self.gh_repo):
            return
        try:
            requests.delete(
                f"https://api.github.com/repos/{self.gh_repo}/releases/assets/{asset_id}",
                headers=self._gh_headers(),
                timeout=20,
            )
        except Exception:
            pass

    def _upload_github_release_cdn(
        self, file_name: str, payload: bytes, mime: str, expect_prefix: str
    ) -> tuple[str | None, int | None, str]:
        if not (self.gh_token and self.gh_repo):
            return None, None, "no_github_env"
        try:
            repo_r = requests.get(f"https://api.github.com/repos/{self.gh_repo}", headers=self._gh_headers(), timeout=20)
            if not repo_r.ok:
                return None, None, f"repo_http{repo_r.status_code}"
            if repo_r.json().get("private"):
                return None, None, "repo_is_private"

            tag = "velrix-media-cdn"
            rel_r = requests.get(
                f"https://api.github.com/repos/{self.gh_repo}/releases/tags/{tag}",
                headers=self._gh_headers(),
                timeout=20,
            )
            if rel_r.status_code == 404:
                rel_r = requests.post(
                    f"https://api.github.com/repos/{self.gh_repo}/releases",
                    headers=self._gh_headers(),
                    json={
                        "tag_name": tag,
                        "name": "Velrix Temp Media CDN",
                        "body": "Otomatik gecici medya barindirma alani.",
                        "draft": False,
                        "prerelease": True,
                    },
                    timeout=30,
                )
            if not rel_r.ok:
                return None, None, f"release_http{rel_r.status_code}"

            rel_id = rel_r.json().get("id")
            unique_name = f"{uuid.uuid4().hex[:8]}_{file_name}"
            up_r = requests.post(
                f"https://uploads.github.com/repos/{self.gh_repo}/releases/{rel_id}/assets",
                params={"name": unique_name},
                headers={**self._gh_headers(), "Content-Type": mime},
                data=payload,
                timeout=120,
            )
            if not up_r.ok:
                return None, None, f"upload_http{up_r.status_code}"

            asset = up_r.json()
            asset_id = asset.get("id")
            dl_url = str(asset.get("browser_download_url") or "").strip()
            ok, info = self._verify_media_url(dl_url, expect_prefix)
            if ok:
                print(f"[Instagram] Host secildi (github-cdn): {dl_url} ({info})")
                return dl_url, asset_id, "ok"
            self._delete_github_asset(asset_id)
            return None, None, f"verify_fail:{info}"
        except Exception as exc:
            return None, None, str(exc)[:80]

    def _upload_cloudinary(self, file_name: str, payload: bytes, mime: str, expect_prefix: str) -> tuple[str | None, str]:
        if not self.cloudinary_url.startswith("cloudinary://"):
            return None, "not_configured"
        try:
            u = urllib.parse.urlparse(self.cloudinary_url)
            api_key = u.username or ""
            api_secret = u.password or ""
            cloud_name = u.hostname or ""
            if not (api_key and api_secret and cloud_name):
                return None, "invalid_cloudinary_url"
            ts = str(int(time.time()))
            sig = hashlib.sha1(f"timestamp={ts}{api_secret}".encode("utf-8")).hexdigest()
            res_type = "video" if expect_prefix == "video/" else "image"
            r = requests.post(
                f"https://api.cloudinary.com/v1_1/{cloud_name}/{res_type}/upload",
                data={"api_key": api_key, "timestamp": ts, "signature": sig},
                files={"file": (file_name, payload, mime)},
                timeout=120,
            )
            if r.ok:
                url = str(_safe_json(r).get("secure_url") or "").strip()
                ok, info = self._verify_media_url(url, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi (cloudinary): {url} ({info})")
                    return url, "ok"
                return None, f"verify:{info}"
            return None, f"http{r.status_code}"
        except Exception as exc:
            return None, str(exc)[:80]

    def _upload_temp_public_url(
        self, file_name: str, payload: bytes, mime: str, expect_prefix: str
    ) -> tuple[str, int | None]:
        errors: list[str] = []

        # 1) GitHub Release CDN (public repoda %100 stabil, sifir maliyet)
        gh_url, asset_id, gh_info = self._upload_github_release_cdn(file_name, payload, mime, expect_prefix)
        if gh_url:
            return gh_url, asset_id
        errors.append(f"github-cdn:{gh_info}")

        # 2) Cloudinary (CLOUDINARY_URL tanimliysa)
        cl_url, cl_info = self._upload_cloudinary(file_name, payload, mime, expect_prefix)
        if cl_url:
            return cl_url, None
        if cl_info != "not_configured":
            errors.append(f"cloudinary:{cl_info}")

        # 3) Ucretsiz yedek hostlar
        headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
        fallbacks = [
            ("catbox", "https://catbox.moe/user/api.php", {"reqtype": "fileupload"}, "fileToUpload"),
            ("quax", "https://qu.ax/upload.php", None, "files[]"),
            ("pomf", "https://pomf2.lain.la/upload.php", None, "files[]"),
            ("litterbox", "https://litterbox.catbox.moe/resources/internals/api.php", {"reqtype": "fileupload", "time": "24h"}, "fileToUpload"),
        ]
        for name, ep, data_fields, fkey in fallbacks:
            try:
                r = requests.post(
                    ep,
                    data=data_fields,
                    files={fkey: (file_name, payload, mime)},
                    headers=headers,
                    timeout=90,
                )
                if not r.ok:
                    errors.append(f"{name}:http{r.status_code}")
                    continue
                if name in {"quax", "pomf"}:
                    files = (_safe_json(r).get("files") or [])
                    cand = str(files[0].get("url", "")).strip() if files else ""
                else:
                    cand = r.text.strip()
                ok, info = self._verify_media_url(cand, expect_prefix)
                if ok:
                    print(f"[Instagram] Host secildi ({name}): {cand} ({info})")
                    return cand, None
                errors.append(f"{name}:{info}")
            except Exception as exc:
                errors.append(f"{name}:{str(exc)[:60]}")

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
        public_url, asset_id = self._upload_temp_public_url(video_path.name, video_path.read_bytes(), "video/mp4", "video/")
        try:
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
        finally:
            self._delete_github_asset(asset_id)

    def publish_image(self, image_path: Path, caption: str, hashtags: list[str]) -> str:
        full_caption = _join_text(caption, " ".join(hashtags))[:2150]
        fname, jpg = self._to_jpeg(image_path)
        public_url, asset_id = self._upload_temp_public_url(fname, jpg, "image/jpeg", "image/")
        try:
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
        finally:
            self._delete_github_asset(asset_id)

    def publish_story(self, image_path: Path) -> str:
        fname, jpg = self._to_jpeg(image_path)
        public_url, asset_id = self._upload_temp_public_url(fname, jpg, "image/jpeg", "image/")
        try:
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
        finally:
            self._delete_github_asset(asset_id)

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