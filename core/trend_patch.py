from __future__ import annotations

import json
import urllib.request
import xml.etree.ElementTree as ET
from copy import deepcopy
from functools import wraps
from typing import Any


VIDEO_SCENE_LAYOUTS = ["hook", "metric_bar", "comparison", "cta"]


def _clean_spaces(text: str) -> str:
    return " ".join(str(text or "").split()).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = _clean_spaces(text).split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(".,;:")


def _sentence_split(text: str) -> list[str]:
    raw = _clean_spaces(text)
    if not raw:
        return []
    sentences = [s.strip() for s in raw.replace("\n", " ").split(". ") if s.strip()]
    return sentences or [raw]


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


def _tighten_video_package(package: dict[str, Any], brand_memory: dict[str, Any], platform: str) -> dict[str, Any]:
    out = deepcopy(package or {})
    platform = (platform or "instagram").lower()
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    value_prop = _clean_spaces(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))

    out["title"] = _truncate_words(out.get("title") or out.get("topic") or value_prop, 8)
    caption = _clean_spaces(out.get("caption") or out.get("text") or "")
    if not caption:
        caption = f"{value_prop}."
    if cta_keyword not in caption.upper():
        caption = f"{caption} Yoruma {cta_keyword} yaz."
    if contact_url and contact_url not in caption:
        caption = f"{caption} {contact_url}"
    out["caption"] = _truncate_words(caption, 40)

    hashtags = []
    for tag in out.get("hashtags") or []:
        t = str(tag).strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = f"#{t.lstrip('#')}"
        if t not in hashtags:
            hashtags.append(t)
    if len(hashtags) < 4:
        hashtags.extend(["#VelrixAI", "#Sanayi", "#Otomasyon", "#Verimlilik"])
    out["hashtags"] = hashtags[:5]

    scenes_in = out.get("scenes") or []
    scenes: list[dict[str, Any]] = []
    for idx, scene in enumerate((scenes_in or [])[:4]):
        item = deepcopy(scene if isinstance(scene, dict) else {"headline": str(scene)})
        item["layout"] = item.get("layout") or VIDEO_SCENE_LAYOUTS[min(idx, len(VIDEO_SCENE_LAYOUTS) - 1)]
        item["badge"] = _truncate_words(item.get("badge") or ("VELRIX AI" if idx == 0 else ("SON ADIM" if idx == len(scenes_in[:4]) - 1 else "AKIŞ")), 2)
        if idx == 0:
            item["headline"] = _truncate_words(item.get("headline") or item.get("title") or value_prop, 7)
            item["subtext"] = _truncate_words(item.get("subtext") or item.get("voiceover") or value_prop, 10)
            item["voiceover"] = _truncate_words(item.get("voiceover") or item.get("subtext") or value_prop, 8)
            item["metric"] = item.get("metric") or "DURAKLAT"
        elif idx == len(scenes_in[:4]) - 1:
            item["headline"] = f"Yoruma {cta_keyword} yaz"
            item["subtext"] = "1 dakikalık süreç özeti al"
            item["voiceover"] = f"Yoruma {cta_keyword} yaz."
            item["cta_keyword"] = cta_keyword
        else:
            item["headline"] = _truncate_words(item.get("headline") or item.get("title") or value_prop, 8)
            item["subtext"] = _truncate_words(item.get("subtext") or item.get("body") or item.get("voiceover") or "", 11)
            item["voiceover"] = _truncate_words(item.get("voiceover") or item.get("subtext") or item["headline"], 8)
        scenes.append(item)

    out["scenes"] = scenes
    out["quality_gate"] = {
        "hook_target": 9,
        "cta_keyword": cta_keyword,
        "max_duration_sec": 22,
        "platform": platform,
    }
    out["visual_standard"] = {
        "style": "high-contrast clean",
        "tone": "professional",
        "readability": "large captions",
        "motion": "fast but not chaotic",
        "color_rule": "dark premium palette",
    }
    out["hook_type"] = str(out.get("hook_type") or "mimari")
    out["topic"] = _clean_spaces(out.get("topic") or out.get("title") or value_prop)
    return out


