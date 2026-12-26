from __future__ import annotations

import copy
import os
from typing import Iterable

import main as main_module

from core.analytics_optimizer import init_db
from core.comment_responder import follow_up_pending_leads, process_comments
from core.content_factory import enhance_linkedin_post, enhance_video_package
from core.content_ops import (
    collect_winner_topics,
    enrich_content_package,
    refresh_memory_snapshot,
)
from core.growth_command_center import build_growth_command_center, write_growth_command_center
from core.intelligence_suite import (
    build_content_mix,
    build_radar_bundle,
    recent_winner_topics,
    store_memory,
)
from core.lead_router import triage_latest_comments
from core.publishers import get_enabled_publishers
from core.status_dashboard import write_status_dashboard
from core.weekly_digest import schedule_weekly_digest_if_due, send_weekly_telegram_summary_if_due

from main import (
    collect_stats,
    load_brand,
    plan_daily_posts,
    publish_due_posts,
    recover_failed_posts,
    write_status_report,
)

VIDEO_PLATFORMS = ["youtube", "instagram", "facebook", "tiktok"]
TEXT_PLATFORMS = ["linkedin"]
DAILY_VIDEO_CAP = 4
DAILY_LINKEDIN_CAP = 1

PLATFORM_SECRET_REQUIREMENTS: dict[str, list[str]] = {
    "youtube": ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"],
    "instagram": ["META_ACCESS_TOKEN", "IG_BUSINESS_ID"],
    "facebook": ["FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN"],
    "linkedin": ["LINKEDIN_ACCESS_TOKEN", "LINKEDIN_PERSON_URN", "LINKEDIN_API_VERSION"],
    "tiktok": ["TIKTOK_ACCESS_TOKEN"],
}

_CURRENT_RADAR: dict = {}
_CURRENT_WINNERS: list[str] = []
_CURRENT_CONTENT_MIX: dict = {}
_CURRENT_GROWTH_PLAN: dict = {}
_PATCHED = False


def _clone_brand(brand: dict) -> dict:
    return copy.deepcopy(brand)


