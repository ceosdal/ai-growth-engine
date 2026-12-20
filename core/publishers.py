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
        with open(video_path, "rb") as f:
            up_resp = requests.put(
                upload_url,
                headers={"Content-Type": "video/mp4", "Content-Length": str(file_size)},
                data=f,
                timeout=300,
            )
        if not up_resp.ok:
            raise RuntimeError(f"YouTube video yükleme hatası ({up_resp.status_code}): {up_resp.text[:400]}")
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
    return publishers