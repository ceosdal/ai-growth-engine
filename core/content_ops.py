from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from core.analytics_optimizer import TZ_TR, get_conn
from core.intelligence_suite import (
    apply_quality_gate,
    build_content_mix,
    recent_winner_topics,
    store_memory,
)

MEMORY_FILE = Path("data/content_memory.json")
SERIES_FILE = Path("data/series_plan.json")
VARIANT_FILE = Path("data/hook_variants.json")
RETENTION_FILE = Path("data/retention_targets.json")

VIDEO_PLATFORMS = ["youtube", "instagram", "facebook", "tiktok"]
TEXT_PLATFORMS = ["linkedin"]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = _clean(text).split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(".,;:")


def _now_iso() -> str:
    if TZ_TR is not None:
        return datetime.now(TZ_TR).isoformat()
    return datetime.utcnow().isoformat()


def _safe_json_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _safe_json_load(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def collect_winner_topics(limit: int = 10) -> list[str]:
    """Recent winners by engagement, with safe fallbacks if the metrics table is unavailable."""
    fallback = recent_winner_topics(limit)
    if get_conn is None:
        return fallback

    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT p.id,
                       p.topic,
                       p.published_at,
                       COALESCE(MAX(m.views), 0) AS views,
                       COALESCE(MAX(m.likes), 0) AS likes,
                       COALESCE(MAX(m.comments), 0) AS comments
                FROM posts p
                LEFT JOIN metrics m ON m.post_id = p.id
                WHERE p.status = 'published' AND p.topic IS NOT NULL AND TRIM(p.topic) != ''
                GROUP BY p.id, p.topic, p.published_at
                ORDER BY (COALESCE(MAX(m.views), 0) + COALESCE(MAX(m.likes), 0) * 2 + COALESCE(MAX(m.comments), 0) * 3) DESC,
                         p.published_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        topics = [_clean(row[1]) for row in rows if row and row[1]]
        return topics or fallback
    except Exception:
        return fallback


def _topic_cluster(topic: str, winners: Iterable[str], trends: Iterable[str]) -> str:
    candidates = [topic, *winners, *trends]
    keywords = [
        "evrak", "onay", "vardiya", "kayb", "durum", "maliyet", "bakım", "kalite",
        "tedarik", "depo", "rapor", "süreç", "otomasyon", "fabrika", "üretim",
    ]
    for text in candidates:
        lower = _clean(text).lower()
        for keyword in keywords:
            if keyword in lower:
                return keyword
    return "operasyon"


def build_hook_variants(
    package: dict[str, Any],
    *,
    platform: str,
    brand_memory: dict[str, Any],
    radar: dict[str, Any],
    limit: int = 3,
) -> list[dict[str, Any]]:
    platform = (platform or "instagram").lower()
    topic = _clean(str(package.get("topic") or package.get("title") or brand_memory.get("value_proposition") or ""))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    trends = list(radar.get("trend_signals") or [])[:5]
    competitors = list(radar.get("competitor_signals") or [])[:5]
    value_prop = _clean(str(brand_memory.get("value_proposition") or "Operasyonel kaybı görünür kıl"))
    trend_hint = _clean(trends[0] if trends else topic)

    base_variants = [
        {
            "id": "pain",
            "angle": "pain",
            "headline": _truncate_words(f"Bu kayıp sessizce büyüyor", 7),
            "subtext": _truncate_words(f"{topic} tarafında asıl para burada kayboluyor.", 11),
            "voiceover": _truncate_words(f"Bu kayıp sessizce büyüyor.", 10),
        },
        {
            "id": "contrarian",
            "angle": "contrarian",
            "headline": _truncate_words(f"Daha fazla ekip değil, daha iyi akış", 7),
            "subtext": _truncate_words(f"{value_prop} trendden önce sonuç üretir.", 11),
            "voiceover": _truncate_words(f"Daha fazla ekip değil, daha iyi akış.", 10),
        },
        {
            "id": "diagnostic",
            "angle": "diagnostic",
            "headline": _truncate_words(f"Sizde de bilgi vardiyada kayboluyor mu?", 7),
            "subtext": _truncate_words(f"{trend_hint} gündemdeyken en pahalı şey gecikme.", 11),
            "voiceover": _truncate_words(f"Sizde de bilgi vardiyada kayboluyor mu?", 10),
        },
    ]

    variants: list[dict[str, Any]] = []
    for index, variant in enumerate(base_variants[:limit]):
        score = 6
        headline = variant["headline"]
        subtext = variant["subtext"]
        voiceover = variant["voiceover"]

        if len(headline.split()) <= 7:
            score += 1
        if any(word in headline.lower() for word in ["kayıp", "akış", "vardiya", "sorun", "kayboluyor"]):
            score += 1
        if "?" in headline:
            score += 1
        if any(word in subtext.lower() for word in ["para", "kayb", "zaman", "gecik", "onay", "evrak"]):
            score += 1
        if any(word in voiceover.lower() for word in ["kayıp", "akış", "vardiya", "akış"]):
            score += 1
        if competitors:
            score += 1 if index == 1 else 0
        if platform in TEXT_PLATFORMS and index == 2:
            score += 1
        if platform in VIDEO_PLATFORMS and index == 0:
            score += 1

        variants.append(
            {
                **variant,
                "platform": platform,
                "score": min(10, score),
                "reason": "manual_scoring",
                "cta_keyword": cta_keyword,
                "trend_hint": trend_hint,
                "competitor_hint": competitors[:3],
            }
        )

    variants.sort(key=lambda item: (item["score"], item["id"]), reverse=True)
    _safe_json_write(VARIANT_FILE, variants)
    return variants


def select_hook_variant(variants: list[dict[str, Any]]) -> dict[str, Any]:
    if not variants:
        return {}
    return deepcopy(max(variants, key=lambda item: item.get("score", 0)))


def build_series_plan(
    package: dict[str, Any],
    *,
    brand_memory: dict[str, Any],
    radar: dict[str, Any],
    winner_topics: Iterable[str],
    episodes: int = 3,
) -> dict[str, Any]:
    topic = _clean(str(package.get("topic") or package.get("title") or brand_memory.get("value_proposition") or ""))
    cluster = _topic_cluster(topic, winner_topics, radar.get("trend_signals") or [])
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()

    sequence = [
        {
            "episode": 1,
            "angle": "problem",
            "promise": f"{cluster} tarafında gerçek kaybı göster",
            "hook": f"{topic} neden sessizce büyüyor?",
        },
        {
            "episode": 2,
            "angle": "proof",
            "promise": "Kayıp nerede oluşuyor, nasıl görünür olur?",
            "hook": f"{topic} içindeki en pahalı adım hangisi?",
        },
        {
            "episode": 3,
            "angle": "solution",
            "promise": f"{cta_keyword} ile hızlı analiz ve sonraki adım",
            "hook": f"Bu akışı bugün nasıl düzeltebiliriz?",
        },
    ][:episodes]

    series = {
        "series_name": f"{cluster.title()} Serisi",
        "cluster": cluster,
        "episodes": sequence,
        "cta_keyword": cta_keyword,
        "hook_reference": topic,
        "winner_topics": list(winner_topics)[:5],
        "trend_reference": list(radar.get("trend_signals") or [])[:5],
    }
    _safe_json_write(SERIES_FILE, series)
    return series


def build_cover_copy(
    package: dict[str, Any],
    *,
    brand_memory: dict[str, Any],
    radar: dict[str, Any],
    variant: dict[str, Any] | None = None,
) -> dict[str, Any]:
    topic = _clean(str(package.get("topic") or package.get("title") or brand_memory.get("value_proposition") or ""))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    trend_hint = _clean((radar.get("trend_signals") or [topic])[0] if (radar.get("trend_signals") or []) else topic)
    selected = variant or {}
    headline = _clean(selected.get("headline") or topic)

    cover = {
        "title": _truncate_words(headline or topic, 7),
        "subtitle": _truncate_words(f"{trend_hint} | {cta_keyword}", 9),
        "style": (radar.get("visual_standard") or {}).get("style", "high-contrast clean"),
        "color_rule": (radar.get("visual_standard") or {}).get("color_rule", "dark premium palette"),
        "promise": _truncate_words(selected.get("subtext") or topic, 10),
    }
    return cover


def enrich_content_package(
    package: dict[str, Any],
    *,
    platform: str,
    brand_memory: dict[str, Any],
    radar: dict[str, Any],
    winner_topics: Iterable[str],
) -> dict[str, Any]:
    out = deepcopy(package)
    platform = (platform or "instagram").lower()
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()

    out["topic_cluster"] = _topic_cluster(
        _clean(str(out.get("topic") or out.get("title") or "")),
        winner_topics,
        radar.get("trend_signals") or [],
    )
    out["trend_signals"] = list(radar.get("trend_signals") or [])[:8]
    out["competitor_signals"] = list(radar.get("competitor_signals") or [])[:8]
    out["retention_targets"] = {
        "first_2s": "stop_scroll",
        "first_3s": "problem_identification",
        "midpoint": "proof_or_comparison",
        "completion": "cta_or_next_step",
    }
    out["distribution_plan"] = {
        "platforms": list(radar.get("video_platforms") or [platform]),
        "best_hours": list(radar.get("best_hours") or [9, 12, 18, 21]),
        "story_after_video": platform in VIDEO_PLATFORMS,
        "carousel_after_video": platform in {"instagram", "linkedin", "facebook"},
    }
    out["post_publish_adaptation"] = {
        "rewrite_hook_if": "retention_low",
        "rewrite_caption_if": "cta_weak",
        "repurpose_to_story": True,
        "repurpose_to_carousel": platform in {"instagram", "linkedin", "facebook"},
    }
    out["hook_variants"] = build_hook_variants(
        out,
        platform=platform,
        brand_memory=brand_memory,
        radar=radar,
        limit=3,
    )
    out["selected_hook_variant"] = select_hook_variant(out["hook_variants"])
    out["series_plan"] = build_series_plan(
        out,
        brand_memory=brand_memory,
        radar=radar,
        winner_topics=winner_topics,
        episodes=3,
    )
    out["cover"] = build_cover_copy(
        out,
        brand_memory=brand_memory,
        radar=radar,
        variant=out["selected_hook_variant"],
    )
    out["content_cluster"] = out["topic_cluster"]
    out["cta_keyword"] = cta_keyword

    if platform in VIDEO_PLATFORMS:
        scenes = out.get("scenes") or []
        if isinstance(scenes, list) and scenes:
            first = deepcopy(scenes[0]) if isinstance(scenes[0], dict) else {"headline": str(scenes[0])}
            first["headline"] = _truncate_words(out["selected_hook_variant"].get("headline") or first.get("headline") or "", 7)
            first["subtext"] = _truncate_words(out["selected_hook_variant"].get("subtext") or first.get("subtext") or "", 12)
            first["voiceover"] = _truncate_words(out["selected_hook_variant"].get("voiceover") or first.get("voiceover") or "", 10)
            first["badge"] = first.get("badge") or "VELRIX AI"
            scenes[0] = first
            out["scenes"] = scenes

        if scenes and isinstance(scenes[-1], dict):
            scenes[-1]["cta_keyword"] = cta_keyword
            scenes[-1]["voiceover"] = _truncate_words(f"Yoruma {cta_keyword} yaz.", 10)
            out["scenes"] = scenes

    else:
        text = _clean(str(out.get("text") or out.get("caption") or ""))
        if cta_keyword not in text.upper():
            text = f"{text} Yoruma {cta_keyword} yaz.".strip()
        out["text"] = text

    out["quality_gate_snapshot"] = apply_quality_gate(
        out,
        platform=platform,
        brand_memory=brand_memory,
        radar=radar,
    ).get("quality_gate", {})
    return out


def refresh_memory_snapshot(
    brand_memory: dict[str, Any],
    radar: dict[str, Any],
    *,
    enabled_platforms: Iterable[str],
    winner_topics: Iterable[str],
    content_mix: dict[str, Any],
    latest_packages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    latest_packages = latest_packages or []
    snapshot = {
        "updated_at": _now_iso(),
        "brand": brand_memory.get("brand_name", ""),
        "enabled_platforms": list(dict.fromkeys(enabled_platforms)),
        "winner_topics": list(winner_topics)[:10],
        "trend_signals": list(radar.get("trend_signals") or [])[:10],
        "competitor_signals": list(radar.get("competitor_signals") or [])[:10],
        "content_mix": content_mix,
        "latest_packages": [
            {
                "platform": pkg.get("platform", ""),
                "topic": pkg.get("topic", ""),
                "score": pkg.get("quality_gate_snapshot", {}).get("score", 0),
                "cta": pkg.get("cta_keyword", ""),
                "cluster": pkg.get("content_cluster", ""),
            }
            for pkg in latest_packages[:8]
        ],
    }
    store_memory(snapshot)
    _safe_json_write(MEMORY_FILE, snapshot)
    _safe_json_write(RETENTION_FILE, snapshot)
    return snapshot
