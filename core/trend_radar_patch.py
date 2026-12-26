from __future__ import annotations

import hashlib
import json
import time
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

CACHE_FILE = Path("data/trend_radar_cache.json")
CACHE_TTL_SECONDS = 30 * 60
DEFAULT_LIMIT = 10
USER_AGENT = "velrix-growth-radar/1.0"


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _now_ts() -> float:
    return time.time()


def _now_iso() -> str:
    return datetime.utcnow().isoformat()


def _safe_read_cache() -> dict[str, Any]:
    try:
        if CACHE_FILE.exists():
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _safe_write_cache(payload: dict[str, Any]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _cache_key(label: str, brand: dict[str, Any] | None, limit: int) -> str:
    brand = brand or {}
    shape = {
        "label": label,
        "brand": {
            "name": _clean(brand.get("brand_name") or brand.get("name") or ""),
            "value": _clean(brand.get("value_proposition") or ""),
            "pillars": [
                _clean(x)
                for x in (brand.get("content_pillars") or [])
                if _clean(x)
            ][:10],
            "competitors": [
                _clean(x)
                for x in (brand.get("competitor_keywords") or [])
                if _clean(x)
            ][:10],
        },
        "limit": int(limit),
    }
    raw = json.dumps(shape, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> list[str] | None:
    cache = _safe_read_cache()
    entry = (cache.get("entries") or {}).get(key)
    if not isinstance(entry, dict):
        return None
    ts = float(entry.get("ts") or 0)
    if _now_ts() - ts > CACHE_TTL_SECONDS:
        return None
    items = entry.get("items")
    if isinstance(items, list):
        return [str(x) for x in items if str(x).strip()]
    return None


def _cache_set(key: str, items: list[str]) -> None:
    cache = _safe_read_cache()
    entries = cache.setdefault("entries", {})
    entries[key] = {"ts": _now_ts(), "items": items[:DEFAULT_LIMIT], "updated_at": _now_iso()}
    cache["updated_at"] = _now_iso()
    _safe_write_cache(cache)


def _rss_titles(url: str, limit: int = 6) -> list[str]:
    import xml.etree.ElementTree as ET

    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": USER_AGENT})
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
            headers={"User-Agent": USER_AGENT},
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
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        ids = resp.json()[:limit]
        out: list[str] = []
        for hid in ids:
            item = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{hid}.json",
                timeout=10,
                headers={"User-Agent": USER_AGENT},
            ).json()
            title = _clean(item.get("title") or "")
            if title and title not in out:
                out.append(title)
        return out
    except Exception:
        return []


def build_trend_signals(brand: dict[str, Any], limit: int = DEFAULT_LIMIT) -> list[str]:
    key = _cache_key("trend", brand, limit)
    cached = _cache_get(key)
    if cached:
        return cached[:limit]

    brand = brand or {}
    queries = [
        "https://trends.google.com/trending/rss?geo=TR",
        "https://news.google.com/rss/search?q=yapay+zeka+OR+otomasyon+OR+sanayi+OR+uretim&hl=tr&gl=TR&ceid=TR:tr",
    ]

    out: list[str] = []
    for url in queries:
        for title in _rss_titles(url, limit=limit):
            if title not in out:
                out.append(title)
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break

    if len(out) < limit:
        for title in _reddit_titles("manufacturing", 4) + _reddit_titles("automation", 4) + _reddit_titles("artificial", 4):
            if title not in out:
                out.append(title)
            if len(out) >= limit:
                break

    if len(out) < limit:
        for title in _hn_titles(4):
            if title not in out:
                out.append(title)
            if len(out) >= limit:
                break

    if not out:
        pillars = brand.get("content_pillars", []) or [brand.get("value_proposition", "Operasyonel verimlilik")]
        out = [_clean(str(p)) for p in pillars[:limit] if _clean(str(p))]

    out = out[:limit]
    _cache_set(key, out)
    return out


def build_competitor_signals(brand: dict[str, Any], limit: int = 10) -> list[str]:
    key = _cache_key("competitor", brand, limit)
    cached = _cache_get(key)
    if cached:
        return cached[:limit]

    brand = brand or {}
    competitor_keywords = brand.get("competitor_keywords") or [
        "AI business automation",
        "manufacturing operations software",
        "workflow automation",
        "B2B lead generation",
    ]
    pillar_text = " ".join([str(x) for x in (brand.get("content_pillars") or [])])

    queries: list[str] = []
    for q in competitor_keywords:
        q = _clean(q)
        if q:
            queries.append(q)
    if pillar_text:
        queries.append(pillar_text)
    queries.extend(["fabrika operasyon yazılımı", "üretim iş akışı otomasyon"])

    out: list[str] = []
    for q in queries:
        url = f"https://news.google.com/rss/search?q={quote(q)}&hl=tr&gl=TR&ceid=TR:tr"
        for title in _rss_titles(url, limit=4):
            if title not in out:
                out.append(title)
            if len(out) >= limit:
                _cache_set(key, out[:limit])
                return out[:limit]

    _cache_set(key, out[:limit])
    return out[:limit]


def build_live_trend_prompt_block(brand: dict[str, Any], limit: int = DEFAULT_LIMIT) -> str:
    social_trends = _fetch_free_social_trends(limit=10)
    social_block = "\n".join(f"- {s}" for s in social_trends)
    duolingo_rule = (
        "\nSTRATEJI (%70 VIRAL EGLENCE / %30 B2B MUSTERI):\n"
        "- Duolingo tarzi cesur, esprili, insani ve akilda kalici bir ton kullan.\n"
        "- Musteri olmayan izleyicinin bile gulup arkadasina atacagi, kaydedecegi ve yorum yapacagi kancalar yaz.\n"
        "- Yukaridaki guncel Turkiye sosyal medya / TikTok / Instagram / Reddit trendlerinden en uygununu ofis, Excel, WhatsApp, patron veya yapay zeka mizahiyla harmanla.\n"
        "- Her icerikte hem kesfet icin yuksek merak uyandir hem de markanin uzmanligini sezdir.\n"
    )

    trend_signals = build_trend_signals(brand, limit=limit)
    competitor_signals = build_competitor_signals(brand, limit=max(6, min(limit, 10)))

    lines = [
        "",
        "COK KANALLI CANLI TREND RADARI:",
        "- Google Trends TR, Google News, Reddit ve Hacker News'ten gelen guncel sinyalleri kullan.",
    ]
    if trend_signals:
        lines.append("- Trend sinyalleri:")
        lines.extend([f"  - {item}" for item in trend_signals[:limit]])
    if competitor_signals:
        lines.append("- Rakip / pazar sinyalleri:")
        lines.extend([f"  - {item}" for item in competitor_signals[:limit]])
    lines.extend(
        [
            "- Trendle baglanti kur ama kopyalama; markanin diliyle yeniden paketle.",
            "- Ilk 2 saniyede kaydirma durduran tek fikirli hook yaz.",
            "- Caption ve son sahnede somut CTA kullan: yorum / DM / analiz.",
            "- Tekrar riski tasiyan konu acilarindan kaçın; son 14 gunde kullanılan basliklara cok benzer olani uretme.",
        ]
    )
    return "\n".join(lines) + ("\n\nCANLI SOSYAL MEDYA TRENDLERI:\n" + social_block if social_block else "") + duolingo_rule


def apply_trend_radar_patch() -> None:
    """Patch live trend gathering so prompt generation uses cached, high-signal trend inputs."""
    try:
        import core.brain as brain
        import core.intelligence_suite as intelligence_suite
    except Exception:
        return

    if getattr(brain, "_velrix_trend_radar_patch_applied", False):
        return

    def patched_live_trends_block(limit: int = DEFAULT_LIMIT) -> str:
        try:
            from core.analytics_optimizer import load_brand_memory
            brand = load_brand_memory() or {}
        except Exception:
            brand = {}
        return build_live_trend_prompt_block(brand, limit=limit)

    def patched_build_trend_signals(brand: dict[str, Any], limit: int = DEFAULT_LIMIT) -> list[str]:
        return build_trend_signals(brand, limit=limit)

    def patched_build_competitor_signals(brand: dict[str, Any], limit: int = 10) -> list[str]:
        return build_competitor_signals(brand, limit=limit)

    brain._live_trends_block = patched_live_trends_block  # type: ignore[assignment]
    intelligence_suite.build_trend_signals = patched_build_trend_signals  # type: ignore[assignment]
    intelligence_suite.build_competitor_signals = patched_build_competitor_signals  # type: ignore[assignment]
    brain._velrix_trend_radar_patch_applied = True  # type: ignore[attr-defined]



def _fetch_free_social_trends(limit: int = 12) -> list[str]:
    """API anahtari olmadan 7/24 acik kaynaklardan Turkiye sosyal medya & viral trendlerini toplar."""
    import xml.etree.ElementTree as ET
    results: list[str] = []
    headers = {"User-Agent": USER_AGENT}

    rss_urls = [
        ("GTrends", "https://trends.google.com/trending/rss?geo=TR"),
        ("TikTok/IG", "https://news.google.com/rss/search?q=tiktok+trend+OR+instagram+reels+OR+viral+oldu&hl=tr&gl=TR&ceid=TR:tr"),
        ("Tech/Is", "https://news.google.com/rss/search?q=yapay+zeka+OR+ofis+OR+fabrika+trend&hl=tr&gl=TR&ceid=TR:tr"),
    ]
    for tag, url in rss_urls:
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.ok:
                root = ET.fromstring(resp.content)
                for item in root.findall(".//item")[:5]:
                    title = _clean(item.findtext("title") or "")
                    if title:
                        results.append(f"[{tag}] {title}")
        except Exception:
            pass

    for sub in ("Turkey", "teknoloji"):
        try:
            resp = requests.get(
                f"https://www.reddit.com/r/{sub}/hot.json?limit=4",
                headers={"User-Agent": "velrix-growth-radar/1.0 (by /u/velrix)"},
                timeout=10,
            )
            if resp.ok:
                children = (resp.json().get("data") or {}).get("children") or []
                for ch in children:
                    title = _clean((ch.get("data") or {}).get("title") or "")
                    if title and len(title) > 8:
                        results.append(f"[Reddit/{sub}] {title}")
        except Exception:
            pass

    seen = set()
    uniq = []
    for r in results:
        k = r.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq[:limit]
