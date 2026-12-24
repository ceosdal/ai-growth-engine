from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

VIDEO_HOOK_WORD_LIMIT = 7
VIDEO_SUBTEXT_WORD_LIMIT = 11
VIDEO_VOICEOVER_WORD_LIMIT = 10
LINKEDIN_HOOK_SENTENCE_LIMIT = 2
MAX_HASHTAGS = 8

PROBLEM_WORDS = ["kayb", "süre", "maliyet", "bekleme", "onay", "evrak", "vardiya", "güven", "kalite"]
CTA_WORDS = ["ANALİZ", "CHECKLIST", "ONAY", "RAPOR", "SÜREÇ"]


def _clean_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = _clean_spaces(text).split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(".,;:")


def _sentence_split(text: str) -> list[str]:
    raw = _clean_spaces(text)
    if not raw:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw) if s.strip()]
    return sentences or [raw]


def _smart_title(topic: str, platform: str) -> str:
    base = _clean_spaces(topic)
    if not base:
        return "Operasyonel kayıp"
    if platform in {"instagram", "tiktok", "youtube", "facebook"}:
        return _truncate_words(base, 8)
    return _truncate_words(base, 12)


def _hook_score(headline: str, subtext: str, voiceover: str, platform: str) -> int:
    score = 5
    headline_l = headline.lower()
    subtext_l = subtext.lower()
    voice_l = voiceover.lower()

    if len(headline.split()) <= VIDEO_HOOK_WORD_LIMIT:
        score += 1
    if any(word in headline_l for word in ["kayıp", "akış", "vardiya", "soru", "süre", "onay", "evrak"]):
        score += 1
    if "?" in headline or "?" in subtext:
        score += 1
    if any(word in subtext_l for word in PROBLEM_WORDS):
        score += 1
    if any(word in voice_l for word in ["kayıp", "akış", "çözüm", "dur", "görünür"]):
        score += 1
    if platform in {"instagram", "tiktok", "youtube", "facebook"} and len(voiceover.split()) <= VIDEO_VOICEOVER_WORD_LIMIT:
        score += 1
    if platform == "linkedin" and len((_clean_spaces(headline) + " " + _clean_spaces(subtext)).split()) >= 7:
        score += 1
    return min(10, score)


def _hook_variants(topic: str, value_prop: str, trend_hint: str, platform: str, cta_keyword: str) -> list[dict[str, Any]]:
    topic = _clean_spaces(topic) or value_prop
    trend_hint = _clean_spaces(trend_hint) or topic
    platform = (platform or "instagram").lower()

    candidates = [
        {
            "id": "pain",
            "angle": "problem",
            "headline": f"{topic} sessizce para yakıyor",
            "subtext": f"Asıl kayıp çoğu zaman gözden kaçıyor: {trend_hint}",
            "voiceover": f"{topic} sessizce para yakıyor.",
        },
        {
            "id": "contrarian",
            "angle": "contrarian",
            "headline": "Daha fazla ekip, daha iyi akış değil",
            "subtext": f"İyileştirme, önce {value_prop} ile başlar",
            "voiceover": "Daha fazla ekip, daha iyi akış değil.",
        },
        {
            "id": "diagnostic",
            "angle": "diagnostic",
            "headline": "Sizde de süreç devrinde bilgi kayboluyor mu?",
            "subtext": f"Bu soru özellikle {trend_hint} için kritik",
            "voiceover": "Sizde de süreç devrinde bilgi kayboluyor mu?",
        },
    ]

    variants: list[dict[str, Any]] = []
    for item in candidates:
        headline = _truncate_words(item["headline"], VIDEO_HOOK_WORD_LIMIT)
        subtext = _truncate_words(item["subtext"], VIDEO_SUBTEXT_WORD_LIMIT)
        voiceover = _truncate_words(item["voiceover"], VIDEO_VOICEOVER_WORD_LIMIT)
        score = _hook_score(headline, subtext, voiceover, platform)
        if platform in {"instagram", "youtube", "facebook", "tiktok"} and item["angle"] == "problem":
            score += 1
        if platform == "linkedin" and item["angle"] == "diagnostic":
            score += 1
        variants.append(
            {
                **item,
                "headline": headline,
                "subtext": subtext,
                "voiceover": voiceover,
                "score": min(10, score),
                "cta_keyword": cta_keyword,
            }
        )

    variants.sort(key=lambda x: (x["score"], x["id"]), reverse=True)
    return variants


def _pick_hook_variant(variants: list[dict[str, Any]]) -> dict[str, Any]:
    if not variants:
        return {}
    return deepcopy(variants[0])


