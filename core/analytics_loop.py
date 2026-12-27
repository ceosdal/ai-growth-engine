from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import requests

TR_TZ = timezone(timedelta(hours=3))
LEDGER_FILE = Path("data/inbox_published_ledger.json")
WEIGHTS_FILE = Path("data/analytics_weights.json")
LEADS_FILE = Path("data/hot_leads.json")

LEAD_KEYWORDS = (
    "velrix", "demo", "fiyat", "ücret", "ucret", "nasıl", "nasil", "link",
    "iletişim", "iletisim", "denemek", "kurulum", "fabrika", "şirket", "sirket",
    "erp", "teklif", "bilgi", "dm", "whatsapp",
)


def _load(path: Path, default: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def _save(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def record_published_drop(
    file_name: str,
    meta: dict[str, Any],
    platform_ids: dict[str, str],
) -> None:
    ledger = _load(LEDGER_FILE, {"drops": []})
    drops = ledger.get("drops") or []
    drops.append({
        "file": file_name,
        "published_at_tr": datetime.now(TR_TZ).isoformat(),
        "profile_id": meta.get("profile_id") or "punch_humor",
        "hook_type": meta.get("hook_type") or "relatable_office_chaos",
        "engine_tier": meta.get("engine_tier") or "manual_inbox",
        "platform_ids": platform_ids,
        "metrics": {},
    })
    ledger["drops"] = drops[-120:]
    _save(LEDGER_FILE, ledger)


def _notify_telegram(msg: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg[:3900]},
            timeout=15,
        )
    except Exception:
        pass


def run_analytics_and_lead_scan(publishers: dict[str, Any]) -> dict[str, Any]:
    ledger = _load(LEDGER_FILE, {"drops": []})
    leads_data = _load(LEADS_FILE, {"seen_ids": [], "leads": []})
    seen_leads = set(leads_data.get("seen_ids") or [])
    new_leads: list[dict[str, Any]] = []

    now = datetime.now(TR_TZ)
    profile_scores: dict[str, list[float]] = {}
    polled = 0

    for drop in (ledger.get("drops") or [])[-30:]:
        try:
            pub_dt = datetime.fromisoformat(drop["published_at_tr"])
            age_h = (now - pub_dt).total_seconds() / 3600.0
            if age_h > 14 * 24:
                continue
        except Exception:
            continue

        drop_eng = 0.0
        for plat, ext_id in (drop.get("platform_ids") or {}).items():
            pub = publishers.get(plat)
            if not pub or not ext_id:
                continue
            if hasattr(pub, "fetch_metrics"):
                try:
                    m = pub.fetch_metrics(ext_id) or {}
                    drop.setdefault("metrics", {})[plat] = m
                    views = float(m.get("views") or m.get("impressions") or 0)
                    likes = float(m.get("likes") or 0)
                    comments = float(m.get("comments") or 0)
                    shares = float(m.get("shares") or m.get("saves") or 0)
                    drop_eng += views * 0.02 + likes * 1.5 + comments * 5.0 + shares * 7.0
                    polled += 1
                except Exception:
                    pass

            if hasattr(pub, "fetch_comments"):
                try:
                    for c in (pub.fetch_comments(ext_id) or []):
                        cid = f"{plat}:{c.get('id') or c.get('comment_id') or ''}"
                        text = str(c.get("text") or c.get("message") or "").strip()
                        low = text.lower()
                        if not cid.endswith(":") and cid not in seen_leads and any(k in low for k in LEAD_KEYWORDS):
                            seen_leads.add(cid)
                            lead_rec = {
                                "id": cid,
                                "platform": plat,
                                "post_id": ext_id,
                                "author": c.get("author") or c.get("username") or "unknown",
                                "text": text,
                                "detected_at_tr": now.isoformat(),
                            }
                            new_leads.append(lead_rec)
                            leads_data.setdefault("leads", []).append(lead_rec)
                except Exception:
                    pass

        if drop_eng > 0:
            pid = drop.get("profile_id") or "punch_humor"
            profile_scores.setdefault(pid, []).append(drop_eng)

    # Kendi kendini egiten profil agirliklarini guncelle
    if profile_scores:
        avg_map = {k: sum(v) / len(v) for k, v in profile_scores.items()}
        total_avg = sum(avg_map.values()) or 1.0
        new_weights = {k: round(max(0.12, min(0.50, val / total_avg)), 3) for k, val in avg_map.items()}
        _save(
            WEIGHTS_FILE,
            {
                "updated_at_tr": now.isoformat(),
                "profile_weights": new_weights,
                "samples": {k: len(v) for k, v in profile_scores.items()},
            },
        )

    _save(LEDGER_FILE, ledger)
    if new_leads:
        leads_data["seen_ids"] = list(seen_leads)[-500:]
        leads_data["leads"] = (leads_data.get("leads") or [])[-200:]
        _save(LEADS_FILE, leads_data)
        summary = "\n".join(f"- [{l['platform']}] {l['author']}: {l['text'][:120]}" for l in new_leads[:5])
        _notify_telegram(f"🔥 Velrix AI Sıcak B2B Lead Yakalandı ({len(new_leads)}):\n{summary}")

    return {"polled": polled, "new_leads": len(new_leads), "profiles_scored": len(profile_scores)}


if __name__ == "__main__":
    print("[AnalyticsLoop] Modul hazir ->", LEDGER_FILE)