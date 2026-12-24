from __future__ import annotations

import json
import os
import urllib.request
import xml.etree.ElementTree as ET


def _competitor_viral_topics_block() -> str:
    return ""


def _winning_formula_block() -> str:
    return ""


def _live_trends_block(limit: int = 10) -> str:
    """Google Trends TR + Google News + Reddit + Hacker News trend metni üretir."""
    titles: list[str] = []

    rss_feeds = [
        "https://trends.google.com/trending/rss?geo=TR",
        "https://news.google.com/rss/search?q=yapay+zeka+OR+sanayi+OR+uretim+OR+otomasyon&hl=tr&gl=TR&ceid=TR:tr",
    ]
    for url in rss_feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                root = ET.fromstring(resp.read())
            for item in root.findall(".//item/title"):
                txt = (item.text or "").strip()
                if txt and txt not in titles:
                    titles.append(f"[Gündem] {txt}")
                if len(titles) >= limit:
                    break
        except Exception:
            continue

    subreddits = ["artificial", "automation", "manufacturing", "Turkey"]
    for sub in subreddits:
        if len(titles) >= limit:
            break
        try:
            url = f"https://www.reddit.com/r/{sub}/hot.json?limit=3"
            req = urllib.request.Request(url, headers={"User-Agent": "velrix-growth-bot/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for child in data.get("data", {}).get("children", []):
                title = (child.get("data", {}).get("title") or "").strip()
                if title and f"[r/{sub}] {title}" not in titles:
                    titles.append(f"[r/{sub}] {title}")
                if len(titles) >= limit:
                    break
        except Exception:
            continue

    if len(titles) < limit:
        try:
            req = urllib.request.Request(
                "https://hacker-news.firebaseio.com/v0/topstories.json",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                ids = json.loads(resp.read().decode("utf-8"))[:3]
            for hid in ids:
                if len(titles) >= limit:
                    break
                ireq = urllib.request.Request(
                    f"https://hacker-news.firebaseio.com/v0/item/{hid}.json",
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                with urllib.request.urlopen(ireq, timeout=6) as iresp:
                    item = json.loads(iresp.read().decode("utf-8"))
                title = (item.get("title") or "").strip()
                if title:
                    titles.append(f"[HN] {title}")
        except Exception:
            pass

    bullet = "\n".join(f"- {t}" for t in titles[:limit])
    cta_rule = (
        "\n\nMUSTERI KAZANIMI (CTA) KILIDI:\n"
        "- Her videonun SON sahnesini ve gonderi aciklamasini (caption) sadece 'takip et/begen' ile BITIRME.\n"
        "- Somut bir yorum/DM tetikleyicisi kullan: Ornegin \"Yoruma 'OTOMASYON' yaz, fabrikanizda veya ekibinizde belge ve onay sureclerinin kac saat kaybettigini gosteren ucretsiz 1 dakikalik surec analizini DM'den atayim.\" tarzinda net, dusuk surtunmeli bir B2B teklifle bitir."
    )

    if not bullet:
        try:
            win_block = _winning_formula_block()
            viral_block = _competitor_viral_topics_block()
            extra = ""
            if viral_block:
                extra += "\n" + viral_block
            if win_block:
                extra += "\n" + win_block
            return extra + cta_rule
        except Exception:
            return cta_rule

    return (
        "\n\nCOK KANALLI CANLI TREND RADARI (Google Trends TR, Haberler, Reddit, Hacker News):\n"
        + bullet
        + "\nEger uygunsa ilk cumledeki kancani veya ornegini bu canli gundemlerden biriyle zekice bagla; alakali degilse sadece bu guncel ve enerjik tonu koru."
        + cta_rule
    )


def apply_trend_patch() -> None:
    try:
        import core.brain as brain

        brain._live_trends_block = _live_trends_block
    except Exception:
        # Patch uygulanamazsa mevcut davranışla devam et.
        return
