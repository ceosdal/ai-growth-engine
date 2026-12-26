from __future__ import annotations

from copy import deepcopy
from typing import Any


_PLAYBOOKS: dict[str, dict[str, Any]] = {
    "instagram": {
        "visual_theme": "industrial_amber",
        "hook_style": "bold visual surprise",
        "motion": "fast cuts, clean typography",
        "audio": "trend-friendly, upbeat, punchy",
        "caption": "short, emotional, discovery-first",
        "cta_style": "comment keyword + save",
        "safe_zone": "strict",
        "ideal_duration_sec": 18,
        "first_seconds": "show the problem immediately",
        "creative_notes": [
            "open with a strong visual or unexpected moment",
            "keep the reel entertaining, digestible, and relatable",
            "use text overlays for accessibility and clarity",
        ],
    },
    "tiktok": {
        "visual_theme": "crimson_alert",
        "hook_style": "pattern interrupt + curiosity gap",
        "motion": "DIY energy, fast pace, minimal polish",
        "audio": "sound-first, trend-aware, loop-friendly",
        "caption": "very short, bold, search-friendly",
        "cta_style": "comment keyword + follow",
        "safe_zone": "strict",
        "ideal_duration_sec": 16,
        "first_seconds": "hook in the first 3 seconds",
        "creative_notes": [
            "lean into trends, memes, or challenges where relevant",
            "prefer people, hands, screens, or practical demos",
            "skip long intros and logo animation",
        ],
    },
    "youtube": {
        "visual_theme": "cyber_slate",
        "hook_style": "clear promise + retention ladder",
        "motion": "clean transitions, strong retention beats",
        "audio": "library-safe, crisp, no muddy bass",
        "caption": "keyword-rich, concise, searchable",
        "cta_style": "subscribe / watch next",
        "safe_zone": "strict",
        "ideal_duration_sec": 20,
        "first_seconds": "show the payoff or tension immediately",
        "creative_notes": [
            "optimize for watch time and satisfaction signals",
            "use strong metadata keywords in title and caption",
            "make the topic obvious in the opening frame",
        ],
    },
    "facebook": {
        "visual_theme": "executive_emerald",
        "hook_style": "relatable problem + quick payoff",
        "motion": "simple, readable, no clutter",
        "audio": "balanced, voice-forward",
        "caption": "contextual and shareable",
        "cta_style": "discussion prompt",
        "safe_zone": "strict",
        "ideal_duration_sec": 20,
        "first_seconds": "introduce value fast and clearly",
        "creative_notes": [
            "make the message understandable with or without sound",
            "prioritize clarity over complexity",
            "use a strong shareable takeaway",
        ],
    },
    "linkedin": {
        "visual_theme": "executive_emerald",
        "hook_style": "credible insight + concise argument",
        "motion": "calm, professional, minimal",
        "audio": "clean voice, quiet background",
        "caption": "executive, useful, one idea per post",
        "cta_style": "comment prompt + analysis offer",
        "safe_zone": "moderate",
        "ideal_duration_sec": 45,
        "first_seconds": "open with a striking line or question",
        "creative_notes": [
            "focus on a single idea and keep it actionable",
            "be authentic; do not over-polish the message",
            "add captions and a clear ending question",
        ],
    },
}


def _clean_platform(platform: str | None) -> str:
    return (platform or "instagram").strip().lower() or "instagram"


def platform_playbook(platform: str | None) -> dict[str, Any]:
    key = _clean_platform(platform)
    return deepcopy(_PLAYBOOKS.get(key, _PLAYBOOKS["instagram"]))


