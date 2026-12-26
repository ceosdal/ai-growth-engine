

def generate_b2b_video_package(
    brand_memory: dict,
    learning_context: dict,
    market_signals: list[str],
    platform: str,
    avoid_topics: list[str] | None = None,
    strategy: dict | None = None,
    viral_hooks: list[str] | None = None,
) -> dict:
    strat = strategy or {}
    target_sec = min(20, int(strat.get("target_duration_sec", 17)))
    hook_formula = strat.get("hook_formula", "pattern_interrupt")
    pillar = strat.get("pillar", "Operasyonel onay ve belge süreçleri")
    target_words = max(42, int(target_sec * 2.55))
    scene_count = 4 if target_sec <= 23 else (5 if target_sec <= 36 else 6)

    import random as _rnd
    _plans_4 = [
        ["hook", "steps", "metric_bar", "cta"],
        ["hook", "metric_bar", "comparison", "cta"],
        ["hook", "comparison", "steps", "cta"],
        ["hook", "steps", "comparison", "cta"],
    ]

    # ... existing code continues unchanged ...


def generate_linkedin_post(*args, **kwargs):
    return generate_b2b_video_package(*args, **kwargs)


def classify_and_draft_comment_reply(*args, **kwargs):
    """Backward-compatible wrapper used by core.comment_responder imports.

    Returns a safe default structure so the import chain and comment pipeline
    keep working even while the dedicated comment classifier is absent.
    """
    return {
        "action": "ignore",
        "category": "spam",
        "reply": "",
    }
