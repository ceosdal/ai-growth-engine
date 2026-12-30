from __future__ import annotations
import json, os
from datetime import datetime
from pathlib import Path
from typing import Any
import requests

from .config import TZ_TR

INSIGHTS_PATH = Path("data/performance_insights.json")
GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v21.0")

def _get_ig_creds() -> tuple[str, str]:
    token = (
        os.getenv("IG_ACCESS_TOKEN")
        or os.getenv("INSTAGRAM_ACCESS_TOKEN")
        or os.getenv("META_ACCESS_TOKEN")
        or os.getenv("FB_PAGE_ACCESS_TOKEN")
        or ""
    ).strip()
    user_id = (
        os.getenv("IG_USER_ID")
        or os.getenv("INSTAGRAM_USER_ID")
        or os.getenv("INSTAGRAM_BUSINESS_ID")
        or os.getenv("IG_BUSINESS_ID")
        or ""
    ).strip()
    return token, user_id

def _fetch_media_insights(media_id: str, token: str) -> dict[str, int]:
    metrics = "reach,saved,shares,likes,comments,total_interactions"
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{media_id}/insights"
    try:
        r = requests.get(url, params={"metric": metrics, "access_token": token}, timeout=20)
        if r.status_code != 200:
            return {}
        out: dict[str, int] = {}
        for item in r.json().get("data", []):
            name = item.get("name")
            vals = item.get("values", [])
            if name and vals:
                out[name] = int(vals[0].get("value", 0) or 0)
        return out
    except Exception:
        return {}

def refresh_performance_insights(limit: int = 20) -> dict[str, Any]:
    token, user_id = _get_ig_creds()
    if not token or not user_id:
        return {"status": "skipped_missing_ig_creds"}

    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{user_id}/media"
    try:
        r = requests.get(
            url,
            params={
                "fields": "id,caption,media_type,timestamp,like_count,comments_count",
                "limit": limit,
                "access_token": token,
            },
            timeout=25,
        )
        r.raise_for_status()
        items = r.json().get("data", [])
    except Exception as e:
        return {"status": "error", "detail": str(e)[:200]}

    scored: list[dict[str, Any]] = []
    for m in items:
        mid = m.get("id", "")
        ins = _fetch_media_insights(mid, token) if mid else {}
        likes = int(ins.get("likes", m.get("like_count", 0)) or 0)
        comments = int(ins.get("comments", m.get("comments_count", 0)) or 0)
        saved = int(ins.get("saved", 0) or 0)
        shares = int(ins.get("shares", 0) or 0)
        reach = int(ins.get("reach", 0) or 0)

        # Kesfet + B2B musteri niyeti agirlikli puanlama
        score = (saved * 6) + (shares * 5) + (comments * 4) + (likes * 1.5) + (reach * 0.03)
        caption = (m.get("caption") or "").strip()
        hook = caption.splitlines()[0][:140] if caption else ""
        if hook:
            scored.append({
                "id": mid,
                "hook": hook,
                "media_type": m.get("media_type", ""),
                "timestamp": m.get("timestamp", ""),
                "reach": reach,
                "saved": saved,
                "shares": shares,
                "comments": comments,
                "likes": likes,
                "score": round(score, 2),
            })

    scored.sort(key=lambda x: x["score"], reverse=True)
    top_hooks = [x["hook"] for x in scored[:5]]
    weak_hooks = [x["hook"] for x in scored[-3:]] if len(scored) >= 6 else []

    payload = {
        "updated_at": datetime.now(TZ_TR).isoformat(),
        "analyzed_count": len(scored),
        "top_hooks": top_hooks,
        "weak_hooks": weak_hooks,
        "top_items": scored[:5],
    }
    INSIGHTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    INSIGHTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": "ok", "analyzed": len(scored), "top_hooks": top_hooks[:3]}

def load_insights_summary() -> str:
    if not INSIGHTS_PATH.exists():
        return ""
    try:
        data = json.loads(INSIGHTS_PATH.read_text(encoding="utf-8"))
        top = data.get("top_hooks", [])
        weak = data.get("weak_hooks", [])
        if not top:
            return ""
        parts = [f"En yüksek etkileşim/kaydetme alan kancalar: {json.dumps(top, ensure_ascii=False)}."]
        if weak:
            parts.append(f"Zayıf kalan kancalardan (bu tonda yazma): {json.dumps(weak, ensure_ascii=False)}.")
        return " ".join(parts)
    except Exception:
        return ""
