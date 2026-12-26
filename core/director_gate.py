from __future__ import annotations

import os
from copy import deepcopy
from typing import Any


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except Exception:
        return default


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _word_count(text: Any) -> int:
    return len(_clean(text).split())


def _score_video_package(package: dict[str, Any]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    title = _clean(package.get("title"))
    caption = _clean(package.get("caption"))
    scenes = package.get("scenes") or []
    selected = package.get("selected_hook_variant") or {}
    creative = package.get("creative_director") or {}
    quality = package.get("quality_gate") or {}
    cover = package.get("cover") or {}
    story = package.get("story_outline") or []
    carousel = package.get("carousel_outline") or []

    if 3 <= _word_count(title) <= 8:
        score += 3
        reasons.append("title_short")
    if "yoruma" in caption.lower() or "analiz" in caption.lower() or "checklist" in caption.lower() or "onay" in caption.lower():
        score += 4
        reasons.append("clear_cta")
    if len(scenes) == 4:
        score += 3
        reasons.append("four_scene_structure")
    if selected.get("score", 0) >= 8:
        score += 4
        reasons.append("hook_gate_pass")
    if cover.get("readability") == "large captions":
        score += 2
        reasons.append("cover_readable")
    if creative.get("style"):
        score += 2
        reasons.append("director_present")
    if quality.get("hook_target") == 8:
        score += 1
        reasons.append("quality_gate_present")
    if story:
        score += 1
        reasons.append("story_plan_present")
    if carousel:
        score += 1
        reasons.append("carousel_plan_present")

    hook = scenes[0] if scenes and isinstance(scenes[0], dict) else {}
    if _word_count(hook.get("headline")) <= 7:
        score += 2
        reasons.append("hook_headline_short")
    if _word_count(hook.get("voiceover")) <= 10:
        score += 2
        reasons.append("hook_voiceover_short")
    if hook.get("layout") == "hook":
        score += 1
        reasons.append("hook_layout")

    return score, reasons


def _score_linkedin_post(package: dict[str, Any]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    text = _clean(package.get("text") or package.get("caption"))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cta = _clean(package.get("comment_magnet") or "")

    if lines:
        opener = lines[0]
        if 8 <= _word_count(opener) <= 24:
            score += 3
            reasons.append("strong_opener")
    if len(lines) >= 4:
        score += 2
        reasons.append("scannable_lines")
    if cta:
        score += 4
        reasons.append("comment_magnet_present")
    if "•" in text or "-" in text:
        score += 1
        reasons.append("structured_body")
    if any(word in text.lower() for word in ["analiz", "checklist", "onay", "rapor", "süreç"]):
        score += 2
        reasons.append("cta_keyword")
    if package.get("editorial_tone"):
        score += 1
        reasons.append("editorial_tone_present")

    return score, reasons


def _variant_strategies(strategy: dict[str, Any], pool_size: int) -> list[dict[str, Any]]:
    base = deepcopy(strategy or {})
    hooks = ["pattern_interrupt", "curiosity_gap", "before_after", "cost_comparison", "diagnostic_question"]
    pillars = [
        base.get("pillar") or "Operasyonel onay ve belge süreçleri",
        "Fabrikada görünmeyen bekleme maliyeti",
        "Vardiya devri ve bilgi kaybı",
        "Tek merkezli süreç görünürlüğü",
    ]

    variants: list[dict[str, Any]] = []
    for idx in range(pool_size):
        v = deepcopy(base)
        v["hook_formula"] = hooks[idx % len(hooks)]
        v["pillar"] = pillars[idx % len(pillars)]
        if idx == 1:
            v["target_duration_sec"] = max(16, min(20, int(base.get("target_duration_sec", 17)) - 1))
        elif idx == 2:
            v["target_duration_sec"] = min(22, int(base.get("target_duration_sec", 17)) + 1)
        variants.append(v)
    return variants


def _variant_signals(market_signals: list[str], idx: int) -> list[str]:
    signals = list(market_signals or [])
    if not signals:
        return signals
    if idx == 1:
        return list(reversed(signals))
    if idx == 2:
        return signals[1:] + signals[:1]
    return signals


def apply_director_gate() -> None:
    try:
        from core import brain as br
    except Exception:
        return

    if getattr(br, "_velrix_director_gate_applied", False):
        return

    original_video = br.generate_b2b_video_package
    original_linkedin = br.generate_linkedin_post
    pool_size = _env_int("VELRIX_VARIANT_POOL", 3)

    def wrapped_video(
        brand_memory: dict,
        learning_context: dict,
        market_signals: list[str],
        platform: str,
        avoid_topics: list[str] | None = None,
        strategy: dict | None = None,
        viral_hooks: list[str] | None = None,
    ) -> dict:
        candidates: list[dict[str, Any]] = []
        reasons_map: list[dict[str, Any]] = []

        for idx, strat in enumerate(_variant_strategies(strategy or {}, pool_size)):
            try:
                pkg = original_video(
                    brand_memory=brand_memory,
                    learning_context=learning_context,
                    market_signals=_variant_signals(market_signals or [], idx),
                    platform=platform,
                    avoid_topics=avoid_topics,
                    strategy=strat,
                    viral_hooks=viral_hooks,
                )
                score, reasons = _score_video_package(pkg)
                pkg["director_gate"] = {
                    "candidate_index": idx,
                    "score": score,
                    "reasons": reasons,
                }
                candidates.append(pkg)
                reasons_map.append({"idx": idx, "score": score, "reasons": reasons})
            except Exception as exc:
                reasons_map.append({"idx": idx, "error": str(exc)})

        if not candidates:
            raise RuntimeError(f"Director gate: no valid video candidate. details={reasons_map}")

        candidates.sort(key=lambda x: (x.get("director_gate", {}).get("score", 0), len(x.get("scenes") or [])), reverse=True)
        best = candidates[0]
        best.setdefault("director_gate", {})
        best["director_gate"]["pool_size"] = len(candidates)
        best["director_gate"]["all_candidates"] = reasons_map
        best["director_gate"]["selected"] = True
        return best

    def wrapped_linkedin(
        brand_memory: dict,
        learning_context: dict,
        market_signals: list[str],
        avoid_topics: list[str] | None = None,
        pillar: str | None = None,
    ) -> dict:
        candidates: list[dict[str, Any]] = []
        reasons_map: list[dict[str, Any]] = []
        shuffled_signals = [
            market_signals,
            list(reversed(market_signals or [])),
            (market_signals or [])[1:] + (market_signals or [])[:1],
        ]

        for idx in range(pool_size):
            try:
                pkg = original_linkedin(
                    brand_memory=brand_memory,
                    learning_context=learning_context,
                    market_signals=shuffled_signals[idx % len(shuffled_signals)],
                    avoid_topics=avoid_topics,
                    pillar=pillar or ("" if idx == 0 else ["roi_hesabi", "hata_maliyeti", "mimari", "vaka"][idx % 4]),
                )
                score, reasons = _score_linkedin_post(pkg)
                pkg["director_gate"] = {
                    "candidate_index": idx,
                    "score": score,
                    "reasons": reasons,
                }
                candidates.append(pkg)
                reasons_map.append({"idx": idx, "score": score, "reasons": reasons})
            except Exception as exc:
                reasons_map.append({"idx": idx, "error": str(exc)})

        if not candidates:
            raise RuntimeError(f"Director gate: no valid linkedin candidate. details={reasons_map}")

        candidates.sort(key=lambda x: x.get("director_gate", {}).get("score", 0), reverse=True)
        best = candidates[0]
        best.setdefault("director_gate", {})
        best["director_gate"]["pool_size"] = len(candidates)
        best["director_gate"]["all_candidates"] = reasons_map
        best["director_gate"]["selected"] = True
        return best

    br.generate_b2b_video_package = wrapped_video  # type: ignore[assignment]
    br.generate_linkedin_post = wrapped_linkedin  # type: ignore[assignment]
    br._velrix_director_gate_applied = True
