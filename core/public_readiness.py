from __future__ import annotations

import json
import os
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

REPORT_PATH = Path("data/readiness_report.json")
TEXT_REPORT_PATH = Path("data/readiness_report.md")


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


def _disabled_platforms() -> set[str]:
    return {item.strip().lower() for item in _env("DISABLED_PLATFORMS").split(",") if item.strip()}


def _enabled_publishers() -> list[str]:
    enabled: list[str] = []
    disabled = _disabled_platforms()
    for platform, required_keys in CRITICAL_PUBLISHER_SETS.items():
        if platform in disabled:
            continue
        if all(_env(key) for key in required_keys):
            enabled.append(platform)
    return enabled


def _missing_by_platform() -> dict[str, list[str]]:
    disabled = _disabled_platforms()
    missing_by_platform: dict[str, list[str]] = {}
    for platform, required_keys in CRITICAL_PUBLISHER_SETS.items():
        if platform in disabled:
            continue
        missing = [key for key in required_keys if not _env(key)]
        if missing:
            missing_by_platform[platform] = missing
    return missing_by_platform


def build_report() -> dict[str, Any]:
    brand = _load_brand_memory()
    defaults_used = {key: (_env(key, default) or default) for key, default in PUBLIC_DEFAULTS.items()}
    disabled = sorted(_disabled_platforms())
    enabled = _enabled_publishers()
    missing_by_platform = _missing_by_platform()

    report = {
        "brand_name": brand.get("brand_name", "Velrix AI"),
        "enabled_publishers": enabled,
        "disabled_publishers": disabled,
        "missing_by_platform": missing_by_platform,
        "defaults_used": defaults_used,
        "optional_analytics_present": [key for key in OPTIONAL_ANALYTICS_KEYS if _env(key)],
        "video_rules": brand.get("video_rules", {}),
        "posting_schedule": brand.get("posting_schedule", {}),
        "cta_policy": brand.get("cta_policy", {}),
        "quality_policy": brand.get("quality_policy", {}),
        "ready": bool(enabled),
    }
    return report


def _render_text_report(report: dict[str, Any]) -> str:
    lines = ["[Velrix] Public readiness report"]
    lines.append(f"- Brand: {report.get('brand_name', 'Velrix AI')}")
    lines.append(f"- Enabled publishers: {report.get('enabled_publishers', []) or 'none'}")
    if report.get("disabled_publishers"):
        lines.append(f"- Disabled publishers: {report['disabled_publishers']}")

    lines.append("- Public defaults:")
    for key, value in (report.get("defaults_used") or {}).items():
        lines.append(f"  - {key} = {value}")

    missing_by_platform = report.get("missing_by_platform") or {}
    if missing_by_platform:
        lines.append("- Missing secrets:")
        for platform, missing in missing_by_platform.items():
            lines.append(f"  - {platform}: {', '.join(missing)}")
    else:
        lines.append("- Missing secrets: none")

    optional = report.get("optional_analytics_present") or []
    lines.append(f"- Optional analytics keys present: {optional or 'none'}")

    video_rules = report.get("video_rules") or {}
    if video_rules:
        lines.append("- Video rules:")
        lines.append(f"  - target_duration_sec: {video_rules.get('target_duration_sec')}")
        lines.append(f"  - max_duration_sec: {video_rules.get('max_duration_sec')}")
        lines.append(f"  - hook_window_sec: {video_rules.get('hook_window_sec')}")
        lines.append(f"  - scenes_max: {video_rules.get('scenes_max')}")

    quality_policy = report.get("quality_policy") or {}
    if quality_policy:
        lines.append("- Quality policy:")
        for key, value in quality_policy.items():
            lines.append(f"  - {key}: {value}")

    return "\n".join(lines) + "\n"


def write_report_files(report: dict[str, Any]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    TEXT_REPORT_PATH.write_text(_render_text_report(report), encoding="utf-8")


def print_report(report: dict[str, Any]) -> None:
    print(_render_text_report(report), end="")


def main() -> int:
    report = build_report()
    write_report_files(report)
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
