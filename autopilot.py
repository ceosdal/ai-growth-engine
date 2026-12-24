from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Iterable

from core.analytics_optimizer import (
    amplify_winning_posts,
    init_db,
)
from core.comment_responder import follow_up_pending_leads, process_comments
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


def _best_video_platforms(enabled: list[str]) -> list[str]:
    return [p for p in VIDEO_PLATFORMS if p in enabled]


def _best_text_platforms(enabled: list[str]) -> list[str]:
    return [p for p in TEXT_PLATFORMS if p in enabled]


def run_cycle() -> None:
    init_db()
    brand = load_brand()
    publishers = get_enabled_publishers()
    enabled = _normalize_enabled(publishers.keys())

    print(f"[Autopilot] Aktif platformlar: {enabled or 'Hiçbiri (önce GitHub Secrets eklenmeli)'}")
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

    video_platforms = _best_video_platforms(enabled)
    text_platforms = _best_text_platforms(enabled)

    if video_platforms:
        video_limits = {platform: 1 for platform in video_platforms}
        # Video platformlarında toplam 4 günlük üretim hedefi.
        video_brand = _apply_daily_limits(brand, video_limits)
        plan_daily_posts(
            video_brand,
            video_platforms,
            max_new_per_tick=min(DAILY_VIDEO_CAP, len(video_platforms)),
        )

    if text_platforms:
        text_limits = {"linkedin": DAILY_LINKEDIN_CAP}
        text_brand = _apply_daily_limits(brand, text_limits)
        plan_daily_posts(
            text_brand,
            text_platforms,
            max_new_per_tick=DAILY_LINKEDIN_CAP,
        )

    publish_due_posts(brand, publishers)
    collect_stats(publishers)
    process_comments(brand, publishers)
    write_status_report(enabled)


if __name__ == "__main__":
    run_cycle()
