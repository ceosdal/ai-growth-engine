import os
import time
from pathlib import Path
import requests


class YouTubePublisher:
    name = "youtube"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.client_id = os.environ["YOUTUBE_CLIENT_ID"].strip()
        self.client_secret = os.environ["YOUTUBE_CLIENT_SECRET"].strip()
        self.refresh_token = os.environ["YOUTUBE_REFRESH_TOKEN"].strip()
        self.privacy_status = os.environ.get("YOUTUBE_PRIVACY_STATUS", "public").strip() or "public"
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
        if self._channel_id:
            return self._channel_id
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "id", "mine": "true"},
            headers=self._headers(),
            timeout=30,
        )
        if resp.ok and resp.json().get("items"):
            self._channel_id = resp.json()["items"][0]["id"]
        else:
            self._channel_id = ""
        return self._channel_id

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        file_size = video_path.stat().st_size
        tags_text = " ".join(hashtags)
        full_title = (title.strip()[:88] + " #Shorts").strip()
        full_desc = f"{caption.strip()}\n\n{tags_text} #Shorts".strip()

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
                    "privacyStatus": self.privacy_status,
                    "selfDeclaredMadeForKids": False,
                },
            },
            timeout=60,
        )
        if not init_resp.ok:
            raise RuntimeError(f"YouTube upload başlatılamadı ({init_resp.status_code}): {init_resp.text[:400]}")

        upload_url = init_resp.headers["Location"]
        video_bytes = video_path.read_bytes()
        up_resp = None
        for attempt in range(3):
            up_resp = requests.post(
                upload_url,
                headers={
                    "Authorization": f"Bearer {self._token()}",
                    "offset": "0",
                    "file_size": str(file_size),
                    "Content-Type": "application/octet-stream",
                },
                data=video_bytes,
                timeout=240,
            )
            if up_resp.ok:
                break
            time.sleep(5 * (attempt + 1))
        if not up_resp or not up_resp.ok:
            raise RuntimeError(f"Instagram video aktarım hatası ({up_resp.status_code}): {up_resp.text[:400]}")
        return up_resp.json()["id"]

    def fetch_metrics(self, external_id: str) -> dict:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "statistics", "id": external_id},
            headers=self._headers(),
            timeout=30,
        )
        if not resp.ok or not resp.json().get("items"):
            return {}
        stats = resp.json()["items"][0].get("statistics", {})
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
        items = []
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
        """YouTube videosunun altina ilk yorumu (CTA/link) birakir."""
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
            raise RuntimeError(f"YouTube ilk yorum hatasi ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")


