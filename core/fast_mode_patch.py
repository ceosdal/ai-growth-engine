from __future__ import annotations

import copy
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import main as main_module


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except Exception:
        return default


def _fast_mode_enabled() -> bool:
    # Fast mode is on by default in Actions to avoid long single-job runs.
    return _env_bool("VELRIX_FAST_MODE", True)


def _clone_brand(brand: dict) -> dict:
    return copy.deepcopy(brand)


def _apply_daily_limits(brand: dict, limits: dict[str, int]) -> dict:
    cloned = _clone_brand(brand)
    schedule = cloned.setdefault("posting_schedule", {})
    schedule["daily_limits"] = limits
    return cloned


def _split_quota(platforms: list[str], total: int) -> dict[str, int]:
    if not platforms or total <= 0:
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


def _fast_publish_due_posts(brand: dict, publishers: dict) -> int:
    """Publish only a small number of due posts in one Actions tick."""
    publish_limit = _env_int("VELRIX_PUBLISH_LIMIT_PER_TICK", 1)
    if publish_limit <= 0:
        return 0

    now = datetime.now(main_module.TZ_TR)
    published_count = 0

    with main_module.get_conn() as conn:
        queued = conn.execute(
            "SELECT * FROM posts WHERE status = 'queued' ORDER BY scheduled_at ASC"
        ).fetchall()

    for row in queued:
        if published_count >= publish_limit:
            break

        platform = row["platform"]
        if platform.lower() in main_module.DISABLED_PLATFORMS:
            continue
        pub = publishers.get(platform)
        if not pub:
            continue

        sched_dt = datetime.fromisoformat(row["scheduled_at"])
        if sched_dt.tzinfo is None:
            sched_dt = sched_dt.replace(tzinfo=main_module.TZ_TR)
        if now < sched_dt:
            continue

        if (now - sched_dt).total_seconds() > 12 * 3600:
            with main_module.get_conn() as conn:
                conn.execute("UPDATE posts SET status = 'expired' WHERE id = ?", (row["id"],))
            print(f"[Yayın] Süresi geçti, atlandı (#{row['id']} - {platform})")
            continue

        payload = json.loads(row["payload_json"] or "{}")
        hashtags = json.loads(row["hashtags"] or "[]")
        work_dir = Path(f"cikti/run_{row['id']}")
        output_mp4 = Path(f"cikti/video_{row['id']}.mp4")

        try:
            actual_dur = None
            external_id = None

            if row["content_format"] == "text_post":
                li_text = payload.get("text", row["caption"])
                if platform == "linkedin" and hasattr(pub, "publish_document"):
                    try:
                        external_id = main_module._render_linkedin_document(pub, brand, row, li_text, hashtags, work_dir)
                    except Exception as car_exc:
                        print(f"[LinkedIn Carousel] PDF hatası, metin olarak devam ediliyor: {car_exc}")
                        external_id = pub.publish_text(li_text, hashtags)
                else:
                    external_id = pub.publish_text(li_text, hashtags)
            else:
                # Fast mode skips the heavier carousel/story side paths and publishes the video directly.
                _, actual_dur = main_module.build_video(
                    brand_name=brand["brand_name"],
                    scenes=payload["scenes"],
                    output_mp4=output_mp4,
                    work_dir=work_dir,
                    theme_name=row["visual_theme"] or "cyber_slate",
                )
                external_id = pub.publish_video(
                    video_path=output_mp4,
                    title=payload.get("title", row["topic"]),
                    caption=row["caption"],
                    hashtags=hashtags,
                )

            with main_module.get_conn() as conn:
                conn.execute(
                    """
                    UPDATE posts
                    SET status = 'published', external_id = ?, published_at = ?, error_message = NULL,
                        duration_sec = COALESCE(?, duration_sec),
                        duration_bucket = COALESCE(?, duration_bucket)
                    WHERE id = ?
                    """,
                    (
                        str(external_id),
                        now.isoformat(),
                        actual_dur,
                        main_module.get_duration_bucket(actual_dur) if actual_dur else None,
                        row["id"],
                    ),
                )
            published_count += 1
            print(f"[Yayın/Fast] Başarılı (#{row['id']} - {platform}) -> ID: {external_id}")

        except Exception as exc:
            retries = int(row["retry_count"] or 0) + 1
            new_status = "failed" if retries >= 2 else "queued"
            with main_module.get_conn() as conn:
                conn.execute(
                    "UPDATE posts SET status = ?, retry_count = ?, error_message = ? WHERE id = ?",
                    (new_status, retries, str(exc)[:400], row["id"]),
                )
            print(f"[Yayın/Fast] Hata (#{row['id']} - {platform}, deneme {retries}): {exc}")
            if new_status == "failed":
                main_module.send_telegram_alert(
                    f"⚠️ YAYIN HATASI ({platform.upper()})\n"
                    f"Gönderi #{row['id']}: {row['topic']}\n"
                    f"Deneme: {retries} (Durum: failed)\n"
                    f"Hata: {str(exc)[:280]}"
                )
        finally:
            if output_mp4.exists():
                output_mp4.unlink(missing_ok=True)
            if work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)

    return published_count


