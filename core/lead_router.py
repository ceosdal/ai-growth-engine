from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from core.analytics_optimizer import TZ_TR, get_conn
except Exception:  # pragma: no cover
    TZ_TR = None  # type: ignore[assignment]
    get_conn = None  # type: ignore[assignment]

LEAD_FILE = Path("data/lead_queue.json")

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
    "dm",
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


def draft_reply(brand_memory: dict[str, Any], post_topic: str, comment_text: str) -> dict[str, str]:
    classification = classify_comment(comment_text)
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    topic = _clean(post_topic) or "bu süreç"

    if classification["category"] == "spam":
        return {"action": "ignore", "category": "spam", "reply": ""}
    if classification["category"] == "technical":
        reply = f"Kısa cevap: {topic} için entegrasyon ve güvenlik yapısı net planlanabilir. İstersen {cta_keyword} yaz, kısa teknik çerçeveyi paylaşayım."
        return {"action": "reply", "category": "technical", "reply": reply}
    if classification["category"] == "lead":
        reply = f"Bu konu tam süreç analizi gerektiriyor. {cta_keyword} yazarsan sana uygun çerçeveyi çıkarayım.{(' ' + contact_url) if contact_url else ''}"
        return {"action": "reply", "category": "lead", "reply": reply.strip()}
    reply = f"Aynen, {topic} tarafında sorun genelde burada büyüyor. {cta_keyword} yazarsan kısa bir süreç özeti paylaşayım."
    return {"action": "reply", "category": "general", "reply": reply}


def triage_comments(
    brand_memory: dict[str, Any],
    publishers: dict[str, Any],
    *,
    max_posts_per_platform: int = 4,
    max_comments_per_post: int = 15,
) -> dict[str, int]:
    """Fetch recent comments for published posts, classify them and queue leads."""
    queue = _safe_json_load(LEAD_FILE, [])
    if not isinstance(queue, list):
        queue = []

    counts = {"lead": 0, "technical": 0, "general": 0, "spam": 0}
    if get_conn is None:
        _safe_json_write(LEAD_FILE, queue)
        return counts

    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT id, platform, external_id, topic
                FROM posts
                WHERE status = 'published' AND external_id IS NOT NULL
                ORDER BY published_at DESC
                LIMIT 40
                """
            ).fetchall()
    except Exception:
        rows = []

    grouped: dict[str, list[Any]] = {}
    for row in rows:
        grouped.setdefault(row["platform"], []).append(row)

    for platform, posts in grouped.items():
        publisher = publishers.get(platform)
        if not publisher or not getattr(publisher, "supports_comments", False) or not hasattr(publisher, "fetch_comments"):
            continue

        for row in posts[:max_posts_per_platform]:
            try:
                comments = publisher.fetch_comments(row["external_id"])
            except Exception:
                comments = []

            for comment in comments[:max_comments_per_post]:
                text = comment.get("text", "") if isinstance(comment, dict) else str(comment)
                classification = classify_comment(text)
                draft = draft_reply(brand_memory, row["topic"], text)
                counts[classification["category"]] += 1
                queue.append(
                    {
                        "ts": _now_iso(),
                        "platform": platform,
                        "post_id": row["id"],
                        "external_id": row["external_id"],
                        "comment_id": comment.get("id", "") if isinstance(comment, dict) else "",
                        "text": text,
                        "category": classification["category"],
                        "reason": classification["reason"],
                        "action": draft["action"],
                        "reply": draft["reply"],
                    }
                )

    _safe_json_write(LEAD_FILE, queue[-300:])
    return counts


# Backward-compatible name used by the autopilot.
def triage_latest_comments(
    brand_memory: dict[str, Any],
    publishers: dict[str, Any],
    *,
    max_posts_per_platform: int = 4,
    max_comments_per_post: int = 15,
) -> dict[str, int]:
    return triage_comments(
        brand_memory,
        publishers,
        max_posts_per_platform=max_posts_per_platform,
        max_comments_per_post=max_comments_per_post,
    )