def _tighten_linkedin_post(package: dict[str, Any], brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package or {})
    topic = _clean_spaces(out.get("topic") or out.get("title") or "")
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    value_prop = _clean_spaces(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))

    raw = _clean_spaces(out.get("text") or out.get("caption") or "")
    if not raw:
        raw = f"Fabrikalarda en pahalı şey makine değil, bekleme süresi. {topic} bunu görünür kılıyor."

    sentences = _sentence_split(raw)
    opener = _truncate_words(sentences[0] if sentences else raw, 20)
    if opener and not opener.endswith((".", "!", "?")):
        opener += "."

    middles = sentences[1:4] or ["Manuel akışlar sessizce zaman ve dikkat tüketir.", "İzlenmeyen süreç, tekrar eden kayıp üretir."]

    body = [opener, ""]
    for line in middles[:3]:
        body.append(f"• {_truncate_words(line, 16)}")

    body.extend(
        [
            "",
            "Sizce en büyük kayıp nerede başlıyor: evrakta mı, onayda mı, vardiya devrinde mi?",
            f"Yoruma {cta_keyword} yazarsanız kısa bir süreç analizi paylaşırım.",
        ]
    )
    if contact_url:
        body.append(contact_url)

    out["text"] = "\n".join(body).strip()
    out["title"] = _truncate_words(topic or value_prop, 8)
    hashtags = []
    for tag in out.get("hashtags") or []:
        t = str(tag).strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = f"#{t.lstrip('#')}"
        if t not in hashtags:
            hashtags.append(t)
    out["hashtags"] = hashtags[:6]
    out["quality_gate"] = {
        "hook_target": 2,
        "cta_keyword": cta_keyword,
        "sentence_count": len(_sentence_split(out["text"])),
    }
    out["series_plan"] = {
        "series_name": f"{(topic or value_prop)[:18] or 'Operasyon'} Serisi",
        "episodes": [
            {"episode": 1, "angle": "problem", "hook": f"{topic or value_prop} neden büyüyor?", "promise": "Sorunu görünür yap"},
            {"episode": 2, "angle": "proof", "hook": "En pahalı adım hangisi?", "promise": "Kayıp noktayı göster"},
            {"episode": 3, "angle": "solution", "hook": "Bunu bugün nasıl düzeltiriz?", "promise": f"{cta_keyword} ile analiz"},
        ],
    }
    return out


def apply_trend_patch() -> None:
    try:
        import core.brain as brain
        import core.video_engine as video_engine

        original_video = brain.generate_b2b_video_package
        original_linkedin = brain.generate_linkedin_post
        original_tts = video_engine._tts_with_timings

        @wraps(original_video)
        def generate_b2b_video_package(*args, **kwargs):
            package = original_video(*args, **kwargs)
            brand_memory = kwargs.get("brand_memory")
            platform = kwargs.get("platform")
            if brand_memory is None and args:
                brand_memory = args[0]
            if platform is None and len(args) >= 4:
                platform = args[3]
            return _tighten_video_package(package, brand_memory or {}, str(platform or "instagram"))

        @wraps(original_linkedin)
        def generate_linkedin_post(*args, **kwargs):
            post = original_linkedin(*args, **kwargs)
            brand_memory = kwargs.get("brand_memory")
            if brand_memory is None and args:
                brand_memory = args[0]
            return _tighten_linkedin_post(post, brand_memory or {})

        async def tuned_tts(text: str, output_mp3, voice: str = "tr-TR-AhmetNeural", rate: str = "+22%"):
            tuned_rate = rate
            if rate == "+22%":
                tuned_rate = "+8%"
            elif rate == "+14%":
                tuned_rate = "+6%"
            return await original_tts(text, output_mp3, voice=voice, rate=tuned_rate)

        brain.generate_b2b_video_package = generate_b2b_video_package
        brain.generate_linkedin_post = generate_linkedin_post
        video_engine._tts_with_timings = tuned_tts
        brain._live_trends_block = _live_trends_block

        try:
            import main as growth_main

            growth_main.DAILY_VIDEO_TARGET = 6
            growth_main.DAILY_LINKEDIN_TARGET = 2
            growth_main.VIDEO_PLATFORM_ORDER = ["tiktok", "instagram", "youtube", "facebook"]

            original_plan_daily_posts = growth_main.plan_daily_posts

            @wraps(original_plan_daily_posts)
            def plan_daily_posts(brand: dict, publishers: dict, max_new_per_tick: int = 20) -> int:
                created = original_plan_daily_posts(brand, publishers, max_new_per_tick=max_new_per_tick)
                try:
                    if "linkedin" not in publishers:
                        return created
                    if growth_main._already_scheduled_today("linkedin") >= growth_main.DAILY_LINKEDIN_TARGET:
                        return created
                    if created >= max_new_per_tick:
                        return created

                    bench = growth_main.get_viral_benchmark_summary()
                    signals = growth_main.fetch_rss_signals(brand) or brand.get("content_pillars", [])
                    avoid = growth_main.get_recent_topics(15)
                    learnings = growth_main.build_learning_context("linkedin")
                    strategy = growth_main.choose_strategy(brand, "linkedin", bench)
                    pkg = growth_main.generate_linkedin_post(
                        brand_memory=brand,
                        learning_context=learnings,
                        market_signals=signals,
                        avoid_topics=avoid,
                        pillar=strategy.get("pillar"),
                    )
                    pkg = growth_main._refine_linkedin_post(pkg, brand, strategy)
                    sched_dt, hour_tr = growth_main.choose_optimal_slot(
                        platform="linkedin",
                        candidate_hours=brand.get("posting_schedule", {}).get("candidate_hours_tr", [7, 9, 12, 15, 18, 20, 22]),
                        day_offset=0,
                    )
                    growth_main._insert_post("linkedin", "text_post", pkg, strategy, sched_dt.isoformat(), hour_tr)
                    print(f"[Plan+] linkedin -> {sched_dt.strftime('%Y-%m-%d %H:%M')} TR | {pkg.get('topic')}")
                    return created + 1
                except Exception as exc:
                    print(f"[Plan+] Ek LinkedIn planlama atlandi: {exc}")
                    return created

            growth_main.plan_daily_posts = plan_daily_posts
        except Exception:
            pass
    except Exception:
        # Patch uygulanamazsa mevcut davranışla devam et.
        return
