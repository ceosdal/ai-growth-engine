from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from core.analytics_optimizer import TZ_TR, get_conn

PLAN_JSON = Path("data/growth_command_center.json")
PLAN_MD = Path("data/growth_command_center.md")


def _now() -> datetime:
    return datetime.now(TZ_TR)


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _safe_json(text: Any) -> dict[str, Any]:
    try:
        if not text:
            return {}
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _avg(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 2)


def _platform_rows(since: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.platform,
                   COUNT(*) AS total_cnt,
                   SUM(CASE WHEN p.status = 'published' THEN 1 ELSE 0 END) AS pub_cnt,
                   SUM(CASE WHEN p.status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt,
                   COALESCE(AVG(CASE WHEN p.status = 'published' THEN m.engagement_score END), 0) AS avg_eng,
                   COALESCE(AVG(CASE WHEN p.status = 'published' THEN p.duration_sec END), 0) AS avg_dur
            FROM posts p
            LEFT JOIN metrics m ON m.post_id = p.id
            WHERE COALESCE(p.published_at, p.scheduled_at) >= ?
            GROUP BY p.platform
            ORDER BY avg_eng DESC, pub_cnt DESC
            """,
            (since,),
        ).fetchall()
    return [dict(r) for r in rows]


def _quality_rows(since: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.platform, p.topic, p.payload_json, p.duration_bucket, p.duration_sec, p.hook_formula,
                   COALESCE(MAX(m.engagement_score), 0) AS best_eng
            FROM posts p
            LEFT JOIN metrics m ON m.post_id = p.id
            WHERE p.status = 'published' AND COALESCE(p.published_at, p.scheduled_at) >= ?
            GROUP BY p.id
            ORDER BY best_eng DESC, p.id DESC
            LIMIT 30
            """,
            (since,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        payload = _safe_json(row["payload_json"])
        director = payload.get("director_gate") or {}
        novelty = payload.get("novelty_gate") or {}
        quality = payload.get("quality_gate") or {}
        selected = payload.get("selected_hook_variant") or {}
        creative = payload.get("creative_director") or {}
        out.append(
            {
                "platform": row["platform"],
                "topic": row["topic"],
                "hook_formula": row["hook_formula"] or _clean(selected.get("angle") or ""),
                "director_score": int(director.get("score", 0) or 0),
                "novelty_score": int(novelty.get("score", 0) or 0),
                "hook_score": int(selected.get("score", 0) or 0),
                "theme": _clean(creative.get("color_grade") or creative.get("style") or payload.get("visual_theme") or ""),
                "cover_title": _clean((payload.get("cover") or {}).get("title") or ""),
                "cta": _clean(quality.get("cta_keyword") or ""),
                "duration_bucket": row["duration_bucket"],
                "duration_sec": row["duration_sec"] or 0,
                "engagement": float(row["best_eng"] or 0),
            }
        )
    return out


def _repeated_topics(since: str, limit: int = 8) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT topic, COUNT(*) AS cnt
            FROM posts
            WHERE topic IS NOT NULL AND TRIM(topic) != '' AND COALESCE(published_at, scheduled_at) >= ?
            GROUP BY topic
            HAVING cnt > 1
            ORDER BY cnt DESC, topic ASC
            LIMIT ?
            """,
            (since, limit),
        ).fetchall()
    return [f"{_clean(r['topic'])} ({int(r['cnt'])}x)" for r in rows]


def _best_platform(platform_rows: list[dict[str, Any]]) -> str:
    if not platform_rows:
        return "instagram"
    return str(platform_rows[0]["platform"] or "instagram")


def _mode_from_scores(avg_director: float, avg_novelty: float, avg_hook: float, lead_count: int, published_count: int) -> str:
    if published_count < 4:
        return "explore"
    if avg_director >= 7.5 and avg_novelty >= 6.8 and avg_hook >= 7.0 and lead_count >= 1:
        return "surge"
    if avg_director >= 6.5 and avg_novelty >= 5.8:
        return "steady"
    return "explore"


def _caps_for_mode(mode: str) -> dict[str, int]:
    if mode == "surge":
        return {"video_daily_cap": 6, "linkedin_daily_cap": 2}
    if mode == "steady":
        return {"video_daily_cap": 4, "linkedin_daily_cap": 1}
    return {"video_daily_cap": 3, "linkedin_daily_cap": 1}


def _recommendations(mode: str, best_platform: str, avg_director: float, avg_novelty: float, avg_hook: float) -> list[str]:
    recs = [
        f"Öncelik platformu: {best_platform.upper()}.",
        "İlk 2 saniyeyi daha sert hook ile aç.",
        "AI arka planı kapalı tut; premium ve temiz render kullan.",
    ]
    if mode == "surge":
        recs.append("Kazanan formatı iki farklı açıyla tekrar paketle ve gün içine yay.")
    elif mode == "steady":
        recs.append("Kazanan formatı koru ama hook çeşitliliğini artır.")
    else:
        recs.append("Yeni açıları test et; özellikle problem / before-after / comparison karışımı kullan.")
    if avg_novelty < 6.0:
        recs.append("Tekrar riskini düşürmek için son 14 günün topic havuzunu agresifçe dışla.")
    if avg_hook < 7.0:
        recs.append("Hook metinlerini 7 kelime altına çek ve soru/karşıtlık kullan.")
    if avg_director < 7.0:
        recs.append("Görsel dili daha sade tut; effect yerine typography ve ritim kullan.")
    return recs


def _experiment_plan(best_platform: str, mode: str) -> list[dict[str, str]]:
    base = [
        {"test": "Hook formatı", "variant": "pattern_interrupt vs curiosity_gap"},
        {"test": "Video süresi", "variant": "18-20s vs 21-22s"},
        {"test": "CTA", "variant": "ANALİZ vs CHECKLIST"},
    ]
    if best_platform in {"instagram", "tiktok"}:
        base.append({"test": "Tempo", "variant": "daha hızlı cut vs orta tempo"})
    if best_platform == "linkedin":
        base.append({"test": "Uzunluk", "variant": "kısa executive vs madde madde"})
    if mode == "surge":
        base.append({"test": "Amplification", "variant": "kazananı 2 açıyla yeniden paketle"})
    return base[:5]


def build_growth_command_center(brand: dict[str, Any], enabled_platforms: list[str]) -> dict[str, Any]:
    now = _now()
    since_14 = (now - timedelta(days=14)).isoformat()
    since_7 = (now - timedelta(days=7)).isoformat()

    platform_rows = _platform_rows(since_14)
    quality_rows = _quality_rows(since_14)
    repeated_topics = _repeated_topics(since_14)

    with get_conn() as conn:
        lead_count = conn.execute(
            "SELECT COUNT(*) FROM replied_comments WHERE category = 'lead' AND replied_at >= ?",
            (since_7,),
        ).fetchone()[0]
        published_count = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE status = 'published' AND COALESCE(published_at, scheduled_at) >= ?",
            (since_14,),
        ).fetchone()[0]

    avg_director = _avg([float(r["director_score"]) for r in quality_rows if r["director_score"]])
    avg_novelty = _avg([float(r["novelty_score"]) for r in quality_rows if r["novelty_score"]])
    avg_hook = _avg([float(r["hook_score"]) for r in quality_rows if r["hook_score"]])
    best_platform = _best_platform(platform_rows)
    mode = _mode_from_scores(avg_director, avg_novelty, avg_hook, int(lead_count or 0), int(published_count or 0))
    caps = _caps_for_mode(mode)

    # Allow env overrides while keeping intelligent defaults.
    try:
        env_video = int((__import__("os").getenv("VELRIX_MAX_VIDEO_CAP") or "").strip() or caps["video_daily_cap"])
        caps["video_daily_cap"] = max(1, min(env_video, 12))
    except Exception:
        pass
    try:
        env_text = int((__import__("os").getenv("VELRIX_MAX_LINKEDIN_CAP") or "").strip() or caps["linkedin_daily_cap"])
        caps["linkedin_daily_cap"] = max(0, min(env_text, 4))
    except Exception:
        pass

    enabled = list(dict.fromkeys(enabled_platforms))
    priorities = [r["platform"] for r in platform_rows if r["platform"] in enabled]
    for platform in enabled:
        if platform not in priorities:
            priorities.append(platform)

    payload = {
        "timestamp": now.isoformat(),
        "mode": mode,
        "enabled_platforms": enabled,
        "priority_platforms": priorities,
        "best_platform": best_platform,
        "caps": caps,
        "signals": {
            "avg_director": avg_director,
            "avg_novelty": avg_novelty,
            "avg_hook": avg_hook,
            "lead_count_7d": int(lead_count or 0),
            "published_count_14d": int(published_count or 0),
            "repeated_topics_14d": repeated_topics,
        },
        "recommendations": _recommendations(mode, best_platform, avg_director, avg_novelty, avg_hook),
        "experiments": _experiment_plan(best_platform, mode),
        "top_quality_rows": quality_rows[:10],
        "platform_rows": platform_rows,
        "brand": {
            "name": brand.get("brand_name", "VELRIX AI"),
            "value_proposition": brand.get("value_proposition", ""),
        },
    }
    return payload


def write_growth_command_center(
    brand: dict[str, Any],
    enabled_platforms: list[str],
    output_md: str | Path = PLAN_MD,
    output_json: str | Path = PLAN_JSON,
) -> dict[str, Any]:
    plan = build_growth_command_center(brand, enabled_platforms)
    md_path = Path(output_md)
    json_path = Path(output_json)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Velrix AI — Growth Command Center",
        "",
        f"**Son Güncelleme:** {_now().strftime('%Y-%m-%d %H:%M')} TR",
        f"**Mod:** {plan['mode'].upper()}",
        f"**Öncelikli Platform:** {plan['best_platform'].upper()}",
        "",
        "## Kotalar",
        f"- Video günlük kapasite: {plan['caps']['video_daily_cap']}",
        f"- LinkedIn günlük kapasite: {plan['caps']['linkedin_daily_cap']}",
        "",
        "## Sinyaller",
        f"- Ortalama Director skoru: {plan['signals']['avg_director']}/10",
        f"- Ortalama Novelty skoru: {plan['signals']['avg_novelty']}/10",
        f"- Ortalama Hook skoru: {plan['signals']['avg_hook']}/10",
        f"- Son 7 günde lead: {plan['signals']['lead_count_7d']}",
        f"- Son 14 günde yayınlanan: {plan['signals']['published_count_14d']}",
    ]

    if plan["signals"]["repeated_topics_14d"]:
        lines.extend(["", "## Tekrar Risk Sinyalleri"])
        for item in plan["signals"]["repeated_topics_14d"]:
            lines.append(f"- {item}")

    lines.extend(["", "## Tavsiyeler"])
    for rec in plan["recommendations"]:
        lines.append(f"- {rec}")

    lines.extend(["", "## Deney Planı"])
    for exp in plan["experiments"]:
        lines.append(f"- **{exp['test']}** → {exp['variant']}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Growth Command Center] Güncellendi -> {md_path}")
    return plan
