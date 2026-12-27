import os
import time
from pathlib import Path

import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _has_all(*names: str) -> bool:
    return all(_env(name) for name in names)


def _join_text(*parts: str) -> str:
    return "\n\n".join(part.strip() for part in parts if part and part.strip()).strip()


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json() if resp.content else {}
    except Exception:
        return {}


class YouTubePublisher:
    name = "youtube"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.client_id = _env("YOUTUBE_CLIENT_ID")
        self.client_secret = _env("YOUTUBE_CLIENT_SECRET")
        self.refresh_token = _env("YOUTUBE_REFRESH_TOKEN")
        self.privacy_status = _env("YOUTUBE_PRIVACY_STATUS") or "public"
        self._access_token: str | None = None
        self._channel_id: str | None = None

    def _token(self) -> str:
        if self._access_token:
            return self._access_token

        resp = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"YouTube token yenileme hatası ({resp.status_code}): {resp.text[:300]}")
        self._access_token = resp.json()["access_token"]
        return self._access_token

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token()}"}

    def _own_channel_id(self) -> str:
        if self._channel_id is not None:
            return self._channel_id

        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "id", "mine": "true"},
            headers=self._headers(),
            timeout=30,
        )
        if resp.ok:
            items = resp.json().get("items") or []
            self._channel_id = items[0]["id"] if items else ""
        else:
            self._channel_id = ""
        return self._channel_id

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video dosyası bulunamadı: {video_path}")

        file_size = video_path.stat().st_size
        if file_size <= 0:
            raise RuntimeError(f"Video dosyası boş: {video_path}")

        full_title = (title.strip()[:88] + " #Shorts").strip()
        full_desc = _join_text(caption, " ".join(hashtags), "#Shorts")

        init_resp = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                **self._headers(),
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(file_size),
                "X-Upload-Content-Type": "video/mp4",
            },
            json={
                "snippet": {
                    "title": full_title,
                    "description": full_desc,
                    "categoryId": "28",
                    "defaultLanguage": "tr",
                },
                "status": {
                    "privacyStatus": self.privacy_status or "public",
                    "selfDeclaredMadeForKids": False,
                },
            },
            timeout=60,
        )
        if not init_resp.ok:
            raise RuntimeError(f"YouTube upload başlatılamadı ({init_resp.status_code}): {init_resp.text[:400]}")

        upload_url = init_resp.headers.get("Location") or _safe_json(init_resp).get("uploadUrl")
        if not upload_url:
            raise RuntimeError("YouTube upload oturumu başlatıldı ama upload URL alınamadı.")

        video_bytes = video_path.read_bytes()
        end_byte = max(0, file_size - 1)
        last_error: str | None = None

        for attempt in range(3):
            up_resp = requests.put(
                upload_url,
                headers={
                    "Authorization": f"Bearer {self._token()}",
                    "Content-Type": "video/mp4",
                    "Content-Length": str(file_size),
                    "Content-Range": f"bytes 0-{end_byte}/{file_size}",
                },
                data=video_bytes,
                timeout=240,
            )
            if up_resp.ok:
                payload = _safe_json(up_resp)
                video_id = (
                    payload.get("id")
                    or payload.get("videoId")
                    or payload.get("snippet", {}).get("resourceId", {}).get("videoId")
                )
                if video_id:
                    return video_id
                raise RuntimeError(f"YouTube yükleme başarılı ama video ID dönmedi: {payload}")

            last_error = f"{up_resp.status_code}: {up_resp.text[:400]}"
            time.sleep(4 * (attempt + 1))

        raise RuntimeError(f"YouTube video yükleme hatası: {last_error or 'bilinmeyen hata'}")

    def fetch_metrics(self, external_id: str) -> dict:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "statistics", "id": external_id},
            headers=self._headers(),
            timeout=30,
        )
        if not resp.ok:
            return {}
        items = resp.json().get("items") or []
        if not items:
            return {}
        stats = items[0].get("statistics", {})
        return {
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
            "shares": 0,
            "saves": 0,
        }

    def fetch_comments(self, external_id: str) -> list[dict]:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params={"part": "snippet", "videoId": external_id, "maxResults": 20, "order": "time"},
            headers=self._headers(),
            timeout=30,
        )
        if not resp.ok:
            return []

        my_channel = self._own_channel_id()
        items: list[dict] = []
        for row in resp.json().get("items", []):
            top = row.get("snippet", {}).get("topLevelComment", {})
            snip = top.get("snippet", {})
            author_channel = (snip.get("authorChannelId") or {}).get("value", "")
            reply_count = int(row.get("snippet", {}).get("totalReplyCount", 0))

            if my_channel and author_channel == my_channel:
                continue
            if reply_count > 0:
                continue

            items.append({"id": top["id"], "text": snip.get("textOriginal", "")})
        return items

    def reply_to_comment(self, comment_id: str, reply_text: str) -> None:
        resp = requests.post(
            "https://www.googleapis.com/youtube/v3/comments",
            params={"part": "snippet"},
            headers={**self._headers(), "Content-Type": "application/json"},
            json={"snippet": {"parentId": comment_id, "textOriginal": reply_text}},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"YouTube yorum yanıtı hatası ({resp.status_code}): {resp.text[:300]}")

    def post_first_comment(self, external_id: str, text: str) -> str:
        resp = requests.post(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params={"part": "snippet"},
            headers={**self._headers(), "Content-Type": "application/json"},
            json={
                "snippet": {
                    "videoId": external_id,
                    "topLevelComment": {"snippet": {"textOriginal": text}},
                }
            },
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"YouTube ilk yorum hatası ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")


