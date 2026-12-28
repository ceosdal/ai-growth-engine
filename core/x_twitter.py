from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


class XTwitterPublisher:
    name = "x"

    def __init__(self) -> None:
        self.client_id = _env("X_CLIENT_ID")
        self.client_secret = _env("X_CLIENT_SECRET")
        self.access_token = _env("X_ACCESS_TOKEN")
        self.refresh_token = _env("X_REFRESH_TOKEN")
        self.rotated = False

    def _refresh(self) -> None:
        if not (self.client_id and self.client_secret and self.refresh_token):
            raise RuntimeError("X OAuth2 refresh bilgileri eksik.")
        basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode("ascii")).decode("ascii")
        r = requests.post(
            "https://api.x.com/2/oauth2/token",
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "refresh_token", "refresh_token": self.refresh_token},
            timeout=30,
        )
        if not r.ok:
            raise RuntimeError(f"X token yenileme hatasi ({r.status_code}): {r.text[:240]}")
        data = r.json()
        new_at = str(data.get("access_token") or "").strip()
        new_rt = str(data.get("refresh_token") or "").strip()
        if not new_at:
            raise RuntimeError("X yenileme yanitinda access_token yok.")
        self.access_token = new_at
        if new_rt:
            self.refresh_token = new_rt
        self.rotated = True

        if Path("/tmp").is_dir():
            tmp_path = Path("/tmp/x_new_tokens.json")
            tmp_path.write_text(
                json.dumps({"access_token": self.access_token, "refresh_token": self.refresh_token}),
                encoding="utf-8",
            )
            try:
                os.chmod(tmp_path, 0o600)
            except Exception:
                pass
        print("[X] Access token yenilendi ve rotasyon dosyasi yazildi.")

    def _post_tweet(self, text: str) -> requests.Response:
        return requests.post(
            "https://api.x.com/2/tweets",
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
            json={"text": text},
            timeout=30,
        )

    def publish_text(self, text: str, hashtags: list[str]) -> tuple[str, str]:
        tags = " ".join(hashtags[:2]).strip()
        body = f"{text.strip()} {tags}".strip()
        if len(body) > 275:
            body = body[:272].rstrip() + "..."
        if not self.access_token:
            self._refresh()
        r = self._post_tweet(body)
        if r.status_code == 401 and self.refresh_token:
            self._refresh()
            r = self._post_tweet(body)
        if not r.ok:
            raise RuntimeError(f"X yayin hatasi ({r.status_code}): {r.text[:240]}")
        tid = str(((r.json().get("data") or {}).get("id")) or "ok")
        return tid, f"https://x.com/i/web/status/{tid}"