def apply_fast_mode_patch() -> None:
    """Patch the autopilot module to keep each run short and predictable."""
    if not _fast_mode_enabled():
        return

    try:
        import autopilot as ap
    except Exception:
        return

    if getattr(ap, "_velrix_fast_mode_patch_applied", False):
        return

    original_plan_daily_posts = ap.plan_daily_posts
    original_recover_failed_posts = ap.recover_failed_posts
    original_collect_stats = ap.collect_stats
    original_process_comments = ap.process_comments
    original_triage_latest_comments = ap.triage_latest_comments
    original_follow_up_pending_leads = ap.follow_up_pending_leads
    original_schedule_weekly_digest_if_due = ap.schedule_weekly_digest_if_due
    original_send_weekly_telegram_summary_if_due = ap.send_weekly_telegram_summary_if_due
    original_refresh_memory_snapshot = ap.refresh_memory_snapshot

    def wrapped_plan_daily_posts(brand: dict, publishers: dict, max_new_per_tick: int = 20) -> int:
        cap = _env_int("VELRIX_MAX_PLANNED_POSTS_PER_TICK", 2)
        return original_plan_daily_posts(brand, publishers, max_new_per_tick=min(max_new_per_tick, cap))

    def wrapped_recover_failed_posts(max_total_retries: int = 4, limit: int = 2) -> int:
        cap = _env_int("VELRIX_RECOVER_LIMIT_PER_TICK", 1)
        return original_recover_failed_posts(max_total_retries=max_total_retries, limit=min(limit, cap))

    def wrapped_collect_stats(publishers: dict) -> int:
        if _env_bool("VELRIX_SKIP_STATS_IN_FAST_MODE", True):
            return 0
        return original_collect_stats(publishers)

    def wrapped_process_comments(*args, **kwargs) -> int:
        if _env_bool("VELRIX_SKIP_COMMENTS_IN_FAST_MODE", True):
            print("[FastMode] Comment processing skipped.")
            return 0
        return original_process_comments(*args, **kwargs)

    def wrapped_triage_latest_comments(*args, **kwargs) -> int:
        if _env_bool("VELRIX_SKIP_COMMENTS_IN_FAST_MODE", True):
            print("[FastMode] Lead triage skipped.")
            return 0
        return original_triage_latest_comments(*args, **kwargs)

    def wrapped_follow_up_pending_leads(*args, **kwargs) -> int:
        if _env_bool("VELRIX_SKIP_COMMENTS_IN_FAST_MODE", True):
            print("[FastMode] Lead follow-up skipped.")
            return 0
        return original_follow_up_pending_leads(*args, **kwargs)

    def wrapped_schedule_weekly_digest_if_due(*args, **kwargs):
        if _env_bool("VELRIX_SKIP_WEEKLY_IN_FAST_MODE", True):
            return None
        return original_schedule_weekly_digest_if_due(*args, **kwargs)

    def wrapped_send_weekly_telegram_summary_if_due(*args, **kwargs):
        if _env_bool("VELRIX_SKIP_WEEKLY_IN_FAST_MODE", True):
            return None
        return original_send_weekly_telegram_summary_if_due(*args, **kwargs)

    def wrapped_refresh_memory_snapshot(*args, **kwargs):
        # Keep the memory snapshot because it is useful, but allow disabling it if needed.
        if _env_bool("VELRIX_SKIP_MEMORY_REFRESH_IN_FAST_MODE", False):
            return None
        return original_refresh_memory_snapshot(*args, **kwargs)

    ap.plan_daily_posts = wrapped_plan_daily_posts  # type: ignore[assignment]
    ap.publish_due_posts = _fast_publish_due_posts  # type: ignore[assignment]
    ap.recover_failed_posts = wrapped_recover_failed_posts  # type: ignore[assignment]
    ap.collect_stats = wrapped_collect_stats  # type: ignore[assignment]
    ap.process_comments = wrapped_process_comments  # type: ignore[assignment]
    ap.triage_latest_comments = wrapped_triage_latest_comments  # type: ignore[assignment]
    ap.follow_up_pending_leads = wrapped_follow_up_pending_leads  # type: ignore[assignment]
    ap.schedule_weekly_digest_if_due = wrapped_schedule_weekly_digest_if_due  # type: ignore[assignment]
    ap.send_weekly_telegram_summary_if_due = wrapped_send_weekly_telegram_summary_if_due  # type: ignore[assignment]
    ap.refresh_memory_snapshot = wrapped_refresh_memory_snapshot  # type: ignore[assignment]
    ap._velrix_fast_mode_patch_applied = True