def _build_cover_copy(topic: str, trend_hint: str, cta_keyword: str, selected: dict[str, Any]) -> dict[str, Any]:
    headline = selected.get("headline") or topic
    return {
        "title": _truncate_words(headline, 7),
        "subtitle": _truncate_words(f"{trend_hint} | {cta_keyword}", 9),
        "promise": _truncate_words(selected.get("subtext") or topic, 10),
        "style": "high-contrast clean",
        "contrast": "dark premium palette",
        "readability": "large captions",
    }


def _build_series_plan(topic: str, cta_keyword: str) -> dict[str, Any]:
    topic = _clean_spaces(topic)
    episodes = [
        {"episode": 1, "angle": "problem", "hook": f"{topic} neden büyüyor?", "promise": "Sorunu görünür yap"},
        {"episode": 2, "angle": "proof", "hook": f"En pahalı adım hangisi?", "promise": "Kayıp noktayı göster"},
        {"episode": 3, "angle": "solution", "hook": f"Bunu bugün nasıl düzeltiriz?", "promise": f"{cta_keyword} ile analiz"},
    ]
    return {"series_name": f"{topic[:18] or 'Operasyon'} Serisi", "episodes": episodes}


def _build_story_copy(topic: str, cta_keyword: str, value_prop: str) -> list[dict[str, str]]:
    topic = _clean_spaces(topic)
    return [
        {"type": "teaser", "title": _truncate_words(topic, 5), "text": _truncate_words(f"Bugün görünmeyen kaybı açıyoruz: {value_prop}", 12)},
        {"type": "proof", "title": "Gerçek sorun", "text": "Bekleme, onay ve dağınık bilgi akışı işi yavaşlatır."},
        {"type": "cta", "title": cta_keyword, "text": f"Yoruma {cta_keyword} yaz, kısa analiz paylaşalım."},
    ]


def _build_carousel_copy(topic: str, cta_keyword: str, trend_hint: str) -> list[dict[str, str]]:
    topic = _clean_spaces(topic)
    return [
        {"badge": "VELRIX AI", "headline": _truncate_words(topic, 7), "body": _truncate_words(f"{trend_hint} ile birleşen gerçek sorun", 16), "footer": "Kaydır →"},
        {"badge": "SORUN", "headline": "Nerede kayıp başlıyor?", "body": "Evrak, onay, vardiya devri ve görünmeyen bekleme.", "footer": "Kaydır →"},
        {"badge": "ÇÖZÜM", "headline": "Akış görünür olur", "body": "Süreç tek merkezden takip edilir, tekrar eden kayıplar azalır.", "footer": "Kaydır →"},
        {"badge": "SONRAKİ ADIM", "headline": f"{cta_keyword} ile analiz", "body": f"Yoruma {cta_keyword} yaz; kısa süreç özeti çıkaralım.", "footer": f"Yoruma {cta_keyword} yaz"},
    ]


