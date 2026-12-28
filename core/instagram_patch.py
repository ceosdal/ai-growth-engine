from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

import requests


def _pick_url(value: object) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        text = value.strip().strip('"\'<>')
        if text.startswith("http"):
            return text
        match = re.search(r"https?://[^\s\"'<>]+", text)
        return match.group(0).rstrip(".,);]}") if match else ""
    if isinstance(value, dict):
        for key in ("url", "link", "download_url", "direct_url", "file", "data"):
            picked = _pick_url(value.get(key))
            if picked:
                return picked
        for nested in value.values():
            picked = _pick_url(nested)
            if picked:
                return picked
        return ""
    if isinstance(value, (list, tuple)):
        for item in value:
            picked = _pick_url(item)
            if picked:
                return picked
        return ""
    return ""


def _normalize_tmpfiles_url(url: str) -> str:
    url = url.strip()
    if url.startswith("http://tmpfiles.org/"):
        return url.replace("http://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
    if url.startswith("https://tmpfiles.org/"):
        return url.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
    return url


def _validate_public_url(url: str) -> bool:
    if not url.startswith("http"):
        return False
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = requests.head(url, headers=headers, timeout=20, allow_redirects=True)
        if 200 <= resp.status_code < 400:
            return True
    except Exception:
        pass
    try:
        resp = requests.get(url, headers=headers, timeout=20, stream=True, allow_redirects=True)
        return 200 <= resp.status_code < 400
    except Exception:
        return False


def _upload_temp_image_candidates(self, image_path: Path) -> list[str]:
    image_path = Path(image_path)
    fname = image_path.name
    try:
        from PIL import Image
        import io

        with Image.open(image_path) as im:
            rgb = im.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=94, optimize=True)
            jpg_bytes = buf.getvalue()
            fname = f"{image_path.stem}.jpg"
    except Exception:
        jpg_bytes = image_path.read_bytes()
        if not fname.lower().endswith((".jpg", ".jpeg")):
            fname = f"{image_path.stem}.jpg"

    uploaders: Iterable[tuple[str, str, dict | None]] = (
        ("catbox", "https://catbox.moe/user/api.php", {"reqtype": "fileupload"}),
        ("litterbox", "https://litterbox.catbox.moe/resources/internals/api.php", {"reqtype": "fileupload", "time": "1h"}),
        ("tmpfiles", "https://tmpfiles.org/api/v1/upload", None),
        ("0x0", "https://0x0.st", None),
    )

    errors: list[str] = []
    headers = {"User-Agent": "Mozilla/5.0"}
    session = requests.Session()

    for name, url, form in uploaders:
        for _attempt in range(2):
            try:
                if name in {"tmpfiles", "0x0"}:
                    resp = session.post(
                        url,
                        files={"file": (fname, jpg_bytes, "image/jpeg")},
                        headers=headers,
                        timeout=60,
                    )
                else:
                    resp = session.post(
                        url,
                        data=form,
                        files={"fileToUpload": (fname, jpg_bytes, "image/jpeg")},
                        headers=headers,
                        timeout=60,
                    )

                if not resp.ok:
                    errors.append(f"{name}({resp.status_code})")
                    continue

                url_text = _pick_url(resp.text)
                if name == "tmpfiles":
                    try:
                        payload = resp.json()
                    except Exception:
                        payload = {}
                    url_text = _pick_url(payload) or url_text
                    url_text = _normalize_tmpfiles_url(url_text)

                if url_text:
                    url_text = _normalize_tmpfiles_url(url_text)
                    if _validate_public_url(url_text):
                        return [url_text]
                    errors.append(f"{name}(unreachable)")
                else:
                    errors.append(f"{name}(invalid-response)")
            except Exception as exc:
                errors.append(f"{name}({exc})")

    raise RuntimeError("Gecici gorsel yukleme hatasi: " + ", ".join(errors[-8:]))


def apply_patch() -> None:
    if os.getenv("VELRIX_DISABLE_SITECUSTOMIZE", "").strip().lower() in {"1", "true", "yes"}:
        return
    try:
        from core import publishers as _publishers
    except Exception:
        return
    if hasattr(_publishers, "InstagramPublisher"):
        _publishers.InstagramPublisher._upload_temp_image_candidates = _upload_temp_image_candidates  # type: ignore[attr-defined]
        _publishers.InstagramPublisher._upload_temp_image = lambda self, image_path: self._upload_temp_image_candidates(image_path)[0]  # type: ignore[attr-defined]


apply_patch()
