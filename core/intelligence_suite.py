from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

import requests

try:
    from core.analytics_optimizer import TZ_TR, get_conn
except Exception:  # pragma: no cover
    TZ_TR = None  # type: ignore[assignment]
    get_conn = None  # type: ignore[assignment]

MEMORY_FILE = Path("data/content_memory.json")
LEAD_FILE = Path("data/lead_queue.json")
RADAR_FILE = Path("data/radar_bundle.json")

VIDEO_PLATFORMS = ["youtube", "instagram", "facebook", "tiktok"]
TEXT_PLATFORMS = ["linkedin"]

PROHIBITED_PHRASES = {
    "inanılmaz",
    "çığır açan",
    "devrim niteliğinde",
    "yapay zeka devrimi",
    "gizli maliyet",
    "görünmeyen maliyet",
    "her şeyi değiştirir",
    "garanti sonuç",
    "mükemmel çözüm",
}

LEAD_KEYWORDS = {
    "fiyat",
    "ücret",
    "demo",
    "nasıl çalışır",
    "nasıl kurulur",
    "uygulanır mı",
    "teklif",
    "detay",
    "iletişim",
    "analiz",
    "checklist",
    "onay",
    "rapor",
    "süreç",
}

TECHNICAL_KEYWORDS = {
    "api",
    "entegrasyon",
    "güvenlik",
    "kvkk",
    "oauth",
    "token",
    "webhook",
    "yazılım",
    "kurulum",
    "sistem",
}

SPAM_KEYWORDS = {
    "takip et",
    "link in bio",
    "telegram",
    "casino",
    "bet",
    "bitcoin pump",
    "kripto",
}


def _now_iso() -> str:
    if TZ_TR is not None:
        return datetime.now(TZ_TR).isoformat()
    return datetime.utcnow().isoformat()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = _clean(text).split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(".,;:")


def _safe_json_load(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _safe_json_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _rss_titles(url: str, limit: int = 6) -> list[str]:
    import xml.etree.ElementTree as ET

    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        titles: list[str] = []
        for item in root.findall(".//item/title"):
            txt = _clean(item.text or "")
            if txt and txt not in titles:
                titles.append(txt)
            if len(titles) >= limit:
                break
        return titles
    except Exception:
        return []


def _reddit_titles(subreddit: str, limit: int = 4) -> list[str]:
    try:
        resp = requests.get(
            f"https://www.reddit.com/r/{subreddit}/hot.json?limit={limit}",
            timeout=10,
            headers={"User-Agent": "velrix-autopilot/1.0"},
        )
        resp.raise_for_status()
        data = resp.json()
        out: list[str] = []
        for child in data.get("data", {}).get("children", []):
            title = _clean(child.get("data", {}).get("title") or "")
            if title and title not in out:
                out.append(title)
        return out
    except Exception:
        return []


def _hn_titles(limit: int = 4) -> list[str]:
    try:
        resp = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        resp.raise_for_status()
        ids = resp.json()[:limit]
        out: list[str] = []
        for hid in ids:
            item = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{hid}.json",
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            ).json()
            title = _clean(item.get("title") or "")
            if title and title not in out:
                out.append(title)
        return out
    except Exception:
        return []


def build_trend_signals(brand: dict[str, Any], limit: int = 12) -> list[str]:
    queries = [
        "https://trends.google.com/trending/rss?geo=TR",
        "https://news.google.com/rss/search?q=yapay+zeka+OR+otomasyon+OR+sanayi&hl=tr&gl=TR&ceid=TR:tr",
    ]
    trends: list[str] = []
    for url in queries:
        for title in _rss_titles(url, limit=limit):
            if title not in trends:
                trends.append(title)
            if len(trends) >= limit:
                break
        if len(trends) >= limit:
            break

    if len(trends) < limit:
        for title in _reddit_titles("manufacturing", 4) + _reddit_titles("automation", 4):
            if title not in trends:
                trends.append(title)
            if len(trends) >= limit:
                break

    if len(trends) < limit:
        for title in _hn_titles(4):
            if title not in trends:
                trends.append(title)
            if len(trends) >= limit:
                break

    if not trends:
        pillars = brand.get("content_pillars", []) or [brand.get("value_proposition", "Operasyonel verimlilik")]
        trends = [_clean(str(p)) for p in pillars[:limit] if _clean(str(p))]

    return trends[:limit]


