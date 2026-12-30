from __future__ import annotations
import json, os
from datetime import datetime
from pathlib import Path
from typing import Any
import requests

from .config import TZ_TR

HEALTH_PATH = Path("data/health_status.json")
MEMORY_PATH = Path("data/apex_memory.json")
GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v21.0")

def _check_ig_token() -> dict[str, Any]:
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
    if not token or not user_id:
        return {"ok": False, "status": "missing_secret"}
    try:
        r = requests.get(
            f"https://graph.facebook.com/{GRAPH_VERSION}/{user_id}",
            params={"fields": "id,username", "access_token": token},
            timeout=15,
        )
        if r.status_code == 200:
            return {"ok": True, "status": "valid", "username": r.json().get("username", "")}
        return {"ok": False, "status": "invalid_or_expired", "code": r.status_code}
    except Exception as e:
        return {"ok": False, "status": "check_error", "detail": str(e)[:120]}

def _check_last_publish_age() -> dict[str, Any]:
    if not MEMORY_PATH.exists():
        return {"hours_since_last": None, "status": "no_memory_yet"}
    try:
        mem = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
        last_iso = mem.get("last_publish_at") or mem.get("last_published_at")
        if not last_iso:
            return {"hours_since_last": None, "status": "never_published"}
        last_dt = datetime.fromisoformat(last_iso)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=TZ_TR)
        hours = (datetime.now(TZ_TR) - last_dt).total_seconds() / 3600.0
        return {
            "hours_since_last": round(hours, 2),
            "status": "stale" if hours > 10 else "healthy",
        }
    except Exception as e:
        return {"hours_since_last": None, "status": "parse_error", "detail": str(e)[:100]}

def run_health_check() -> dict[str, Any]:
    ig = _check_ig_token()
    age = _check_last_publish_age()
    report = {
        "checked_at": datetime.now(TZ_TR).isoformat(),
        "instagram_token": ig,
        "publish_freshness": age,
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "healthy": bool(ig.get("ok")) and age.get("status") != "stale",
    }
    HEALTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    HEALTH_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # GitHub Actions Job Summary ekranina net durum ozeti yaz
    summary_file = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if summary_file:
        icon = "🟢" if report["healthy"] else "🔴"
        lines = [
            f"### {icon} Velrix Cloud Health Check",
            f"- **Instagram Token:** `{ig.get('status')}`",
            f"- **Son Paylaşım Tazeliği:** `{age.get('status')}` ({age.get('hours_since_last')} saat)",
            f"- **Gemini API Key:** `{'present' if report['has_gemini_key'] else 'missing'}`",
        ]
        Path(summary_file).open("a", encoding="utf-8").write("\n".join(lines) + "\n")

    print(json.dumps(report, ensure_ascii=False))
    return report

if __name__ == "__main__":
    run_health_check()
