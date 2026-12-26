from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

CRITICAL_PUBLISHER_SETS: dict[str, tuple[str, ...]] = {
    "youtube": ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"),
    "instagram": ("META_ACCESS_TOKEN", "IG_BUSINESS_ID"),
    "facebook": ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN"),
    "linkedin": ("LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION"),
    "tiktok": ("TIKTOK_ACCESS_TOKEN", "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
}

PUBLIC_DEFAULTS: dict[str, str] = {
    "YOUTUBE_PRIVACY_STATUS": "public",
    "TIKTOK_PRIVACY_LEVEL": "PUBLIC_TO_EVERYONE",
}

OPTIONAL_ANALYTICS_KEYS: tuple[str, ...] = (
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
)


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _load_brand_memory() -> dict[str, Any]:
    path = Path("brand_memory.json")
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _enabled_publishers() -> list[str]:
    enabled: list[str] = []
    for platform, required_keys in CRITICAL_PUBLISHER_SETS.items():
        if all(_env(key) for key in required_keys):
            enabled.append(platform)
    return enabled


def build_report() -> dict[str, Any]:
    brand = _load_brand_memory()
    missing_by_platform: dict[str, list[str]] = {}
    for platform, required_keys in CRITICAL_PUBLISHER_SETS.items():
        missing = [key for key in required_keys if not _env(key)]
        if missing:
            missing_by_platform[platform] = missing

    defaults_used = {
        key: (_env(key, default) or default)
        for key, default in PUBLIC_DEFAULTS.items()
    }

    report = {
        "brand_name": brand.get("brand_name", "Velrix AI"),
        "enabled_publishers": _enabled_publishers(),
        "missing_by_platform": missing_by_platform,
        "defaults_used": defaults_used,
        "optional_analytics_present": [key for key in OPTIONAL_ANALYTICS_KEYS if _env(key)],
        "video_rules": brand.get("video_rules", {}),
        "posting_schedule": brand.get("posting_schedule", {}),
    }
    return report


def print_report(report: dict[str, Any]) -> None:
    print("[Velrix] Public readiness report")
    print(f"- Brand: {report.get('brand_name', 'Velrix AI')}")
    print(f"- Enabled publishers: {report.get('enabled_publishers', []) or 'none'}")

    defaults_used = report.get("defaults_used") or {}
    print("- Public defaults:")
    for key, value in defaults_used.items():
        print(f"  - {key} = {value}")

    missing_by_platform = report.get("missing_by_platform") or {}
    if missing_by_platform:
        print("- Missing secrets:")
        for platform, missing in missing_by_platform.items():
            print(f"  - {platform}: {', '.join(missing)}")
    else:
        print("- Missing secrets: none")

    optional = report.get("optional_analytics_present") or []
    print(f"- Optional analytics keys present: {optional or 'none'}")

    video_rules = report.get("video_rules") or {}
    if video_rules:
        print("- Video rules:")
        print(f"  - target_duration_sec: {video_rules.get('target_duration_sec')}")
        print(f"  - max_duration_sec: {video_rules.get('max_duration_sec')}")
        print(f"  - hook_window_sec: {video_rules.get('hook_window_sec')}")
        print(f"  - scenes_max: {video_rules.get('scenes_max')}")


def main() -> int:
    report = build_report()
    print_report(report)

    if not report["enabled_publishers"]:
        print("[Velrix] No enabled publishers detected. Add the missing secrets before running autopilot.")
        return 1

    if report["missing_by_platform"]:
        print("[Velrix] Some platforms are incomplete. The autopilot can still run, but those platforms will stay disabled.")
        return 0

    print("[Velrix] All required publishers are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