def build_competitor_signals(brand: dict[str, Any], limit: int = 10) -> list[str]:
    pillar_text = " ".join([str(x) for x in (brand.get("content_pillars") or [])])
    competitor_keywords = brand.get("competitor_keywords") or [
        "AI business automation",
        "manufacturing operations software",
        "workflow automation",
        "B2B lead generation",
    ]
    queries: list[str] = []
    for q in competitor_keywords:
        queries.append(q)
    if pillar_text:
        queries.append(pillar_text)
    queries.append("fabrika operasyon yazılımı")
    queries.append("üretim iş akışı otomasyon")

    out: list[str] = []
    for q in queries:
        url = f"https://news.google.com/rss/search?q={quote(q)}&hl=tr&gl=TR&ceid=TR:tr"
        for title in _rss_titles(url, limit=4):
            if title not in out:
                out.append(title)
            if len(out) >= limit:
                return out[:limit]
    return out[:limit]


def build_radar_bundle(brand: dict[str, Any], enabled_platforms: Iterable[str]) -> dict[str, Any]:
    enabled_list = list(dict.fromkeys(enabled_platforms))
    video_platforms = [p for p in VIDEO_PLATFORMS if p in enabled_list]
    text_platforms = [p for p in TEXT_PLATFORMS if p in enabled_list]
    schedule = brand.get("posting_schedule", {}) or {}
    candidate_hours = schedule.get("candidate_hours_tr", [9, 12, 13, 17, 18, 20, 21])

    radar = {
        "timestamp": _now_iso(),
        "enabled_platforms": enabled_list,
        "video_platforms": video_platforms,
        "text_platforms": text_platforms,
        "best_hours": candidate_hours,
        "trend_signals": build_trend_signals(brand),
        "competitor_signals": build_competitor_signals(brand),
        "visual_standard": {
            "style": "high-contrast clean",
            "tone": "professional",
            "readability": "large captions",
            "motion": "fast but not chaotic",
            "color_rule": "dark premium palette",
            "cover_rule": "one idea, one promise",
        },
        "platform_mix": {
            "video_daily_cap": min(4, max(1, len(video_platforms) or 1)),
            "linkedin_daily_cap": 1 if text_platforms else 0,
        },
        "banned_phrases": sorted(PROHIBITED_PHRASES),
    }
    return radar


def score_content_package(package: dict[str, Any], platform: str) -> dict[str, Any]:
    platform = (platform or "instagram").lower()
    score = 10
    flags: list[str] = []

    title = _clean(str(package.get("title") or package.get("topic") or ""))
    caption = _clean(str(package.get("caption") or package.get("text") or ""))
    scenes = package.get("scenes") or []
    hook = scenes[0] if scenes and isinstance(scenes[0], dict) else {}
    hook_headline = _clean(str(hook.get("headline") or ""))
    hook_voiceover = _clean(str(hook.get("voiceover") or ""))

    if platform in {"instagram", "youtube", "facebook", "tiktok"}:
        if len(title.split()) > 8:
            score -= 1
            flags.append("title_too_long")
        if len(scenes) < 4:
            score -= 2
            flags.append("too_few_scenes")
        if len(hook_headline.split()) > 7:
            score -= 2
            flags.append("hook_too_long")
        if len(hook_voiceover.split()) > 10:
            score -= 1
            flags.append("voiceover_too_long")
        if not any(k in caption.lower() for k in ["yoruma", "dm", "analiz", "checklist", "onay", "rapor"]):
            score -= 2
            flags.append("weak_cta")
        if not any(any(token in str(scene).lower() for token in ["metric", "bar", "comparison", "önce", "sonra", "kayıp", "fark"]) for scene in scenes if isinstance(scene, dict)):
            score -= 1
            flags.append("no_metric_or_comparison")
        if not any(token in caption.lower() for token in ["?", "sorun", "kayb", "süre", "maliyet"]):
            score -= 1
            flags.append("no_problem_language")
    else:
        text = caption or _clean(str(package.get("text") or ""))
        if len(text) < 300:
            score -= 2
            flags.append("linkedin_too_short")
        if text.count("\n") < 2:
            score -= 1
            flags.append("few_line_breaks")
        if "?" not in text:
            score -= 1
            flags.append("no_question_hook")
        if not any(k in text.lower() for k in ["yoruma", "analiz", "checklist", "onay"]):
            score -= 1
            flags.append("weak_linkedin_cta")

    prohibited_hits = [p for p in PROHIBITED_PHRASES if p in (title.lower() + " " + caption.lower())]
    if prohibited_hits:
        score -= 2
        flags.append("cliche_language")

    score = max(1, min(10, score))
    return {"score": score, "flags": flags, "title": title, "caption": caption}


