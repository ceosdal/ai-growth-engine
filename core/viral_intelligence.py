from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TR_TZ = timezone(timedelta(hours=3))
OUT_FILE = Path("data/viral_radar_latest.json")
BRAND_FILE = Path("config/brand_bible.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; VelrixViralIntelligence/2.0; +https://velrixai.com)"
}

# Turkiye is dunyasi + viral merak kopru anahtar kelimeleri
BRIDGE_KEYWORDS = {
    "yapay zeka": 5, "ai": 4, "chatgpt": 4, "gemini": 4, "openai": 4, "claude": 4,
    "excel": 5, "whatsapp": 5, "pdf": 5, "fatura": 5, "teklif": 5, "fabrika": 5,
    "sanayi": 5, "kobi": 5, "otomasyon": 5, "erp": 5, "mesai": 4, "maaş": 4,
    "zam": 4, "enflasyon": 4, "maliyet": 5, "dolar": 3, "şirket": 4, "patron": 5,
    "toplantı": 5, "ofis": 4, "çalışan": 4, "iş": 3, "verimlilik": 5, "veri": 4,
    "automation": 4, "workflow": 4, "agent": 4, "document": 4, "enterprise": 4,
    "startup": 3, "saas": 4, "productivity": 4, "excel": 5, "spreadsheet": 4,
}

# Her zaman yuksek donusum getiren evergreen Turkiye B2B + Duolingo-tarzi viral senaryo havuzu
EVERGREEN_VIRAL_SEEDS = [
    {
        "title": "İstifa eden çalışanın bilgisayarındaki 'SON_FINAL_v9.xlsx' kabusu",
        "source": "velrix_pain_bank",
        "profile_id": "punch_humor",
        "hook_type": "relatable_office_chaos",
        "cover_headline": "DOSYA NEREDE?!",
        "velrix_angle": "Eski çalışan gidince şirket hafızası silinir. Velrix AI tüm şirket belgelerini 2 saniyede bulur.",
        "score": 9.2,
    },
    {
        "title": "14 tedarikçi PDF teklifini 4 saat yerine 8 saniyede kıyaslamak",
        "source": "velrix_pain_bank",
        "profile_id": "micro_shock_demo",
        "hook_type": "speed_shock_transformation",
        "cover_headline": "4 SAAT → 8 SN",
        "velrix_angle": "Satın alma ekiplerinin en büyük zaman kaybı: karmaşık PDF teklif tablolarını Excel'e geçirmek.",
        "score": 9.5,
    },
    {
        "title": "WhatsApp gruplarında 63 mesaj arasında kaybolan acil makine bakım onayı",
        "source": "velrix_pain_bank",
        "profile_id": "punch_humor",
        "hook_type": "relatable_office_chaos",
        "cover_headline": "ONAY KAYBOLDU",
        "velrix_angle": "Fabrika WhatsApp'la yönetilmez. Velrix AI onay akışlarını kimin beklettiğini anında gösterir.",
        "score": 9.3,
    },
    {
        "title": "Günde 35 dakika evrak arayan 15 kişilik ekibin yıllık gizli zararı",
        "source": "velrix_pain_bank",
        "profile_id": "roi_awakening",
        "hook_type": "invisible_money_bleed",
        "cover_headline": "GİZLİ ZARAR",
        "velrix_angle": "Gözle görünmeyen zaman kaçağını net TL hesabıyla gösterip Velrix AI'ı zorunlu yatırım gibi konumlandır.",
        "score": 9.4,
    },
    {
        "title": "ISO denetimi 1 saat kala klasör arayan kalite müdürünün paniği",
        "source": "velrix_pain_bank",
        "profile_id": "micro_shock_demo",
        "hook_type": "forbidden_insider_secret",
        "cover_headline": "DENETİM ŞOKU",
        "velrix_angle": "Denetim öncesi tüm sertifika, bakım ve kalite raporları Velrix AI'da tek soruyla hazır.",
        "score": 9.1,
    },
]


