from __future__ import annotations

import os
import requests


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


class TelegramNotifier:
    def __init__(self) -> None:
        self.token = _env("TELEGRAM_BOT_TOKEN")
        self.chat_id = _env("TELEGRAM_CHAT_ID")

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.chat_id)

    def send(self, text: str) -> bool:
        if not self.enabled:
            return False
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={"chat_id": self.chat_id, "text": text[:3950], "disable_web_page_preview": True},
                timeout=20,
            )
            return bool(r.ok)
        except Exception:
            return False