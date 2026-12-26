from __future__ import annotations

try:
    from core.trend_patch import apply_trend_patch
    from core.tiktok_patch import apply_tiktok_patch
    from core.agency_patch import apply_agency_patch

    apply_trend_patch()
    apply_tiktok_patch()
    apply_agency_patch()
except Exception:
    # If the patch cannot be applied, keep the original behavior.
    pass