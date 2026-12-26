from __future__ import annotations

try:
    from core.trend_radar_patch import apply_trend_radar_patch
    from core.trend_patch import apply_trend_patch
    from core.tiktok_patch import apply_tiktok_patch
    from core.agency_patch import apply_agency_patch
    from core.director_gate import apply_director_gate
    from core.novelty_gate import apply_novelty_gate
    from core.video_quality_patch import apply_video_quality_patch
    from core.platform_playbook_patch import apply_platform_playbook_patch
    from core.cover_art_patch import apply_cover_art_patch
    from core.youtube_thumbnail_patch import apply_youtube_thumbnail_patch
    from core.fast_mode_patch import apply_fast_mode_patch

    apply_trend_radar_patch()
    apply_trend_patch()
    apply_tiktok_patch()
    apply_agency_patch()
    apply_director_gate()
    apply_novelty_gate()
    apply_video_quality_patch()
    apply_platform_playbook_patch()
    apply_cover_art_patch()
    apply_youtube_thumbnail_patch()
    apply_fast_mode_patch()
except Exception:
    # If the patch cannot be applied, keep the original behavior.
    pass