class InstagramPublisher:
    name = "instagram"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.token = _env("META_ACCESS_TOKEN")
        self.ig_id = _env("IG_BUSINESS_ID")
        self.version = _env("META_GRAPH_VERSION", "v22.0") or "v22.0"
        self.base = f"https://graph.facebook.com/{self.version}"
        self._username: str | None = None

    def _own_username(self) -> str:
        if self._username is not None:
            return self._username
        resp = requests.get(
            f"{self.base}/{self.ig_id}",
            params={"fields": "username", "access_token": self.token},
            timeout=30,
        )
        self._username = resp.json().get("username", "") if resp.ok else ""
        return self._username

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video dosyası bulunamadı: {video_path}")

        full_caption = _join_text(caption, " ".join(hashtags))
        file_size = video_path.stat().st_size

        create_resp = requests.post(
            f"{self.base}/{self.ig_id}/media",
            data={
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": full_caption[:2150],
                "share_to_feed": "true",
                "access_token": self.token,
            },
            timeout=60,
        )
        if not create_resp.ok:
            raise RuntimeError(f"Instagram container hatası ({create_resp.status_code}): {create_resp.text[:400]}")

        container = create_resp.json()
        creation_id = container.get("id")
        upload_uri = container.get("uri")
        if not creation_id or not upload_uri:
            raise RuntimeError(f"Instagram container cevabı eksik: {container}")

        with open(video_path, "rb") as f:
            up_resp = requests.post(
                upload_uri,
                headers={
                    "Authorization": f"OAuth {self.token}",
                    "offset": "0",
                    "file_size": str(file_size),
                },
                data=f.read(),
                timeout=240,
            )
        if not up_resp.ok:
            raise RuntimeError(f"Instagram video aktarım hatası ({up_resp.status_code}): {up_resp.text[:400]}")

        for _ in range(18):
            status_resp = requests.get(
                f"{self.base}/{creation_id}",
                params={"fields": "status_code,status", "access_token": self.token},
                timeout=30,
            )
            if status_resp.ok:
                code = status_resp.json().get("status_code")
                if code == "FINISHED":
                    break
                if code in ("ERROR", "EXPIRED"):
                    raise RuntimeError(f"Instagram video işleme hatası: {status_resp.text[:300]}")
            time.sleep(10)

        pub_resp = requests.post(
            f"{self.base}/{self.ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
            timeout=60,
        )
        if not pub_resp.ok:
            raise RuntimeError(f"Instagram yayınlama hatası ({pub_resp.status_code}): {pub_resp.text[:400]}")
        return pub_resp.json()["id"]

    def fetch_metrics(self, external_id: str) -> dict:
        data = {"views": 0, "likes": 0, "comments": 0, "shares": 0, "saves": 0}

        basic = requests.get(
            f"{self.base}/{external_id}",
            params={"fields": "like_count,comments_count", "access_token": self.token},
            timeout=30,
        )
        if basic.ok:
            b = basic.json()
            data["likes"] = int(b.get("like_count", 0))
            data["comments"] = int(b.get("comments_count", 0))

        ins = requests.get(
            f"{self.base}/{external_id}/insights",
            params={"metric": "views,shares,saved", "access_token": self.token},
            timeout=30,
        )
        if ins.ok:
            for item in ins.json().get("data", []):
                name = item.get("name")
                val = int((item.get("values") or [{}])[0].get("value", 0))
                if name == "views":
                    data["views"] = val
                elif name == "shares":
                    data["shares"] = val
                elif name == "saved":
                    data["saves"] = val
        return data

    def fetch_comments(self, external_id: str) -> list[dict]:
        resp = requests.get(
            f"{self.base}/{external_id}/comments",
            params={"fields": "id,text,username,replies{id}", "limit": 20, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            return []

        me = self._own_username()
        items: list[dict] = []
        for c in resp.json().get("data", []):
            if me and c.get("username") == me:
                continue
            if (c.get("replies") or {}).get("data"):
                continue
            items.append({"id": c["id"], "text": c.get("text", "")})
        return items

    def reply_to_comment(self, comment_id: str, reply_text: str) -> None:
        resp = requests.post(
            f"{self.base}/{comment_id}/replies",
            data={"message": reply_text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Instagram yorum yanıtı hatası ({resp.status_code}): {resp.text[:300]}")

    def post_first_comment(self, external_id: str, text: str) -> str:
        resp = requests.post(
            f"{self.base}/{external_id}/comments",
            data={"message": text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Instagram ilk yorum hatası ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")

    def _prepare_jpeg_bytes(self, image_path: Path) -> tuple[str, bytes]:
        import io
        import uuid
        from PIL import Image

        with Image.open(image_path) as im:
            rgb = im.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=94, optimize=True)
            return f"velrix_{uuid.uuid4().hex[:10]}.jpg", buf.getvalue()

    def _upload_temp_image_candidates(self, image_path: Path) -> list[str]:
        p = Path(image_path)
        fname, jpg_bytes = self._prepare_jpeg_bytes(p)
        errors: list[str] = []
        urls: list[str] = []
        uploaders = [
            ("catbox", "https://catbox.moe/user/api.php", {"reqtype": "fileupload"}),
            ("tmpfiles", "https://tmpfiles.org/api/v1/upload", None),
            ("litterbox", "https://litterbox.catbox.moe/resources/internals/api.php", {"reqtype": "fileupload", "time": "1h"}),
        ]

        for name, url, data in uploaders:
            try:
                if name == "tmpfiles":
                    resp = requests.post(
                        url,
                        files={"file": (fname, jpg_bytes, "image/jpeg")},
                        headers={"User-Agent": "Mozilla/5.0"},
                        timeout=60,
                    )
                else:
                    resp = requests.post(
                        url,
                        data=data,
                        files={"fileToUpload": (fname, jpg_bytes, "image/jpeg")},
                        headers={"User-Agent": "Mozilla/5.0"},
                        timeout=60,
                    )

                if not resp.ok:
                    errors.append(f"{name}({resp.status_code})")
                    continue

                text = resp.text.strip()
                if name == "tmpfiles":
                    payload = _safe_json(resp)
                    text = payload.get("data", {}).get("url", "").strip()
                    if text.startswith("http://tmpfiles.org/"):
                        text = text.replace("http://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
                    elif text.startswith("https://tmpfiles.org/"):
                        text = text.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)

                if text.startswith("http"):
                    urls.append(text)
                    continue
                errors.append(f"{name}(invalid-response)")
            except Exception as exc:
                errors.append(f"{name}({exc})")

        if not urls:
            raise RuntimeError("Gecici gorsel yukleme hatasi: " + ", ".join(errors))
        return urls

    def _upload_temp_image(self, image_path: Path) -> str:
        return self._upload_temp_image_candidates(image_path)[0]

    def _wait_container_ready(self, creation_id: str, timeout_sec: int = 45) -> None:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            try:
                st = requests.get(
                    f"{self.base}/{creation_id}",
                    params={"fields": "status_code", "access_token": self.token},
                    timeout=20,
                )
                if st.ok:
                    code = str(_safe_json(st).get("status_code") or "").upper()
                    if code in {"FINISHED", "PUBLISHED"}:
                        return
                    if code == "ERROR":
                        raise RuntimeError(f"IG container isleme hatasi: {st.text[:250]}")
            except RuntimeError:
                raise
            except Exception:
                pass
            time.sleep(2.5)

    def publish_image(self, image_path: Path, caption: str, hashtags: list[str]) -> str:
        full_caption = _join_text(caption, " ".join(hashtags))
        last_err = ""
        for img_url in self._upload_temp_image_candidates(image_path):
            c_resp = requests.post(
                f"{self.base}/{self.ig_id}/media",
                data={
                    "image_url": img_url,
                    "caption": full_caption[:2150],
                    "access_token": self.token,
                },
                timeout=60,
            )
            if not c_resp.ok:
                last_err = f"IG image container hatasi ({c_resp.status_code}): {c_resp.text[:300]}"
                continue
            creation_id = c_resp.json()["id"]
            self._wait_container_ready(creation_id)
            pub_resp = requests.post(
                f"{self.base}/{self.ig_id}/media_publish",
                data={"creation_id": creation_id, "access_token": self.token},
                timeout=60,
            )
            if not pub_resp.ok:
                raise RuntimeError(f"IG image publish hatasi ({pub_resp.status_code}): {pub_resp.text[:300]}")
            return pub_resp.json()["id"]
        raise RuntimeError(last_err or "IG image yuklenemedi.")

    def publish_carousel(self, image_paths: list[Path], caption: str, hashtags: list[str]) -> str:
        if len(image_paths) == 1:
            return self.publish_image(image_paths[0], caption, hashtags)
        if len(image_paths) < 2:
            raise RuntimeError("Instagram carousel icin en az 2 gorsel gerekir.")

        full_caption = _join_text(caption, " ".join(hashtags))
        child_ids: list[str] = []

        for img_path in image_paths[:10]:
            created = None
            last_err = ""
            for img_url in self._upload_temp_image_candidates(img_path):
                c_resp = requests.post(
                    f"{self.base}/{self.ig_id}/media",
                    data={
                        "image_url": img_url,
                        "is_carousel_item": "true",
                        "access_token": self.token,
                    },
                    timeout=60,
                )
                if c_resp.ok:
                    created = c_resp.json()["id"]
                    break
                last_err = f"IG carousel item hatasi ({c_resp.status_code}): {c_resp.text[:300]}"
            if not created:
                raise RuntimeError(last_err)
            child_ids.append(created)

        parent_resp = requests.post(
            f"{self.base}/{self.ig_id}/media",
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": full_caption[:2150],
                "access_token": self.token,
            },
            timeout=60,
        )
        if not parent_resp.ok:
            raise RuntimeError(f"IG carousel container hatasi ({parent_resp.status_code}): {parent_resp.text[:300]}")
        creation_id = parent_resp.json()["id"]
        self._wait_container_ready(creation_id)

        pub_resp = requests.post(
            f"{self.base}/{self.ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
            timeout=60,
        )
        if not pub_resp.ok:
            raise RuntimeError(f"IG carousel publish hatasi ({pub_resp.status_code}): {pub_resp.text[:300]}")
        return pub_resp.json()["id"]

    def publish_story(self, image_path: Path) -> str:
        last_err = ""
        for img_url in self._upload_temp_image_candidates(image_path):
            c_resp = requests.post(
                f"{self.base}/{self.ig_id}/media",
                data={
                    "image_url": img_url,
                    "media_type": "STORIES",
                    "access_token": self.token,
                },
                timeout=60,
            )
            if not c_resp.ok:
                last_err = f"IG story container hatasi ({c_resp.status_code}): {c_resp.text[:300]}"
                continue
            creation_id = c_resp.json()["id"]
            self._wait_container_ready(creation_id)
            pub_resp = requests.post(
                f"{self.base}/{self.ig_id}/media_publish",
                data={"creation_id": creation_id, "access_token": self.token},
                timeout=60,
            )
            if not pub_resp.ok:
                last_err = f"IG story publish hatasi ({pub_resp.status_code}): {pub_resp.text[:300]}"
                continue
            return pub_resp.json()["id"]
        raise RuntimeError(last_err or "IG story paylasilamadi.")

class FacebookPublisher:
    name = "facebook"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.token = _env("FB_PAGE_ACCESS_TOKEN") or _env("META_ACCESS_TOKEN")
        self.page_id = _env("FB_PAGE_ID")
        self.version = _env("META_GRAPH_VERSION", "v22.0") or "v22.0"
        self.base = f"https://graph.facebook.com/{self.version}"

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video dosyası bulunamadı: {video_path}")

        full_desc = _join_text(caption, " ".join(hashtags))
        with open(video_path, "rb") as f:
            resp = requests.post(
                f"https://graph-video.facebook.com/{self.version}/{self.page_id}/videos",
                data={"title": title[:100], "description": full_desc, "access_token": self.token},
                files={"source": (video_path.name, f, "video/mp4")},
                timeout=240,
            )
        if not resp.ok:
            raise RuntimeError(f"Facebook video yükleme hatası ({resp.status_code}): {resp.text[:400]}")
        return resp.json()["id"]

    def fetch_metrics(self, external_id: str) -> dict:
        resp = requests.get(
            f"{self.base}/{external_id}",
            params={
                "fields": "views,likes.summary(true),comments.summary(true)",
                "access_token": self.token,
            },
            timeout=30,
        )
        if not resp.ok:
            return {}
        d = resp.json()
        return {
            "views": int(d.get("views", 0)),
            "likes": int((d.get("likes") or {}).get("summary", {}).get("total_count", 0)),
            "comments": int((d.get("comments") or {}).get("summary", {}).get("total_count", 0)),
            "shares": 0,
            "saves": 0,
        }

    def fetch_comments(self, external_id: str) -> list[dict]:
        resp = requests.get(
            f"{self.base}/{external_id}/comments",
            params={"fields": "id,message,from,comment_count", "limit": 20, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            return []

        items: list[dict] = []
        for c in resp.json().get("data", []):
            if (c.get("from") or {}).get("id") == self.page_id:
                continue
            if int(c.get("comment_count", 0)) > 0:
                continue
            items.append({"id": c["id"], "text": c.get("message", "")})
        return items

    def reply_to_comment(self, comment_id: str, reply_text: str) -> None:
        resp = requests.post(
            f"{self.base}/{comment_id}/comments",
            data={"message": reply_text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Facebook yorum yanıtı hatası ({resp.status_code}): {resp.text[:300]}")

    def post_first_comment(self, external_id: str, text: str) -> str:
        resp = requests.post(
            f"{self.base}/{external_id}/comments",
            data={"message": text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Facebook ilk yorum hatası ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")

    def publish_story(self, image_path: Path) -> str:
        with open(image_path, "rb") as f:
            up_resp = requests.post(
                f"{self.base}/{self.page_id}/photos",
                data={"published": "false", "access_token": self.token},
                files={"source": (image_path.name, f, "image/jpeg")},
                timeout=60,
            )
        if not up_resp.ok:
            raise RuntimeError(f"FB story photo upload hatası ({up_resp.status_code}): {up_resp.text[:300]}")
        photo_id = up_resp.json()["id"]

        st_resp = requests.post(
            f"{self.base}/{self.page_id}/photo_stories",
            data={"photo_id": photo_id, "access_token": self.token},
            timeout=60,
        )
        if not st_resp.ok:
            raise RuntimeError(f"FB story publish hatası ({st_resp.status_code}): {st_resp.text[:300]}")
        return st_resp.json().get("post_id") or st_resp.json().get("id") or photo_id


class LinkedInPublisher:
    name = "linkedin"
    supports_comments = False
    is_video = False

    def __init__(self) -> None:
        self.token = _env("LINKEDIN_ACCESS_TOKEN")
        self.author_urn = _env("LINKEDIN_PERSON_URN")
        self.api_version = _env("LINKEDIN_API_VERSION")

    def _headers(self) -> dict:
        if not self.api_version:
            raise RuntimeError("LINKEDIN_API_VERSION secret değeri eksik (YYYYMM formatında aktif sürüm girilmeli).")
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "LinkedIn-Version": self.api_version,
            "X-Restli-Protocol-Version": "2.0.0",
        }

    def publish_text(self, text: str, hashtags: list[str]) -> str:
        body = _join_text(text, " ".join(hashtags))
        resp = requests.post(
            "https://api.linkedin.com/rest/posts",
            headers=self._headers(),
            json={
                "author": self.author_urn,
                "commentary": body[:2950],
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            },
            timeout=60,
        )
        if not resp.ok:
            raise RuntimeError(f"LinkedIn paylaşım hatası ({resp.status_code}): {resp.text[:400]}")
        return resp.headers.get("x-restli-id", "published")

    def publish_document(self, pdf_path: Path, title: str, text: str, hashtags: list[str]) -> str:
        headers = self._headers()

        init_resp = requests.post(
            "https://api.linkedin.com/rest/documents?action=initializeUpload",
            headers=headers,
            json={"initializeUploadRequest": {"owner": self.author_urn}},
            timeout=30,
        )
        if not init_resp.ok:
            raise RuntimeError(f"LinkedIn document init hatası ({init_resp.status_code}): {init_resp.text[:300]}")

        val = init_resp.json().get("value") or {}
        upload_url = val.get("uploadUrl")
        doc_urn = val.get("document")
        if not upload_url or not doc_urn:
            raise RuntimeError(f"LinkedIn document init cevabı eksik: {init_resp.text[:300]}")

        pdf_bytes = Path(pdf_path).read_bytes()
        put_resp = requests.put(
            upload_url,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/pdf"},
            data=pdf_bytes,
            timeout=90,
        )
        if not put_resp.ok:
            raise RuntimeError(f"LinkedIn PDF upload hatası ({put_resp.status_code}): {put_resp.text[:300]}")

        body = _join_text(text, " ".join(hashtags))
        post_resp = requests.post(
            "https://api.linkedin.com/rest/posts",
            headers=headers,
            json={
                "author": self.author_urn,
                "commentary": body[:2950],
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "content": {
                    "media": {
                        "title": (title or "Velrix AI Rehber")[:120],
                        "id": doc_urn,
                    }
                },
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            },
            timeout=60,
        )
        if not post_resp.ok:
            raise RuntimeError(f"LinkedIn document paylaşım hatası ({post_resp.status_code}): {post_resp.text[:400]}")
        return post_resp.headers.get("x-restli-id", "published")

    def fetch_metrics(self, external_id: str) -> dict:
        return {}


class TikTokPublisher:
    name = "tiktok"
    supports_comments = False
    is_video = True
    BASE_URL = "https://open.tiktokapis.com/v2"

    def __init__(self) -> None:
        self.client_key = _env("TIKTOK_CLIENT_KEY")
        self.client_secret = _env("TIKTOK_CLIENT_SECRET")
        self.access_token = _env("TIKTOK_ACCESS_TOKEN")
        self.refresh_token = _env("TIKTOK_REFRESH_TOKEN")

    def fetch_metrics(self, external_id: str) -> dict:
        return {}

    def refresh_access_token(self) -> dict:
        url = f"{self.BASE_URL}/oauth/token/"
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        data = {
            "client_key": self.client_key,
            "client_secret": self.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
        }
        resp = requests.post(url, headers=headers, data=data, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        self.access_token = payload.get("access_token", self.access_token)
        self.refresh_token = payload.get("refresh_token", self.refresh_token)
        return payload

    def _creator_privacy_level(self) -> str:
        preferred = _env("TIKTOK_PRIVACY_LEVEL", "PUBLIC_TO_EVERYONE") or "PUBLIC_TO_EVERYONE"
        return preferred

    def publish_video(self, video_path, title="", caption="", hashtags=None, **kwargs):
        tags = " ".join(f"#{t.lstrip('#')}" for t in (hashtags or []))
        full_caption = _join_text(title, caption, tags)
        res = self.upload_video(str(video_path), full_caption, direct_post=True, privacy_level=self._creator_privacy_level())
        return res.get("publish_id", res)

    def _post_tiktok_init(self, endpoint: str, body: dict) -> requests.Response:
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }
        resp = requests.post(endpoint, headers=headers, json=body, timeout=30)
        needs_refresh = resp.status_code == 401
        if not needs_refresh and resp.status_code == 400:
            low = resp.text.lower()
            needs_refresh = "access_token_invalid" in low or "token" in low and "expired" in low
        if needs_refresh and self.refresh_token and self.client_key and self.client_secret:
            print("[TikTok] Access token suresi dolmus (401), refresh_token ile yenileniyor...")
            self.refresh_access_token()
            headers["Authorization"] = f"Bearer {self.access_token}"
            resp = requests.post(endpoint, headers=headers, json=body, timeout=30)
        return resp

    def upload_video(
        self,
        video_path: str,
        title: str,
        direct_post: bool = False,
        privacy_level: str = "SELF_ONLY",
    ) -> dict:
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video dosyasi bulunamadi: {video_path}")

        video_size = os.path.getsize(video_path)

        def _make_body(is_direct: bool, priv: str) -> dict:
            b: dict = {
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": video_size,
                    "chunk_size": video_size,
                    "total_chunk_count": 1,
                }
            }
            if is_direct:
                b["post_info"] = {
                    "title": title[:2200],
                    "privacy_level": priv,
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                }
            return b

        attempts: list[tuple[bool, str, str]] = []
        if direct_post:
            attempts.append((True, privacy_level, f"{self.BASE_URL}/post/publish/video/init/"))
            if privacy_level != "SELF_ONLY":
                attempts.append((True, "SELF_ONLY", f"{self.BASE_URL}/post/publish/video/init/"))
        attempts.append((False, "SELF_ONLY", f"{self.BASE_URL}/post/publish/inbox/video/init/"))

        init_data: dict = {}
        used_direct = direct_post
        last_err = ""
        for is_direct, priv, endpoint in attempts:
            init_resp = self._post_tiktok_init(endpoint, _make_body(is_direct, priv))
            if init_resp.ok:
                parsed = _safe_json(init_resp)
                err_code = str(((parsed.get("error") or {}).get("code") or "ok")).lower()
                if err_code in {"", "ok"} and (parsed.get("data") or {}).get("upload_url"):
                    init_data = parsed
                    used_direct = is_direct
                    break
                last_err = f"{endpoint} -> {parsed}"
            else:
                last_err = f"{init_resp.status_code} {init_resp.text[:300]}"
                if init_resp.status_code == 401:
                    break
                print(f"[TikTok] {priv} ({'direct' if is_direct else 'inbox'}) basarisiz, yedek moda geciliyor: {last_err[:160]}")

        data = init_data.get("data") or {}
        upload_url = data.get("upload_url")
        publish_id = data.get("publish_id")
        if not upload_url or not publish_id:
            raise RuntimeError(f"TikTok init hatasi: {last_err or init_data}")

        with open(video_path, "rb") as f:
            video_bytes = f.read()

        upload_headers = {
            "Content-Type": "video/mp4",
            "Content-Length": str(video_size),
            "Content-Range": f"bytes 0-{video_size - 1}/{video_size}",
        }
        upload_resp = requests.put(upload_url, headers=upload_headers, data=video_bytes, timeout=120)
        upload_resp.raise_for_status()

        return {"status": "uploaded", "publish_id": publish_id, "mode": "direct_post" if used_direct else "draft_inbox"}

    def post_first_comment(self, external_id: str, text: str) -> str:
        return ""

    def reply_to_comment(self, comment_id: str, reply_text: str) -> None:
        return None


def get_enabled_publishers() -> dict:
    publishers = {}

    if _has_all("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        publishers["youtube"] = YouTubePublisher()

    if _has_all("META_ACCESS_TOKEN", "IG_BUSINESS_ID"):
        publishers["instagram"] = InstagramPublisher()

    if _env("FB_PAGE_ID") and (_env("FB_PAGE_ACCESS_TOKEN") or _env("META_ACCESS_TOKEN")):
        publishers["facebook"] = FacebookPublisher()

    if _has_all("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION"):
        publishers["linkedin"] = LinkedInPublisher()

    # TikTok gecici olarak devre disi
    if _env("TIKTOK_ACCESS_TOKEN"):
        publishers["tiktok"] = TikTokPublisher()

    return publishers


def get_publisher_health() -> dict:
    return {
        "youtube": {
            "ready": _has_all("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"),
            "missing": [k for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN") if not _env(k)],
        },
        "instagram": {
            "ready": _has_all("META_ACCESS_TOKEN", "IG_BUSINESS_ID"),
            "missing": [k for k in ("META_ACCESS_TOKEN", "IG_BUSINESS_ID") if not _env(k)],
        },
        "facebook": {
            "ready": bool(_env("FB_PAGE_ID") and (_env("FB_PAGE_ACCESS_TOKEN") or _env("META_ACCESS_TOKEN"))),
            "missing": [k for k in ("FB_PAGE_ID",) if not _env(k)]
            + [k for k in ("FB_PAGE_ACCESS_TOKEN", "META_ACCESS_TOKEN") if not (_env("FB_PAGE_ACCESS_TOKEN") or _env("META_ACCESS_TOKEN"))],
        },
        "linkedin": {
            "ready": _has_all("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION"),
            "missing": [k for k in ("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION") if not _env(k)],
        },
        "tiktok": {
            "ready": bool(_env("TIKTOK_ACCESS_TOKEN")),
            "missing": [k for k in ("TIKTOK_ACCESS_TOKEN",) if not _env(k)],
        },
    }