def apply_platform_playbook_patch() -> None:
    try:
        from core import analytics_optimizer as ao
        from core import brain as br
        from core import content_factory as cf
    except Exception:
        return

    if getattr(ao, "_velrix_platform_playbook_patch_applied", False):
        return

    original_choose_strategy = ao.choose_strategy
    original_enhance_video = cf.enhance_video_package
    original_enhance_linkedin = cf.enhance_linkedin_post
    original_brain_video = getattr(br, "generate_b2b_video_package", None)
    original_brain_linkedin = getattr(br, "generate_linkedin_post", None)

    def wrapped_choose_strategy(brand_memory: dict, platform: str, benchmark_summary: dict) -> dict:
        strategy = original_choose_strategy(brand_memory, platform, benchmark_summary)
        playbook = platform_playbook(platform)

        strategy["platform_playbook"] = playbook
        strategy["visual_theme"] = playbook.get("visual_theme") or strategy.get("visual_theme") or "cyber_slate"
        strategy["target_duration_sec"] = min(
            max(int(strategy.get("target_duration_sec", playbook.get("ideal_duration_sec", 18)) or 18), 15),
            60,
        )
        strategy["ideal_duration_sec"] = playbook.get("ideal_duration_sec")
        strategy["motion_style"] = playbook.get("motion")
        strategy["audio_style"] = playbook.get("audio")
        strategy["caption_style"] = playbook.get("caption")
        strategy["cta_style"] = playbook.get("cta_style")
        strategy["first_seconds_rule"] = playbook.get("first_seconds")
        strategy["creative_notes"] = playbook.get("creative_notes")
        return strategy

    def _apply_playbook(out: dict[str, Any], platform: str) -> dict[str, Any]:
        playbook = platform_playbook(platform)
        out["platform_playbook"] = playbook
        out["creative_director"] = {
            **(out.get("creative_director") or {}),
            "style": playbook.get("motion"),
            "audio": playbook.get("audio"),
            "caption": playbook.get("caption"),
            "cta_style": playbook.get("cta_style"),
            "safe_zone": playbook.get("safe_zone"),
            "first_seconds": playbook.get("first_seconds"),
        }
        out["render_directives"] = {
            **(out.get("render_directives") or {}),
            "theme": playbook.get("visual_theme"),
            "use_ai_background": False if platform in {"instagram", "tiktok", "youtube", "facebook"} else out.get("render_directives", {}).get("use_ai_background", False),
            "motion_pace": "fast" if platform in {"instagram", "tiktok", "youtube", "facebook"} else "calm",
            "caption_density": "low" if platform in {"tiktok", "instagram", "youtube", "facebook"} else "medium",
        }
        out["quality_gate"] = {
            **(out.get("quality_gate") or {}),
            "platform": _clean_platform(platform),
            "playbook": playbook,
            "premium_threshold": 8,
        }
        out["visual_theme"] = playbook.get("visual_theme") or out.get("visual_theme")
        return out

    def wrapped_enhance_video(package: dict[str, Any], *, platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
        out = original_enhance_video(package, platform=platform, brand_memory=brand_memory)
        return _apply_playbook(out, platform)

    def wrapped_enhance_linkedin(package: dict[str, Any], *, brand_memory: dict[str, Any]) -> dict[str, Any]:
        out = original_enhance_linkedin(package, brand_memory=brand_memory)
        return _apply_playbook(out, "linkedin")

    def wrapped_brain_video(*args, **kwargs):
        out = original_brain_video(*args, **kwargs)
        platform = kwargs.get("platform") or (args[3] if len(args) > 3 else "instagram")
        return _apply_playbook(out, platform)

    def wrapped_brain_linkedin(*args, **kwargs):
        out = original_brain_linkedin(*args, **kwargs)
        return _apply_playbook(out, "linkedin")

    ao.choose_strategy = wrapped_choose_strategy  # type: ignore[assignment]
    cf.enhance_video_package = wrapped_enhance_video  # type: ignore[assignment]
    cf.enhance_linkedin_post = wrapped_enhance_linkedin  # type: ignore[assignment]
    if original_brain_video is not None:
        br.generate_b2b_video_package = wrapped_brain_video  # type: ignore[assignment]
    if original_brain_linkedin is not None:
        br.generate_linkedin_post = wrapped_brain_linkedin  # type: ignore[assignment]
    ao._velrix_platform_playbook_patch_applied = True