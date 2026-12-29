from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import TZ_TR, load_config


def _now() -> str:
    return datetime.now(TZ_TR).isoformat()


def _stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha12(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@dataclass(slots=True)
class ApexMemory:
    path: Path
    data: dict[str, Any] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    @classmethod
    def load(cls, path: Path | None = None) -> "ApexMemory":
        cfg = load_config()
        resolved = path or cfg.paths.memory_path
        raw: dict[str, Any] = {}
        if resolved.exists():
            try:
                parsed = json.loads(resolved.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    raw = parsed
            except Exception:
                raw = {}
        mem = cls(path=resolved, data=raw)
        mem._migrate()
        return mem

    def _migrate(self) -> None:
        with self._lock:
            d = self.data if isinstance(self.data, dict) else {}
            d.setdefault("schema_version", 2)
            d.setdefault("created_at", _now())
            d["updated_at"] = _now()
            for key, default in [
                ("last_run", ""),
                ("last_publish_at", ""),
                ("last_package_id", ""),
                ("topic_history", []),
                ("used_topics", []),
                ("used_hooks", []),
                ("used_hashes", []),
                ("used_stock_video_ids", []),
                ("published_files", []),
                ("published_map", {}),
                ("top_insights", []),
                ("notes", []),
            ]:
                d.setdefault(key, default)
            if not isinstance(d["topic_history"], list):
                d["topic_history"] = []
            if not isinstance(d["published_map"], dict):
                d["published_map"] = {}
            self.data = d
            self.save()

    def save(self) -> None:
        with self._lock:
            self.data["updated_at"] = _now()
            _atomic_write_json(self.path, self.data)

    def mark_run(self, package_id: str | None = None) -> None:
        with self._lock:
            self.data["last_run"] = _now()
            if package_id:
                self.data["last_package_id"] = package_id
            self.save()

    def mark_publish(self, package_id: str | None = None) -> None:
        with self._lock:
            self.data["last_publish_at"] = _now()
            if package_id:
                self.data["last_package_id"] = package_id
            self.save()

    def package_signature(self, package: dict[str, Any]) -> str:
        key = {
            "topic": package.get("topic", ""),
            "hook": package.get("hook", ""),
            "pillar": package.get("pillar", ""),
            "format": package.get("format", ""),
        }
        return _sha12(_stable_json(key))

    def recent_topics(self, limit: int = 50) -> list[dict[str, Any]]:
        history = self.data.get("topic_history") or []
        return history[-limit:] if isinstance(history, list) else []

    def top_insights(self, limit: int = 5) -> list[dict[str, Any]]:
        items = self.data.get("top_insights") or []
        return items[:limit] if isinstance(items, list) else []

    def save_top_insights(self, items: list[dict[str, Any]]) -> None:
        with self._lock:
            self.data["top_insights"] = items[:10]
            self.save()

    def topic_blacklist(self, limit: int = 50) -> set[str]:
        items: set[str] = set()
        for row in self.recent_topics(limit):
            for key in ("topic", "hook", "title"):
                value = str(row.get(key, "")).strip().lower()
                if value:
                    items.add(value)
        return items

    def record_generated(self, package: dict[str, Any]) -> str:
        with self._lock:
            signature = self.package_signature(package)
            row = {
                "package_id": package.get("package_id", ""),
                "signature": signature,
                "topic": package.get("topic", ""),
                "hook": package.get("hook", ""),
                "title": package.get("title", ""),
                "pillar": package.get("pillar", ""),
                "format": package.get("format", ""),
                "created_at": _now(),
                "hash": _sha12(_stable_json(package)),
            }
            history = self.data.setdefault("topic_history", [])
            history.append(row)
            self.data["topic_history"] = history[-500:]
            for key, val in (
                ("used_topics", package.get("topic", "")),
                ("used_hooks", package.get("hook", "")),
                ("used_hashes", row["hash"]),
            ):
                arr = self.data.setdefault(key, [])
                sval = str(val).strip()
                if sval and sval not in arr:
                    arr.append(sval)
            self.data.setdefault("published_map", {}).setdefault(signature, {})
            self.save()
            return signature

    def record_platform_result(
        self,
        signature: str,
        platform: str,
        *,
        status: str,
        external_id: str = "",
        url: str = "",
        error: str = "",
    ) -> None:
        with self._lock:
            pm = self.data.setdefault("published_map", {})
            row = pm.setdefault(signature, {})
            prev = row.get(platform) or {}
            attempts = int(prev.get("attempts") or 0) + 1
            row[platform] = {
                "status": status,
                "external_id": external_id,
                "url": url,
                "error": error[:400],
                "attempts": attempts,
                "updated_at": _now(),
            }
            self.save()

    def is_published(self, signature: str, platform: str) -> bool:
        row = (self.data.get("published_map") or {}).get(signature) or {}
        return str((row.get(platform) or {}).get("status") or "") == "published"

    def record_note(self, note: str) -> None:
        with self._lock:
            notes = self.data.setdefault("notes", [])
            notes.append({"at": _now(), "note": note[:300]})
            self.data["notes"] = notes[-200:]
            self.save()
