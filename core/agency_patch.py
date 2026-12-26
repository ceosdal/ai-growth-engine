from __future__ import annotations

import os
from copy import deepcopy
from typing import Any


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _clean(text: str) -> str:
    return " ".join(str(text or "").split()).strip()


def _brand_name(brand_memory: dict[str, Any]) -> str:
    return _clean(brand_memory.get("brand_name") or "Velrix AI") or "Velrix AI"


def _style_pack(platform: str, hook_type: str, topic: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
    platform = (platform or "instagram").lower()
    hook_type = (hook_type or "mimari").lower()
    topic = _clean(topic)
    if platform in {"linkedin"}:
        return {
            "director": "executive editorial",
            "camera": "static premium newsroom frames with restrained motion",
            "edit": "clean cuts, tight pacing, zero gimmicks",
            "music": "low-volume modern pulse, subtle and credible",
            "grade": "dark premium corporate",
            "typography": "high-contrast, two-font maximum",
            "broll": "screen recordings, dashboards, process maps, team collaboration, KPI cards",
        }
    if hook_type in {"cost_comparison", "before_after"}:
        return {
            "director": "high-pressure industrial documentary",
            "camera": "fast push-ins, split-screen comparisons, punchy zooms",
            "edit": "hard cuts, match cuts, snappy emphasis",
            "music": "confident industrial pulse with controlled tension",
            "grade": "cold slate with amber highlights",
            "typography": "bold uppercase hooks, compact body text",
            "broll": "factory floors, workflow dashboards, approvals, timelines, bottlenecks",
        }
    if hook_type in {"pattern_interrupt", "curiosity_gap"}:
        return {
            "director": "premium social-first performance",
            "camera": "quick reveal, center-weighted framing, micro-zooms",
            "edit": "viral pacing but not chaotic",
            "music": "trend-friendly beat with clean mix",
            "grade": "dark clean gradients with cyan accents",
            "typography": "large captions, motion-first hierarchy",
            "broll": "operator hands, screen captures, metric pulses, short reaction shots",
        }
    return {
        "director": "agency-grade explainer",
        "camera": "steady hero shots with gentle punch-ins",
        "edit": "precise cuts, no filler, crisp transitions",
        "music": "modern tech underscore, understated",
        "grade": "dark premium palette",
        "typography": "large captions, generous whitespace",
        "broll": "workflow boards, KPI cards, operations rooms, data overlays",
    }


def _enrich_video_package(package: dict[str, Any], platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package or {})
    brand = _brand_name(brand_memory)
    topic = _clean(out.get("topic") or out.get("title") or brand)
    hook_type = _clean(out.get("hook_type") or "mimari")
    style = _style_pack(platform, hook_type, topic, brand_memory)
    cta_keyword = _clean((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ") or "ANALİZ"

    scenes = []
    for idx, scene in enumerate((out.get("scenes") or [])[:4]):
        item = deepcopy(scene if isinstance(scene, dict) else {"headline": str(scene)})
        if idx == 0:
            item.setdefault("layout", "hook")
            item.setdefault("badge", brand.upper())
            item["camera_move"] = item.get("camera_move") or "fast push-in"
            item["transition"] = item.get("transition") or "hard cut"
            item["text_style"] = item.get("text_style") or "bold uppercase"
            item["overlay"] = item.get("overlay") or "strong hook card"
            item["broll"] = item.get("broll") or style["broll"]
        elif idx == len((out.get("scenes") or [])[:4]) - 1:
            item.setdefault("layout", "cta")
            item.setdefault("badge", "SON ADIM")
            item["camera_move"] = item.get("camera_move") or "steady hold"
            item["transition"] = item.get("transition") or "freeze"
            item["text_style"] = item.get("text_style") or "strong CTA panel"
            item["overlay"] = item.get("overlay") or f"Yoruma {cta_keyword} yaz"
            item["broll"] = item.get("broll") or "clean logo end card"
        else:
            item.setdefault("layout", item.get("layout") or "metric_bar")
            item["camera_move"] = item.get("camera_move") or "gentle punch-in"
            item["transition"] = item.get("transition") or "match cut"
            item["text_style"] = item.get("text_style") or "clear module labels"
            item["overlay"] = item.get("overlay") or "data-driven panel"
            item["broll"] = item.get("broll") or style["broll"]
        scenes.append(item)

    out["scenes"] = scenes[:4]
    out["creative_director"] = {
        "style": style["director"],
        "camera_language": style["camera"],
        "edit_language": style["edit"],
        "music_brief": style["music"],
        "color_grade": style["grade"],
        "typography": style["typography"],
        "broll_brief": style["broll"],
        "platform": (platform or "instagram").lower(),
        "target_length_sec": 20,
        "max_length_sec": 22,
    }
    out["render_directives"] = {
        "use_ai_background": _env_bool("VELRIX_ENABLE_AI_BACKGROUND", False),
        "music_level": "low and supportive",
        "caption_rule": "first 2 seconds must carry the hook",
        "cta_keyword": cta_keyword,
        "safety_zone": "keep text away from UI overlays",
        "scene_count": len(out["scenes"]),
    }
    out["agency_quality_notes"] = [
        "Use premium, clean motion and avoid toy-like AI visuals.",
        "Prefer clearer typography over more effects.",
        "Keep the first scene strongest and the last scene decisively actionable.",
        "Make the whole package feel like a small in-house creative team produced it.",
    ]
    return out


def _enrich_linkedin_post(package: dict[str, Any], brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package or {})
    brand = _brand_name(brand_memory)
    cta_keyword = _clean((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ") or "ANALİZ"
    text = _clean(out.get("text") or out.get("caption") or "")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        out["text"] = "\n".join(lines[:1] + [""] + [f"• {ln}" for ln in lines[1:4]])
    out["editorial_tone"] = "executive, concise, process-first"
    out["comment_magnet"] = f"Sizde en pahalı kayıp nerede başlıyor? Yoruma {cta_keyword} yazın."
    out["brand_tone"] = brand
    return out


def apply_agency_patch() -> None:
    """Apply a higher-end editorial layer to the content factory and video render pipeline."""
    try:
        from core import content_factory as cf
        from core import video_engine as ve
    except Exception:
        return

    if getattr(cf, "_velrix_agency_patch_applied", False):
        return

    original_video = cf.enhance_video_package
    original_linkedin = cf.enhance_linkedin_post
    original_tts = getattr(ve, "_tts_with_timings", None)
    original_ai_bg = getattr(ve, "_fetch_ai_background", None)

    def wrapped_video(package: dict[str, Any], *, platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
        out = original_video(package, platform=platform, brand_memory=brand_memory)
        return _enrich_video_package(out, platform, brand_memory)

    def wrapped_linkedin(package: dict[str, Any], *, brand_memory: dict[str, Any]) -> dict[str, Any]:
        out = original_linkedin(package, brand_memory=brand_memory)
        return _enrich_linkedin_post(out, brand_memory)

    async def wrapped_tts(text: str, output_mp3, voice: str = "tr-TR-AhmetNeural", rate: str = "+22%"):
        if isinstance(rate, str) and rate.endswith("%"):
            try:
                numeric = int(rate.replace("+", "").replace("%", ""))
                rate = f"+{max(6, min(numeric, 10))}%"
            except Exception:
                rate = "+10%"
        if original_tts is None:
            raise RuntimeError("Missing original TTS function")
        return await original_tts(text, output_mp3, voice=voice, rate=rate)

    def wrapped_ai_bg(scene: dict, width: int, height: int):
        if not _env_bool("VELRIX_ENABLE_AI_BACKGROUND", False):
            return None
        if original_ai_bg is None:
            return None
        return original_ai_bg(scene, width, height)

    cf.enhance_video_package = wrapped_video  # type: ignore[assignment]
    cf.enhance_linkedin_post = wrapped_linkedin  # type: ignore[assignment]
    if original_tts is not None:
        ve._tts_with_timings = wrapped_tts  # type: ignore[assignment]
    if original_ai_bg is not None:
        ve._fetch_ai_background = wrapped_ai_bg  # type: ignore[assignment]

    cf._velrix_agency_patch_applied = True