def _improve_video_package(package: dict[str, Any], brand_memory: dict[str, Any], radar: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    value_prop = _clean(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))
    trends = radar.get("trend_signals") or []

    out["quality_gate"] = {
        "score": score_content_package(out, "instagram")["score"],
        "cta_keyword": cta_keyword,
        "hooks_from_radar": trends[:3],
    }
    out["visual_standard"] = radar.get("visual_standard", {})
    out["distribution_strategy"] = {
        "platforms": radar.get("video_platforms") or VIDEO_PLATFORMS,
        "story_after_video": True,
        "carousel_after_video": True,
    }

    title = _clean(str(out.get("title") or out.get("topic") or value_prop))
    out["title"] = _truncate_words(title, 8)

    caption = _clean(str(out.get("caption") or out.get("text") or ""))
    if not caption:
        caption = f"{value_prop}."
    if cta_keyword not in caption.upper():
        caption = f"{caption} Yoruma {cta_keyword} yaz."
    out["caption"] = caption

    scenes = out.get("scenes") or []
    if isinstance(scenes, list) and scenes:
        refined: list[dict[str, Any]] = []
        for idx, scene in enumerate(scenes[:5]):
            if not isinstance(scene, dict):
                scene = {"headline": str(scene), "subtext": str(scene), "voiceover": str(scene)}
            item = deepcopy(scene)
            item["headline"] = _truncate_words(str(item.get("headline") or item.get("title") or value_prop), 7 if idx == 0 else 8)
            item["subtext"] = _truncate_words(str(item.get("subtext") or item.get("body") or ""), 12)
            item["voiceover"] = _truncate_words(str(item.get("voiceover") or item.get("narration") or item["headline"]), 10)
            item.setdefault("badge", "VELRIX AI" if idx == 0 else "")
            if idx == len(scenes[:5]) - 1:
                item["cta_keyword"] = cta_keyword
                item["voiceover"] = _truncate_words(f"Yoruma {cta_keyword} yaz.", 10)
            refined.append(item)
        out["scenes"] = refined

    return out


def _improve_linkedin_package(package: dict[str, Any], brand_memory: dict[str, Any], radar: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    value_prop = _clean(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))
    text = _clean(str(out.get("text") or out.get("caption") or ""))
    if not text:
        text = f"{value_prop}."
    opener = text.split(".")[0]
    if "?" not in opener:
        opener = f"{opener}."
    body = [
        opener,
        "",
        f"• {value_prop}",
        f"• Çalışanlar değil süreçler yavaşlatıyor.",
        f"• Ölçülmeyen kayıp tekrar eder.",
        "",
        f"Sizce kayıp en çok nerede büyüyor: evrakta mı, onayda mı, vardiya devrinde mi?",
        f"Yoruma {cta_keyword} yazarsanız kısa bir analiz paylaşırım.",
    ]
    out["text"] = "\n".join(body).strip()
    out["quality_gate"] = {
        "score": score_content_package(out, "linkedin")["score"],
        "cta_keyword": cta_keyword,
        "hooks_from_radar": (radar.get("trend_signals") or [])[:3],
    }
    out["visual_standard"] = radar.get("visual_standard", {})
    return out


def apply_quality_gate(
    package: dict[str, Any],
    *,
    platform: str,
    brand_memory: dict[str, Any],
    radar: dict[str, Any] | None = None,
) -> dict[str, Any]:
    radar = radar or {}
    platform = (platform or "instagram").lower()
    scored = score_content_package(package, platform)

    out = deepcopy(package)
    out["content_score"] = scored["score"]
    out["content_flags"] = scored["flags"]
    out["visual_standard"] = radar.get("visual_standard", {})
    out["radar_context"] = {
        "trend_signals": (radar.get("trend_signals") or [])[:5],
        "competitor_signals": (radar.get("competitor_signals") or [])[:5],
    }

    if platform in TEXT_PLATFORMS:
        out = _improve_linkedin_package(out, brand_memory, radar)
    else:
        out = _improve_video_package(out, brand_memory, radar)

    out["quality_gate"] = {
        "score": score_content_package(out, platform)["score"],
        "platform": platform,
        "hooks_from_radar": (radar.get("trend_signals") or [])[:3],
        "competitor_watch": (radar.get("competitor_signals") or [])[:3],
    }
    return out


