from __future__ import annotations

try:
    from core.trend_patch import apply_trend_patch

    apply_trend_patch()
except Exception:
    # If the patch cannot be applied, keep the original behavior.
    pass
