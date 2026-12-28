from __future__ import annotations

import os
from pathlib import Path

import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


class LinkedInPublisher:
    name = "linkedin"

    def __init__(self) -> None:
        self.token = _env("LINKEDIN_ACCESS_TOKEN")
        self.author_urn = _env("LINKEDIN_PERSON_URN")
        self.api_version = _env("LINKEDIN_API_VERSION")

    def _rest_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "LinkedIn-Version": self.api_version,
            "X-Restli-Protocol-Version": "2.0.0",
        }

    def _upload_rest_image(self, image_path: Path) -> str | None:
        if not self.api_version or not image_path.exists():
            return None
        try:
            init_r = requests.post(
                "https://api.linkedin.com/rest/images?action=initializeUpload",
                headers=self._rest_headers(),
                json={"initializeUploadRequest": {"owner": self.author_urn}},
                timeout=30,
            )
            if not init_r.ok:
                return None
            val = (init_r.json().get("value") or {})
            upload_url = val.get("uploadUrl")
            img_urn = val.get("image")
            if not (upload_url and img_urn):
                return None
            put_r = requests.put(
                upload_url,
                headers={"Authorization": f"Bearer {self.token}", "Content-Type": "image/png"},
                data=image_path.read_bytes(),
                timeout=90,
            )
            return str(img_urn) if put_r.ok else None
        except Exception:
            return None

    def publish_post(self, caption: str, hashtags: list[str], image_path: Path | None = None) -> str:
        body = f"{caption.strip()}\n\n{' '.join(hashtags[:5])}".strip()[:2900]

        if self.api_version:
            payload: dict = {
                "author": self.author_urn,
                "commentary": body,
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            }
            if image_path:
                img_urn = self._upload_rest_image(image_path)
                if img_urn:
                    payload["content"] = {"media": {"id": img_urn}}
            r = requests.post("https://api.linkedin.com/rest/posts", headers=self._rest_headers(), json=payload, timeout=45)
            if r.ok:
                return str(r.headers.get("x-restli-id") or "ok")

        # Fallback: classic v2 ugcPosts
        r2 = requests.post(
            "https://api.linkedin.com/v2/ugcPosts",
            headers={
                "Authorization": f"Bearer {self.token}",
                "X-Restli-Protocol-Version": "2.0.0",
                "Content-Type": "application/json",
            },
            json={
                "author": self.author_urn,
                "lifecycleState": "PUBLISHED",
                "specificContent": {
                    "com.linkedin.ugc.ShareContent": {
                        "shareCommentary": {"text": body},
                        "shareMediaCategory": "NONE",
                    }
                },
                "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
            },
            timeout=45,
        )
        if not r2.ok:
            raise RuntimeError(f"LinkedIn hatasi ({r2.status_code}): {r2.text[:240]}")
        return str(r2.headers.get("x-restli-id") or "ok")