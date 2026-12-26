from __future__ import annotations

from copy import deepcopy
from typing import Any

from core.analytics_optimizer import get_conn


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _recent_fingerprints(limit: int = 14) -> dict[str, list[str]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT topic, hook_formula, visual_theme, duration_bucket
            FROM posts
            WHERE status = 'published'
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    topics: list[str] = []
    hooks: list[str] = []
    themes: list[str] = []
    buckets: list[str] = []
    for row in rows:
        topic = _clean(row["topic"])
        hook = _clean(row["hook_formula"])
        theme = _clean(row["visual_theme"])
        bucket = _clean(row["duration_bucket"])
        if topic and topic not in topics:
            topics.append(topic)
        if hook and hook not in hooks:
            hooks.append(hook)
        if theme and theme not in themes:
            themes.append(theme)
        if bucket and bucket not in buckets:
            buckets.append(bucket)

    return {
        "topics": topics,
        "hooks": hooks,
        "themes": themes,
        "buckets": buckets,
    }


def _novelty_variants(strategy: dict[str, Any], brand_memory: dict[str, Any]) -> list[dict[str, Any]]:
    base = deepcopy(strategy or {})
    base_target = int(base.get("target_duration_sec", 17) or 17)
    pills = [
        base.get("pillar") or "Operasyonel onay ve belge süreçleri",
        "Vardiya devri ve bilgi kaybı",
        "Fabrikada görünmeyen bekleme maliyeti",
        "Tek merkezli süreç görünürlüğü",
        "Manuel raporlama ve dağınık onay trafiği",
    ]
    hooks = [
        base.get("hook_formula") or "pattern_interrupt",
        "curiosity_gap",
        "before_after",
        "cost_comparison",
        "diagnostic_question",
    ]

    variants: list[dict[str, Any]] = []
    content_pillars = brand_memory.get("content_pillars") or []
    if isinstance(content_pillars, list):
        for item in content_pillars:
            cleaned = _clean(item)
            if cleaned and cleaned not in pills:
                pills.append(cleaned)

    for idx in range(3):
        v = deepcopy(base)
        v["pillar"] = pills[idx % len(pills)]
        v["hook_formula"] = hooks[(idx + 1) % len(hooks)]
        if idx == 1:
            v["target_duration_sec"] = max(16, min(22, base_target - 1))
        elif idx == 2:
            v["target_duration_sec"] = max(16, min(22, base_target + 1))
        variants.append(v)
    return variants


def _score_novelty(package: dict[str, Any], recent: dict[str, list[str]]) -> tuple[int, list[str]]:
    score = 5
    reasons: list[str] = []

    topic = _clean(package.get("topic") or package.get("title"))
    hook = _clean(package.get("hook_type") or package.get("selected_hook_variant", {}).get("angle"))
    creative = package.get("creative_director") or {}
    quality = package.get("quality_gate") or {}
    director = package.get("director_gate") or {}

    if topic and topic not in recent["topics"]:
        score += 2
        reasons.append("new_topic")
    if topic and topic in recent["topics"][:2]:
        score -= 3
        reasons.append("topic_repeat_penalty")
    if hook and hook not in recent["hooks"]:
        score += 1
        reasons.append("new_hook_formula")
    if hook and hook in recent["hooks"][:2]:
        score -= 2
        reasons.append("hook_repeat_penalty")
    if creative.get("style"):
        score += 1
        reasons.append("creative_director_present")
    if quality.get("hook_target") == 8:
        score += 1
        reasons.append("quality_gate_present")
    if director.get("score", 0) >= 18:
        score += 1
        reasons.append("strong_director_gate")
    if package.get("story_outline"):
        score += 1
        reasons.append("story_expansion")
    if package.get("carousel_outline"):
        score += 1
        reasons.append("carousel_expansion")
    if package.get("repurpose_targets"):
        score += 1
        reasons.append("multi_format_ready")

    return max(0, min(10, score)), reasons


def apply_novelty_gate() -> None:
    try:
        from core import brain as br
    except Exception:
        return

    if getattr(br, "_velrix_novelty_gate_applied", False):
        return

    original_video = br.generate_b2b_video_package
    original_linkedin = br.generate_linkedin_post

    def wrapped_video(
        brand_memory: dict,
        learning_context: dict,
        market_signals: list[str],
        platform: str,
        avoid_topics: list[str] | None = None,
        strategy: dict | None = None,
        viral_hooks: list[str] | None = None,
    ) -> dict:
        recent = _recent_fingerprints()
        merged_avoid = list(dict.fromkeys([*(_clean(x) for x in (avoid_topics or [])), *recent["topics"][:8]]))
        candidates: list[dict[str, Any]] = []
        reasons_map: list[dict[str, Any]] = []

        for idx, strat in enumerate(_novelty_variants(strategy or {}, brand_memory)):
            try:
                pkg = original_video(
                    brand_memory=brand_memory,
                    learning_context=learning_context,
                    market_signals=(market_signals or [])[idx:] + (market_signals or [])[:idx],
                    platform=platform,
                    avoid_topics=merged_avoid,
                    strategy=strat,
                    viral_hooks=viral_hooks,
                )
                novelty_score, novelty_reasons = _score_novelty(pkg, recent)
                pkg["novelty_gate"] = {
                    "candidate_index": idx,
                    "score": novelty_score,
                    "reasons": novelty_reasons,
                    "recent_topics": recent["topics"][:5],
                    "recent_hooks": recent["hooks"][:5],
                }
                candidates.append(pkg)
                reasons_map.append(
                    {
                        "idx": idx,
                        "novelty_score": novelty_score,
                        "director_score": int(pkg.get("director_gate", {}).get("score", 0)),
                        "topic": _clean(pkg.get("topic") or pkg.get("title")),
                        "hook": _clean(pkg.get("hook_type") or pkg.get("selected_hook_variant", {}).get("angle")),
                    }
                )
            except Exception as exc:
                reasons_map.append({"idx": idx, "error": str(exc)})

        if not candidates:
            raise RuntimeError(f"Novelty gate: no valid video candidate. details={reasons_map}")

        candidates.sort(
            key=lambda x: (
                int(x.get("director_gate", {}).get("score", 0)) * 2 + int(x.get("novelty_gate", {}).get("score", 0)),
                len(x.get("scenes") or []),
            ),
            reverse=True,
        )
        best = candidates[0]
        best.setdefault("novelty_gate", {})
        best["novelty_gate"]["pool_size"] = len(candidates)
        best["novelty_gate"]["all_candidates"] = reasons_map
        best["novelty_gate"]["selected"] = True
        return best

    def wrapped_linkedin(
        brand_memory: dict,
        learning_context: dict,
        market_signals: list[str],
        avoid_topics: list[str] | None = None,
        pillar: str | None = None,
    ) -> dict:
        recent = _recent_fingerprints()
        merged_avoid = list(dict.fromkeys([*(_clean(x) for x in (avoid_topics or [])), *recent["topics"][:8]]))
        candidates: list[dict[str, Any]] = []
        reasons_map: list[dict[str, Any]] = []

        for idx, p in enumerate([
            pillar,
            "roi_hesabi",
            "hata_maliyeti",
        ]):
            try:
                pkg = original_linkedin(
                    brand_memory=brand_memory,
                    learning_context=learning_context,
                    market_signals=(market_signals or [])[idx:] + (market_signals or [])[:idx],
                    avoid_topics=merged_avoid,
                    pillar=p,
                )
                novelty_score, novelty_reasons = _score_novelty(pkg, recent)
                pkg["novelty_gate"] = {
                    "candidate_index": idx,
                    "score": novelty_score,
                    "reasons": novelty_reasons,
                    "recent_topics": recent["topics"][:5],
                    "recent_hooks": recent["hooks"][:5],
                }
                candidates.append(pkg)
                reasons_map.append(
                    {
                        "idx": idx,
                        "novelty_score": novelty_score,
                        "topic": _clean(pkg.get("topic") or ""),
                    }
                )
            except Exception as exc:
                reasons_map.append({"idx": idx, "error": str(exc)})

        if not candidates:
            raise RuntimeError(f"Novelty gate: no valid linkedin candidate. details={reasons_map}")

        candidates.sort(
            key=lambda x: (
                int(x.get("director_gate", {}).get("score", 0)) * 2 + int(x.get("novelty_gate", {}).get("score", 0)),
                len(_clean(x.get("text") or x.get("caption"))),
            ),
            reverse=True,
        )
        best = candidates[0]
        best.setdefault("novelty_gate", {})
        best["novelty_gate"]["pool_size"] = len(candidates)
        best["novelty_gate"]["all_candidates"] = reasons_map
        best["novelty_gate"]["selected"] = True
        return best

    br.generate_b2b_video_package = wrapped_video  # type: ignore[assignment]
    br.generate_linkedin_post = wrapped_linkedin  # type: ignore[assignment]
    br._velrix_novelty_gate_applied = True