def enhance_video_package(package: dict[str, Any], *, platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    platform = (platform or "instagram").lower()
    topic = _clean_spaces(str(out.get("topic") or out.get("title") or ""))
    value_prop = _clean_spaces(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    trend_hint = _clean_spaces((out.get("trend_signals") or [topic])[0] if (out.get("trend_signals") or []) else topic)

    out["title"] = _smart_title(topic, platform)

    caption = _clean_spaces(str(out.get("caption") or out.get("text") or ""))
    if not caption:
        caption = f"{value_prop}."
    if cta_keyword not in caption.upper():
        caption = f"{caption} Yoruma {cta_keyword} yaz."
    if contact_url and contact_url not in caption:
        caption = f"{caption} Detay: {contact_url}"
    out["caption"] = caption

    hashtags = out.get("hashtags") or []
    if isinstance(hashtags, list):
        out["hashtags"] = [str(tag).strip() for tag in hashtags if str(tag).strip()][:MAX_HASHTAGS]
    else:
        out["hashtags"] = []

    scenes = out.get("scenes") or []
    if isinstance(scenes, list) and scenes:
        refined: list[dict[str, Any]] = []
        hook_variants = _hook_variants(topic, value_prop, trend_hint, platform, cta_keyword)
        selected = _pick_hook_variant(hook_variants)
        out["hook_variants"] = hook_variants
        out["selected_hook_variant"] = selected
        out["series_plan"] = _build_series_plan(topic, cta_keyword)
        out["cover"] = _build_cover_copy(topic, trend_hint, cta_keyword, selected)
        out["story_outline"] = _build_story_copy(topic, cta_keyword, value_prop)
        out["carousel_outline"] = _build_carousel_copy(topic, cta_keyword, trend_hint)
        out["repurpose_targets"] = {
            "story_after_video": platform in {"instagram", "facebook", "youtube"},
            "carousel_after_video": platform in {"instagram", "linkedin", "facebook"},
            "post_after_video": platform in {"linkedin"},
        }

        for idx, scene in enumerate(scenes[:5]):
            if not isinstance(scene, dict):
                scene = {"headline": str(scene), "subtext": str(scene), "voiceover": str(scene)}
            item = deepcopy(scene)
            if idx == 0:
                item["headline"] = _truncate_words(selected.get("headline") or item.get("headline") or value_prop, VIDEO_HOOK_WORD_LIMIT)
                item["subtext"] = _truncate_words(selected.get("subtext") or item.get("subtext") or "", VIDEO_SUBTEXT_WORD_LIMIT)
                item["voiceover"] = _truncate_words(selected.get("voiceover") or item.get("voiceover") or "", VIDEO_VOICEOVER_WORD_LIMIT)
                item["badge"] = item.get("badge") or "VELRIX AI"
                item["hook_score"] = selected.get("score", 0)
            else:
                item["headline"] = _truncate_words(str(item.get("headline") or item.get("title") or value_prop), 8)
                item["subtext"] = _truncate_words(str(item.get("subtext") or item.get("body") or ""), 12)
                item["voiceover"] = _truncate_words(str(item.get("voiceover") or item.get("narration") or item["headline"]), VIDEO_VOICEOVER_WORD_LIMIT)
                item.setdefault("badge", "")
            if idx == len(scenes[:5]) - 1:
                item["cta_keyword"] = cta_keyword
                item["voiceover"] = _truncate_words(f"Yoruma {cta_keyword} yaz.", VIDEO_VOICEOVER_WORD_LIMIT)
            refined.append(item)
        out["scenes"] = refined
    else:
        out["scenes"] = []

    out["hook_type"] = str(out.get("hook_type") or "mimari")
    out["quality_gate"] = {
        "hook_target": 8,
        "cta_keyword": cta_keyword,
        "cover_title": out.get("cover", {}).get("title", ""),
        "series_name": out.get("series_plan", {}).get("series_name", ""),
    }
    out["visual_standard"] = {
        "style": "high-contrast clean",
        "tone": "professional",
        "readability": "large captions",
        "motion": "fast but not chaotic",
        "color_rule": "dark premium palette",
    }
    return out


def enhance_linkedin_post(package: dict[str, Any], *, brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    topic = _clean_spaces(str(out.get("topic") or ""))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()
    value_prop = _clean_spaces(str(brand_memory.get("value_proposition") or "Operasyonel kayıpları görünür kıl"))

    raw = _clean_spaces(str(out.get("text") or out.get("caption") or ""))
    if not raw:
        raw = f"Fabrikalarda en pahalı şey makine değil, bekleme süresi. {topic} bunu görünür kılıyor."

    sentences = _sentence_split(raw)
    opener = _truncate_words(sentences[0] if sentences else raw, 22)
    if "?" not in opener and not opener.endswith("."):
        opener = f"{opener}."

    middle = sentences[1:4]
    if not middle:
        middle = ["Manuel akışlar sessizce zaman ve dikkat tüketir.", "İzlenmeyen süreç, tekrar eden kayıp üretir."]

    body_lines = [opener, ""]
    for line in middle[:3]:
        body_lines.append(f"• {_truncate_words(line, 18)}")

    body_lines.extend(
        [
            "",
            f"Sizce en büyük kayıp nerede başlıyor: evrakta mı, onayda mı, vardiya devrinde mi?",
            f"Yoruma {cta_keyword} yazarsanız kısa bir süreç analizi paylaşırım.",
        ]
    )
    if contact_url:
        body_lines.append(contact_url)

    out["text"] = "\n".join(body_lines).strip()
    out["title"] = _smart_title(topic or value_prop, "linkedin")
    hashtags = out.get("hashtags") or []
    if isinstance(hashtags, list):
        out["hashtags"] = [str(tag).strip() for tag in hashtags if str(tag).strip()][:6]
    else:
        out["hashtags"] = []

    out["series_plan"] = _build_series_plan(topic or value_prop, cta_keyword)
    out["story_outline"] = _build_story_copy(topic or value_prop, cta_keyword, value_prop)
    out["carousel_outline"] = _build_carousel_copy(topic or value_prop, cta_keyword, topic or value_prop)
    out["quality_gate"] = {
        "hook_target": LINKEDIN_HOOK_SENTENCE_LIMIT,
        "cta_keyword": cta_keyword,
        "sentence_count": len(_sentence_split(out["text"])),
    }
    return out