class InstagramPublisher:
    name = "instagram"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.token = os.environ["META_ACCESS_TOKEN"].strip()
        self.ig_id = os.environ["IG_BUSINESS_ID"].strip()
        self.version = os.environ.get("META_GRAPH_VERSION", "v22.0").strip() or "v22.0"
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
        full_caption = f"{caption.strip()}\n\n{' '.join(hashtags)}".strip()
        file_size = video_path.stat().st_size

        # Meta resumable upload — harici hosting gerektirmez, repo Private kalır.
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
        creation_id = container["id"]
        upload_uri = container["uri"]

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

        # İşlenme durumunu bekle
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
        items = []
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
        """Instagram gonderisinin altina ilk yorumu (CTA/hashtag) birakir."""
        resp = requests.post(
            f"{self.base}/{external_id}/comments",
            data={"message": text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Instagram ilk yorum hatasi ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")


    def _upload_temp_image(self, image_path: Path) -> str:
        p = Path(image_path)
        errors = []
        # 1) litterbox.catbox.moe
        try:
            with open(p, "rb") as f:
                resp = requests.post(
                    "https://litterbox.catbox.moe/resources/internals/api.php",
                    data={"reqtype": "fileupload", "time": "1h"},
                    files={"fileToUpload": (p.name, f, "image/png")},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=60,
                )
            if resp.ok and resp.text.strip().startswith("http"):
                return resp.text.strip()
            errors.append(f"litterbox({resp.status_code})")
        except Exception as e:
            errors.append(f"litterbox({e})")

        # 2) catbox.moe (fallback)
        try:
            with open(p, "rb") as f:
                resp = requests.post(
                    "https://catbox.moe/user/api.php",
                    data={"reqtype": "fileupload"},
                    files={"fileToUpload": (p.name, f, "image/png")},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=60,
                )
            if resp.ok and resp.text.strip().startswith("http"):
                return resp.text.strip()
            errors.append(f"catbox({resp.status_code})")
        except Exception as e:
            errors.append(f"catbox({e})")

        # 3) tmpfiles.org (fallback)
        try:
            with open(p, "rb") as f:
                resp = requests.post(
                    "https://tmpfiles.org/api/v1/upload",
                    files={"file": (p.name, f, "image/png")},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=60,
                )
            if resp.ok:
                url = resp.json().get("data", {}).get("url", "")
                if url.startswith("http"):
                    return url.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
            errors.append(f"tmpfiles({resp.status_code})")
        except Exception as e:
            errors.append(f"tmpfiles({e})")

        raise RuntimeError("Gecici gorsel yukleme hatasi: " + ", ".join(errors))


    def publish_carousel(self, image_paths: list[Path], caption: str, hashtags: list[str]) -> str:
        if len(image_paths) < 2:
            raise RuntimeError("Instagram carousel için en az 2 görsel gerekir.")
        full_caption = f"{caption.strip()}\n\n{' '.join(hashtags)}".strip()

        child_ids = []
        for img_path in image_paths[:10]:
            img_url = self._upload_temp_image(img_path)
            c_resp = requests.post(
                f"{self.base}/{self.ig_id}/media",
                data={
                    "image_url": img_url,
                    "is_carousel_item": "true",
                    "access_token": self.token,
                },
                timeout=60,
            )
            if not c_resp.ok:
                raise RuntimeError(f"IG carousel item hatası ({c_resp.status_code}): {c_resp.text[:300]}")
            child_ids.append(c_resp.json()["id"])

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
            raise RuntimeError(f"IG carousel container hatası ({parent_resp.status_code}): {parent_resp.text[:300]}")
        creation_id = parent_resp.json()["id"]

        pub_resp = requests.post(
            f"{self.base}/{self.ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
            timeout=60,
        )
        if not pub_resp.ok:
            raise RuntimeError(f"IG carousel publish hatası ({pub_resp.status_code}): {pub_resp.text[:300]}")
        return pub_resp.json()["id"]


    def publish_story(self, image_path: Path) -> str:
        """9:16 dikey gorseli Instagram Story olarak paylasir."""
        img_url = self._upload_temp_image(image_path)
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
            raise RuntimeError(f"IG story container hatasi ({c_resp.status_code}): {c_resp.text[:300]}")
        creation_id = c_resp.json()["id"]

        pub_resp = requests.post(
            f"{self.base}/{self.ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
            timeout=60,
        )
        if not pub_resp.ok:
            raise RuntimeError(f"IG story publish hatasi ({pub_resp.status_code}): {pub_resp.text[:300]}")
        return pub_resp.json()["id"]


class FacebookPublisher:
    name = "facebook"
    supports_comments = True
    is_video = True

    def __init__(self) -> None:
        self.token = (os.environ.get("FB_PAGE_ACCESS_TOKEN") or os.environ["META_ACCESS_TOKEN"]).strip()
        self.page_id = os.environ["FB_PAGE_ID"].strip()
        self.version = os.environ.get("META_GRAPH_VERSION", "v22.0").strip() or "v22.0"
        self.base = f"https://graph.facebook.com/{self.version}"

    def publish_video(self, video_path: Path, title: str, caption: str, hashtags: list[str]) -> str:
        full_desc = f"{caption.strip()}\n\n{' '.join(hashtags)}".strip()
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
        items = []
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
        """Facebook gonderisinin altina ilk yorumu (CTA/link) birakir."""
        resp = requests.post(
            f"{self.base}/{external_id}/comments",
            data={"message": text, "access_token": self.token},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"Facebook ilk yorum hatasi ({resp.status_code}): {resp.text[:300]}")
        return resp.json().get("id", "")


    def publish_story(self, image_path: Path) -> str:
        """9:16 dikey gorseli Facebook Page Story olarak paylasir."""
        with open(image_path, "rb") as f:
            up_resp = requests.post(
                f"{self.base}/{self.page_id}/photos",
                data={"published": "false", "access_token": self.token},
                files={"source": (image_path.name, f, "image/jpeg")},
                timeout=60,
            )
        if not up_resp.ok:
            raise RuntimeError(f"FB story photo upload hatasi ({up_resp.status_code}): {up_resp.text[:300]}")
        photo_id = up_resp.json()["id"]

        st_resp = requests.post(
            f"{self.base}/{self.page_id}/photo_stories",
            data={"photo_id": photo_id, "access_token": self.token},
            timeout=60,
        )
        if not st_resp.ok:
            raise RuntimeError(f"FB story publish hatasi ({st_resp.status_code}): {st_resp.text[:300]}")
        return st_resp.json().get("post_id") or st_resp.json().get("id") or photo_id


class LinkedInPublisher:
    name = "linkedin"
    supports_comments = False
    is_video = False

    def __init__(self) -> None:
        self.token = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()
        self.author_urn = os.environ["LINKEDIN_PERSON_URN"].strip()
        self.api_version = os.environ.get("LINKEDIN_API_VERSION", "").strip()

    def publish_text(self, text: str, hashtags: list[str]) -> str:
        if not self.api_version:
            raise RuntimeError("LINKEDIN_API_VERSION secret değeri eksik (YYYYMM formatında aktif sürüm girilmeli).")
        body = f"{text.strip()}\n\n{' '.join(hashtags)}".strip()
        resp = requests.post(
            "https://api.linkedin.com/rest/posts",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "LinkedIn-Version": self.api_version,
                "X-Restli-Protocol-Version": "2.0.0",
            },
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
        if not self.api_version:
            raise RuntimeError("LINKEDIN_API_VERSION secret değeri eksik (YYYYMM formatında aktif sürüm girilmeli).")
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "LinkedIn-Version": self.api_version,
            "X-Restli-Protocol-Version": "2.0.0",
        }
        # 1. Yükleme oturumu başlat
        init_resp = requests.post(
            "https://api.linkedin.com/rest/documents?action=initializeUpload",
            headers=headers,
            json={"initializeUploadRequest": {"owner": self.author_urn}},
            timeout=30,
        )
        if not init_resp.ok:
            raise RuntimeError(f"LinkedIn document init hatası ({init_resp.status_code}): {init_resp.text[:300]}")
        val = init_resp.json()["value"]
        upload_url = val["uploadUrl"]
        doc_urn = val["document"]

        # 2. PDF dosyasını yükle
        pdf_bytes = Path(pdf_path).read_bytes()
        put_resp = requests.put(
            upload_url,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/pdf"},
            data=pdf_bytes,
            timeout=90,
        )
        if not put_resp.ok:
            raise RuntimeError(f"LinkedIn PDF upload hatası ({put_resp.status_code}): {put_resp.text[:300]}")

        # 3. Carousel / Document gönderisi olarak yayınla
        body = f"{text.strip()}\n\n{' '.join(hashtags)}".strip()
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




def get_enabled_publishers() -> dict:
    publishers = {}
    if all(os.environ.get(k, "").strip() for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
        publishers["youtube"] = YouTubePublisher()
    if all(os.environ.get(k, "").strip() for k in ("META_ACCESS_TOKEN", "IG_BUSINESS_ID")):
        publishers["instagram"] = InstagramPublisher()
    if os.environ.get("FB_PAGE_ID", "").strip() and (
        os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip() or os.environ.get("META_ACCESS_TOKEN", "").strip()
    ):
        publishers["facebook"] = FacebookPublisher()
    if all(os.environ.get(k, "").strip() for k in ("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION")):
        publishers["linkedin"] = LinkedInPublisher()
    if os.environ.get("TIKTOK_ACCESS_TOKEN", "").strip():
        publishers["tiktok"] = TikTokPublisher()
    return publishers

class TikTokPublisher:
    def fetch_metrics(self, external_id: str) -> dict:
        return {}

    name = "tiktok"
    supports_comments = False
    is_video = True
    BASE_URL = "https://open.tiktokapis.com/v2"

    def __init__(self) -> None:
        self.client_key = os.getenv("TIKTOK_CLIENT_KEY", "").strip()
        self.client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
        self.access_token = os.getenv("TIKTOK_ACCESS_TOKEN", "").strip()
        self.refresh_token = os.getenv("TIKTOK_REFRESH_TOKEN", "").strip()

    def refresh_access_token(self) -> dict:
        """Refresh token kullanarak yeni bir access_token alır."""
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

    def publish_video(self, video_path, title="", caption="", hashtags=None, **kwargs):
        tags = " ".join(
            f"#{t.lstrip('#')}" for t in (hashtags or [])
        )
        full_caption = f"{title} {caption} {tags}".strip()
        res = self.upload_video(str(video_path), full_caption, direct_post=False)
        return res.get("publish_id", res)

    def upload_video(
        self,
        video_path: str,
        title: str,
        direct_post: bool = False,
        privacy_level: str = "SELF_ONLY",
    ) -> dict:
        """
        Yerel bir MP4 dosyasını TikTok'a yükler (FILE_UPLOAD).
        direct_post=False -> Taslak (Inbox/Draft) olarak yükler.
        direct_post=True  -> Doğrudan profile yayınlar (Sandbox'ta genelde SELF_ONLY önerilir).
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video dosyası bulunamadı: {video_path}")

        video_size = os.path.getsize(video_path)
        endpoint = (
            f"{self.BASE_URL}/post/publish/video/init/"
            if direct_post
            else f"{self.BASE_URL}/post/publish/inbox/video/init/"
        )

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

        body = {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": video_size,
                "chunk_size": video_size,
                "total_chunk_count": 1,
            }
        }
        if direct_post:
            body["post_info"] = {
                "title": title[:2200],
                "privacy_level": privacy_level,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            }

        init_resp = requests.post(endpoint, headers=headers, json=body, timeout=30)
        init_resp.raise_for_status()
        init_data = init_resp.json()

        upload_url = init_data["data"]["upload_url"]
        publish_id = init_data["data"]["publish_id"]

        with open(video_path, "rb") as f:
            video_bytes = f.read()

        upload_headers = {
            "Content-Type": "video/mp4",
            "Content-Length": str(video_size),
            "Content-Range": f"bytes 0-{video_size - 1}/{video_size}",
        }
        upload_resp = requests.put(
            upload_url, headers=upload_headers, data=video_bytes, timeout=120
        )
        upload_resp.raise_for_status()

        return {
            "status": "uploaded",
            "publish_id": publish_id,
            "mode": "direct_post" if direct_post else "draft_inbox",
        }
