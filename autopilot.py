from __future__ import annotations

import copy
import os
from typing import Iterable

import main as main_module

from core.analytics_optimizer import amplify_winning_posts, init_db
from core.comment_responder import follow_up_pending_leads, process_comments
from core.content_factory import enhance_linkedin_post, enhance_video_package
from core.intelligence_suite import (
    apply_quality_gate,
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
    if not platforms:
        return {}

    base = total // len(platforms)
    remainder = total % len(platforms)
    quotas: dict[str, int] = {}
    for index, platform in enumerate(platforms):
        quotas[platform] = max(1, base + (1 if index < remainder else 0))

    current_total = sum(quotas.values())
    while current_total > total:
        for platform in reversed(platforms):
            if current_total <= total:
                break
            if quotas[platform] > 1:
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
    if getattr(main_module.generate_b2b_video_package, "_velrix_patched", False):
        return

    original_video = main_module.generate_b2b_video_package
    original_linkedin = main_module.generate_linkedin_post

    def wrapped_video(*args, **kwargs):
        package = original_video(*args, **kwargs)
        brand = kwargs.get("brand_memory") or (args[0] if args else {})
        platform = kwargs.get("platform") or (args[3] if len(args) > 3 else "instagram")
        package = enhance_video_package(package, platform=platform, brand_memory=brand)
        return apply_quality_gate(package, platform=platform, brand_memory=brand, radar=_CURRENT_RADAR)

    def wrapped_linkedin(*args, **kwargs):
        package = original_linkedin(*args, **kwargs)
        brand = kwargs.get("brand_memory") or (args[0] if args else {})
        package = enhance_linkedin_post(package, brand_memory=brand)
        return apply_quality_gate(package, platform="linkedin", brand_memory=brand, radar=_CURRENT_RADAR)

    wrapped_video._velrix_patched = True  # type: ignore[attr-defined]
    wrapped_linkedin._velrix_patched = True  # type: ignore[attr-defined]
    main_module.generate_b2b_video_package = wrapped_video
    main_module.generate_linkedin_post = wrapped_linkedin


def run_cycle() -> None:
    global _CURRENT_RADAR

    init_db()
    _patch_generation_helpers()

    brand = load_brand()
    publishers = get_enabled_publishers()
    enabled = _normalize_enabled(publishers.keys())

    _CURRENT_RADAR = build_radar_bundle(brand, enabled)
    store_memory(
        {
            "radar": _CURRENT_RADAR,
            "content_mix": build_content_mix(enabled),
        }
    )

    print(f"[Autopilot] Aktif platformlar: {enabled or 'Hiçbiri (önce GitHub Secrets eklenmeli)'}")
    print(f"[Radar] Trend sinyali: {len(_CURRENT_RADAR.get('trend_signals', []))} | Rakip sinyali: {len(_CURRENT_RADAR.get('competitor_signals', []))}")
    _print_health(enabled)
    if not enabled:
        write_status_report([])
        return

    schedule_weekly_digest_if_due(brand, enabled)
    send_weekly_telegram_summary_if_due()
    write_status_dashboard()
    recover_failed_posts()

    try:
        amplify_winning_posts()
    except Exception as exc:
        print(f"[Autopilot] Winner amplifier atlandı: {exc}")

    try:
        follow_up_pending_leads()
    except Exception as exc:
        print(f"[Autopilot] Lead follow-up atlandı: {exc}")

    video_platforms = _CURRENT_RADAR.get("video_platforms") or [platform for platform in VIDEO_PLATFORMS if platform in enabled]
    text_platforms = _CURRENT_RADAR.get("text_platforms") or [platform for platform in TEXT_PLATFORMS if platform in enabled]
    content_mix = build_content_mix(enabled)

    if video_platforms:
        video_limits = _split_quota(video_platforms, int(content_mix.get("video_daily_cap", DAILY_VIDEO_CAP)))
        video_brand = _apply_daily_limits(brand, video_limits)
        plan_daily_posts(
            video_brand,
            video_platforms,
            max_new_per_tick=sum(video_limits.values()),
        )

    if text_platforms:
        text_limits = {"linkedin": int(content_mix.get("linkedin_daily_cap", DAILY_LINKEDIN_CAP))}
        text_brand = _apply_daily_limits(brand, text_limits)
        plan_daily_posts(
            text_brand,
            text_platforms,
            max_new_per_tick=int(content_mix.get("linkedin_daily_cap", DAILY_LINKEDIN_CAP)),
        )

    publish_due_posts(brand, publishers)
    collect_stats(publishers)

    try:
        triage_counts = triage_latest_comments(brand, publishers)
        print(f"[LeadRouter] Lead={triage_counts.get('lead', 0)} | Teknik={triage_counts.get('technical', 0)} | Genel={triage_counts.get('general', 0)} | Spam={triage_counts.get('spam', 0)}")
    except Exception as exc:
        print(f"[LeadRouter] Atlandı: {exc}")

    process_comments(brand, publishers)

    store_memory(
        {
            "radar": _CURRENT_RADAR,
            "content_mix": content_mix,
            "winner_topics": recent_winner_topics(),
        }
    )

    write_status_report(enabled)


if __name__ == "__main__":
    run_cycle()