def _normalize_enabled(platforms: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for platform in platforms:
        if platform not in seen:
            seen.append(platform)
    return seen


def _apply_daily_limits(brand: dict, limits: dict[str, int]) -> dict:
    cloned = _clone_brand(brand)
    schedule = cloned.setdefault("posting_schedule", {})
    schedule["daily_limits"] = limits
    return cloned


def _split_quota(platforms: list[str], total: int) -> dict[str, int]:
    if not platforms or total <= 0:
        return {}

    # Fast-mode safety: if the total cap is smaller than the number of platforms,
    # never force 1 post to every platform. Give the cap to the first N platforms
    # and keep the rest at 0 so the total stays exact.
    if total < len(platforms):
        quotas: dict[str, int] = {}
        for index, platform in enumerate(platforms):
            quotas[platform] = 1 if index < total else 0
        return quotas

    base = total // len(platforms)
    remainder = total % len(platforms)
    quotas: dict[str, int] = {}
    for index, platform in enumerate(platforms):
        quotas[platform] = base + (1 if index < remainder else 0)

    current_total = sum(quotas.values())
    while current_total > total:
        for platform in reversed(platforms):
            if current_total <= total:
                break
            if quotas[platform] > 0:
                quotas[platform] -= 1
                current_total -= 1
    return quotas


def _print_health(enabled: list[str]) -> None:
    if not enabled:
        print("[Health] Aktif platform yok. Önce GitHub Secrets ve hesap bağlantılarını tamamla.")
        return

    print("[Health] Platform durumu:")
    for platform in enabled:
        required = PLATFORM_SECRET_REQUIREMENTS.get(platform, [])
        missing = [key for key in required if not os.environ.get(key, "").strip()]
        if missing:
            print(f"  - {platform}: eksik -> {', '.join(missing)}")
        else:
            print(f"  - {platform}: hazır")


def _patch_generation_helpers() -> None:
    global _PATCHED
    if _PATCHED:
        return

    original_video = main_module.generate_b2b_video_package
    original_linkedin = main_module.generate_linkedin_post

    def wrapped_video(*args, **kwargs):
        package = original_video(*args, **kwargs)
        brand = kwargs.get("brand_memory") or (args[0] if args else {})
        platform = kwargs.get("platform") or (args[3] if len(args) > 3 else "instagram")
        package = enhance_video_package(package, platform=platform, brand_memory=brand)
        package = enrich_content_package(
            package,
            platform=platform,
            brand_memory=brand,
            radar=_CURRENT_RADAR,
            winner_topics=_CURRENT_WINNERS,
        )
        return package

    def wrapped_linkedin(*args, **kwargs):
        package = original_linkedin(*args, **kwargs)
        brand = kwargs.get("brand_memory") or (args[0] if args else {})
        package = enhance_linkedin_post(package, brand_memory=brand)
        package = enrich_content_package(
            package,
            platform="linkedin",
            brand_memory=brand,
            radar=_CURRENT_RADAR,
            winner_topics=_CURRENT_WINNERS,
        )
        return package

    wrapped_video._velrix_patched = True  # type: ignore[attr-defined]
    wrapped_linkedin._velrix_patched = True  # type: ignore[attr-defined]
    main_module.generate_b2b_video_package = wrapped_video
    main_module.generate_linkedin_post = wrapped_linkedin
    _PATCHED = True


def _build_cycle_radar(brand: dict, enabled: list[str], growth_plan: dict | None = None) -> None:
    global _CURRENT_RADAR, _CURRENT_WINNERS, _CURRENT_CONTENT_MIX, _CURRENT_GROWTH_PLAN
    _CURRENT_CONTENT_MIX = build_content_mix(enabled)
    _CURRENT_WINNERS = collect_winner_topics(limit=12) or recent_winner_topics(limit=10)
    _CURRENT_RADAR = build_radar_bundle(brand, enabled)
    _CURRENT_RADAR["content_mix"] = _CURRENT_CONTENT_MIX
    _CURRENT_RADAR["winner_topics"] = _CURRENT_WINNERS
    _CURRENT_GROWTH_PLAN = growth_plan or {}
    _CURRENT_RADAR["growth_plan"] = _CURRENT_GROWTH_PLAN

    caps = _CURRENT_GROWTH_PLAN.get("caps") or {}
    _CURRENT_RADAR["content_policy"] = {
        "daily_video_cap": int(caps.get("video_daily_cap", DAILY_VIDEO_CAP) or DAILY_VIDEO_CAP),
        "daily_linkedin_cap": int(caps.get("linkedin_daily_cap", DAILY_LINKEDIN_CAP) or DAILY_LINKEDIN_CAP),
        "story_after_video": True,
        "carousel_after_video": True,
        "retention_focus": ["first_2s", "midpoint", "completion", "cta"],
        "mode": _CURRENT_GROWTH_PLAN.get("mode", "steady"),
        "best_platform": _CURRENT_GROWTH_PLAN.get("best_platform", "instagram"),
        "priority_platforms": _CURRENT_GROWTH_PLAN.get("priority_platforms", enabled),
    }
    store_memory(
        {
            "brand_name": brand.get("brand_name", ""),
            "enabled_platforms": enabled,
            "radar": _CURRENT_RADAR,
            "content_mix": _CURRENT_CONTENT_MIX,
            "winner_topics": _CURRENT_WINNERS,
            "growth_plan": _CURRENT_GROWTH_PLAN,
            "updated_at": _CURRENT_RADAR.get("timestamp"),
        }
    )


def run_cycle() -> None:
    init_db()
    brand = load_brand()
    publishers = get_enabled_publishers()
    enabled = _normalize_enabled(publishers.keys())

    print(f"[Autopilot] Aktif platformlar: {enabled or 'Hiçbiri (önce GitHub Secrets eklenmeli)'}")
    _print_health(enabled)
    if not enabled:
        write_status_report([])
        return

    growth_plan = build_growth_command_center(brand, enabled)
    write_growth_command_center(brand, enabled)
    _build_cycle_radar(brand, enabled, growth_plan)
    _patch_generation_helpers()

    schedule_weekly_digest_if_due(brand, enabled)
    send_weekly_telegram_summary_if_due()
    recover_failed_posts()

    try:
        follow_up_pending_leads()
    except Exception as exc:
        print(f"[Autopilot] Lead follow-up atlandı: {exc}")

    video_platforms = [platform for platform in VIDEO_PLATFORMS if platform in enabled]
    text_platforms = [platform for platform in TEXT_PLATFORMS if platform in enabled]

    video_cap = int((growth_plan.get("caps") or {}).get("video_daily_cap", DAILY_VIDEO_CAP) or DAILY_VIDEO_CAP)
    text_cap = int((growth_plan.get("caps") or {}).get("linkedin_daily_cap", DAILY_LINKEDIN_CAP) or DAILY_LINKEDIN_CAP)

    if video_platforms and video_cap > 0:
        video_limits = _split_quota(video_platforms, video_cap)
        video_brand = _apply_daily_limits(brand, video_limits)
        plan_daily_posts(
            video_brand,
            video_platforms,
            max_new_per_tick=sum(video_limits.values()),
        )

    if text_platforms and text_cap > 0:
        text_limits = {"linkedin": text_cap}
        text_brand = _apply_daily_limits(brand, text_limits)
        plan_daily_posts(
            text_brand,
            text_platforms,
            max_new_per_tick=text_cap,
        )

    publish_due_posts(brand, publishers)
    collect_stats(publishers)

    try:
        triage_latest_comments(brand, publishers)
    except Exception as exc:
        print(f"[Autopilot] Lead triage atlandı: {exc}")

    try:
        process_comments(brand, publishers)
    except Exception as exc:
        print(f"[Autopilot] Comment processing atlandı: {exc}")

    try:
        refresh_memory_snapshot(
            brand,
            _CURRENT_RADAR,
            enabled_platforms=enabled,
            winner_topics=_CURRENT_WINNERS,
            content_mix=_CURRENT_CONTENT_MIX,
        )
    except Exception as exc:
        print(f"[Autopilot] Memory refresh atlandı: {exc}")

    write_growth_command_center(brand, enabled)
    write_status_dashboard()
    write_status_report(enabled)


if __name__ == "__main__":
    run_cycle()