def classify_comment(text: str) -> dict[str, str]:
    raw = _clean(text)
    lower = raw.lower()

    if not raw:
        return {"category": "general", "action": "ignore", "reason": "empty"}

    if any(k in lower for k in SPAM_KEYWORDS):
        return {"category": "spam", "action": "ignore", "reason": "spam_keywords"}

    if any(k in lower for k in LEAD_KEYWORDS):
        return {"category": "lead", "action": "reply", "reason": "intent_signal"}

    if any(k in lower for k in TECHNICAL_KEYWORDS):
        return {"category": "technical", "action": "reply", "reason": "technical_signal"}

    if any(q in lower for q in ["nasıl", "ne zaman", "neden", "hangi", "uygun mu", "uygulanır mı"]):
        return {"category": "lead", "action": "reply", "reason": "question_signal"}

    return {"category": "general", "action": "reply", "reason": "normal"}


def draft_comment_reply(brand_memory: dict[str, Any], post_topic: str, comment_text: str) -> dict[str, str]:
    classified = classify_comment(comment_text)
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    topic = _clean(post_topic) or "bu süreç"

    if classified["category"] == "spam":
        return {"action": "ignore", "category": "spam", "reply": ""}

    if classified["category"] == "technical":
        reply = f"Kısa cevap: {topic} için entegrasyon ve güvenlik yapısı net planlanabilir. İstersen {cta_keyword} yaz, kısa teknik çerçeveyi paylaşayım."
        return {"action": "reply", "category": "technical", "reply": reply}

    if classified["category"] == "lead":
        reply = f"Bu konu tam süreç analizi gerektiriyor. {cta_keyword} yazarsan sana uygun çerçeveyi çıkarayım.{(' ' + contact_url) if contact_url else ''}"
        return {"action": "reply", "category": "lead", "reply": reply.strip()}

    reply = f"Aynen, {topic} tarafında sorun genelde burada büyüyor. {cta_keyword} yazarsan kısa bir süreç özeti paylaşayım."
    return {"action": "reply", "category": "general", "reply": reply}


def triage_comments(
    brand_memory: dict[str, Any],
    publishers: dict[str, Any],
    *,
    max_comments_per_platform: int = 15,
) -> dict[str, int]:
    queue = _safe_json_load(LEAD_FILE, [])
    if not isinstance(queue, list):
        queue = []

    counts = {"lead": 0, "technical": 0, "general": 0, "spam": 0}
    for platform, publisher in publishers.items():
        if not getattr(publisher, "supports_comments", False) or not hasattr(publisher, "fetch_comments"):
            continue

        try:
            comments = publisher.fetch_comments(getattr(publisher, "last_external_id", "") or "")
        except Exception:
            comments = []

        for comment in comments[:max_comments_per_platform]:
            text = comment.get("text", "") if isinstance(comment, dict) else str(comment)
            classification = classify_comment(text)
            counts[classification["category"]] += 1
            reply = draft_comment_reply(brand_memory, brand_memory.get("brand_name", ""), text)
            queue.append(
                {
                    "ts": _now_iso(),
                    "platform": platform,
                    "comment_id": comment.get("id", "") if isinstance(comment, dict) else "",
                    "text": text,
                    "category": classification["category"],
                    "action": reply["action"],
                    "reply": reply["reply"],
                }
            )

    _safe_json_write(LEAD_FILE, queue[-200:])
    return counts


def store_memory(snapshot: dict[str, Any]) -> None:
    payload = {
        "updated_at": _now_iso(),
        **snapshot,
    }
    _safe_json_write(MEMORY_FILE, payload)
    _safe_json_write(RADAR_FILE, payload)


def recent_winner_topics(limit: int = 10) -> list[str]:
    if get_conn is None:
        return []

    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT topic
                FROM posts
                WHERE status = 'published' AND topic IS NOT NULL AND TRIM(topic) != ''
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [_clean(r[0]) for r in rows if r and r[0]]
    except Exception:
        return []


def build_content_mix(enabled_platforms: Iterable[str]) -> dict[str, Any]:
    enabled = list(dict.fromkeys(enabled_platforms))
    video_platforms = [p for p in VIDEO_PLATFORMS if p in enabled]
    text_platforms = [p for p in TEXT_PLATFORMS if p in enabled]
    return {
        "video_platforms": video_platforms,
        "text_platforms": text_platforms,
        "video_daily_cap": min(4, max(1, len(video_platforms) or 1)),
        "linkedin_daily_cap": 1 if text_platforms else 0,
    }