def _fetch_text(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_google_trends_tr(limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        xml_text = _fetch_text("https://trends.google.com/trending/rss?geo=TR", timeout=10)
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            traffic = ""
            for child in item:
                if child.tag.endswith("approx_traffic") and child.text:
                    traffic = child.text.strip()
            if title:
                items.append({
                    "title": title,
                    "source": "google_trends_tr",
                    "traffic": traffic,
                })
    except Exception as exc:
        items.append({"title": "", "source": "google_trends_tr", "error": str(exc)[:120]})
    return [x for x in items if x.get("title")]


def fetch_hacker_news(limit: int = 10) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        ids = json.loads(_fetch_text("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=10))[:limit]
        for story_id in ids:
            try:
                data = json.loads(_fetch_text(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json", timeout=6))
                title = (data.get("title") or "").strip()
                if title:
                    items.append({
                        "title": title,
                        "source": "hacker_news",
                        "points": int(data.get("score") or 0),
                    })
            except Exception:
                continue
    except Exception:
        pass
    return items


def fetch_reddit(subreddit: str, limit: int = 6) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        raw = json.loads(_fetch_text(f"https://www.reddit.com/r/{subreddit}/hot.json?limit={limit}", timeout=10))
        for child in raw.get("data", {}).get("children", []):
            d = child.get("data", {})
            title = (d.get("title") or "").strip()
            if title and not d.get("stickied"):
                items.append({
                    "title": title,
                    "source": f"reddit_r_{subreddit}",
                    "points": int(d.get("score") or 0),
                })
    except Exception:
        pass
    return items


def score_signal(sig: dict[str, Any]) -> dict[str, Any]:
    title = sig.get("title", "")
    low = title.lower()
    kw_score = 0.0
    matched: list[str] = []
    for kw, weight in BRIDGE_KEYWORDS.items():
        if re.search(rf"(?i)\b{re.escape(kw)}\b", low) or kw in low:
            kw_score += weight
            matched.append(kw)

    src = sig.get("source", "")
    base = 5.5 if src == "google_trends_tr" else 5.0
    pop_bonus = min(2.0, (sig.get("points", 0) / 400.0)) if sig.get("points") else (1.2 if sig.get("traffic") else 0.0)
    total = round(min(9.9, base + min(3.2, kw_score * 0.45) + pop_bonus), 2)

    if kw_score >= 4:
        angle = f"Gündemdeki '{title}' konuşulurken Türk şirketlerinde asıl zaman/para kaybını Velrix AI nasıl çözüyor?"
        profile_id = "trend_hijack"
        hook_type = "live_trend_bridge"
    else:
        angle = f"'{title}' gündeminden kanca atıp kurumsal iş akışı / belge kaosuna esprili geçiş."
        profile_id = "punch_humor"
        hook_type = "live_trend_bridge"

    return {
        **sig,
        "matched_keywords": matched[:5],
        "score": total,
        "profile_id": profile_id,
        "hook_type": hook_type,
        "velrix_angle": angle,
    }


def run_viral_radar() -> dict[str, Any]:
    now = datetime.now(TR_TZ)
    raw_signals: list[dict[str, Any]] = []
    raw_signals.extend(fetch_google_trends_tr(limit=12))
    raw_signals.extend(fetch_hacker_news(limit=10))
    raw_signals.extend(fetch_reddit("artificial", limit=6))
    raw_signals.extend(fetch_reddit("SaaS", limit=6))
    raw_signals.extend(fetch_reddit("Turkey", limit=6))

    scored_live = sorted((score_signal(s) for s in raw_signals), key=lambda x: x["score"], reverse=True)
    top_live = scored_live[:12]

    # Gunluk secim: 1 canli trend koprusu + 2 yuksek donusumlu evergreen B2B/Duolingo konusu
    day_seed = now.timetuple().tm_yday
    rotated_seeds = [
        EVERGREEN_VIRAL_SEEDS[(day_seed + i) % len(EVERGREEN_VIRAL_SEEDS)]
        for i in range(len(EVERGREEN_VIRAL_SEEDS))
    ]
    best_live = [x for x in top_live if x["matched_keywords"]][:3] or top_live[:2]

    payload = {
        "updated_at_tr": now.isoformat(),
        "live_signal_count": len(raw_signals),
        "recommended_queue": (best_live[:1] + rotated_seeds[:3]),
        "top_live_signals": top_live,
        "evergreen_pool": rotated_seeds,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_viral_radar()
    print(f"[ViralRadar] OK | canli_sinyal={res['live_signal_count']} | cikti={OUT_FILE}")
    for i, item in enumerate(res["recommended_queue"], 1):
        print(f"  {i}. [{item['source']}] (skor={item['score']}, profil={item['profile_id']}) {item['title']}")