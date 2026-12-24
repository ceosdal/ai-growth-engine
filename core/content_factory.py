from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

VIDEO_HOOK_WORD_LIMIT = 7
VIDEO_SUBTEXT_WORD_LIMIT = 11
VIDEO_VOICEOVER_WORD_LIMIT = 10
LINKEDIN_HOOK_SENTENCE_LIMIT = 2


def _clean_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = _clean_spaces(text).split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(".,;:")


def _smart_title(topic: str, platform: str) -> str:
    base = _clean_spaces(topic)
    if not base:
        return "Operasyonel kayıp"
    if platform in {"instagram", "tiktok", "youtube", "facebook"}:
        return _truncate_words(base, 8)
    return _truncate_words(base, 12)


def _rewrite_video_scene(scene: dict[str, Any], index: int, platform: str) -> dict[str, Any]:
    out = deepcopy(scene)
    layout = str(out.get("layout") or "").lower()

    headline = _clean_spaces(str(out.get("headline") or out.get("title") or ""))
    subtext = _clean_spaces(str(out.get("subtext") or out.get("body") or ""))
    voiceover = _clean_spaces(str(out.get("voiceover") or out.get("narration") or ""))
    badge = _clean_spaces(str(out.get("badge") or ""))

    if index == 0 or layout == "hook":
        out["badge"] = badge or "VELRIX AI"
        out["headline"] = _truncate_words(headline or "Bu kayıp sessizce büyüyor", VIDEO_HOOK_WORD_LIMIT)
        out["subtext"] = _truncate_words(subtext or "Bugün görünmeyen kaybı durdur.", VIDEO_SUBTEXT_WORD_LIMIT)
        out["voiceover"] = _truncate_words(voiceover or out["headline"], VIDEO_VOICEOVER_WORD_LIMIT)
        out.setdefault("metric", "")
        out.setdefault("is_example", False)
        return out

    if layout == "comparison" or any(k in out for k in ("left_title", "right_title")):
        out["headline"] = _truncate_words(headline or "Eski akış / Yeni akış", 8)
        out["subtext"] = _truncate_words(subtext or "Manuel ile otomatik arasındaki fark", 12)
        out["voiceover"] = _truncate_words(voiceover or out["headline"], VIDEO_VOICEOVER_WORD_LIMIT)
        out.setdefault("left_title", out.get("left_title") or "ESKİ AKIŞ")
        out.setdefault("right_title", out.get("right_title") or "VELRIX AI")
        out.setdefault("left_items", out.get("left_items") or [])
        out.setdefault("right_items", out.get("right_items") or [])
        return out

    if layout == "metric_bar" or "bars" in out:
        out["headline"] = _truncate_words(headline or "Ölçmeden iyileşmez", 8)
        out["subtext"] = _truncate_words(subtext or "Kayıp saatleri görünür yap", 12)
        out["voiceover"] = _truncate_words(voiceover or out["headline"], VIDEO_VOICEOVER_WORD_LIMIT)
        out.setdefault("bars", out.get("bars") or [])
        out.setdefault("metric", out.get("metric") or "")
        return out

    if layout == "cta" or str(out.get("cta_keyword") or "").strip():
        cta_kw = str(out.get("cta_keyword") or "ANALİZ").strip().upper()
        out["headline"] = _truncate_words(headline or "Sürecini birlikte inceleyelim", 7)
        out["subtext"] = _truncate_words(subtext or f"Yoruma {cta_kw} yaz, sana özel analiz çıkarayım.", 12)
        out["voiceover"] = _truncate_words(voiceover or f"Yoruma {cta_kw} yaz.", VIDEO_VOICEOVER_WORD_LIMIT)
        out["cta_keyword"] = cta_kw
        return out

    out["headline"] = _truncate_words(headline or "Gerçek problem burada", 8)
    out["subtext"] = _truncate_words(subtext or "Operasyonel kaosun içinden çık", 12)
    out["voiceover"] = _truncate_words(voiceover or out["headline"], VIDEO_VOICEOVER_WORD_LIMIT)
    return out


def enhance_video_package(package: dict[str, Any], *, platform: str, brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    platform = (platform or "instagram").lower()
    topic = _clean_spaces(str(out.get("topic") or out.get("title") or ""))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()

    out["title"] = _smart_title(topic, platform)

    caption = _clean_spaces(str(out.get("caption") or out.get("text") or ""))
    if caption:
        lead = caption.split(".")[0]
    else:
        lead = "Bu süreçte kaybedilen saatler gerçek para kaybı."
    out["caption"] = _clean_spaces(
        f"{lead}. Yoruma {cta_keyword} yaz."
        + (f" Detay için: {contact_url}" if contact_url else "")
    )

    hashtags = out.get("hashtags") or []
    if isinstance(hashtags, list):
        out["hashtags"] = [str(tag).strip() for tag in hashtags if str(tag).strip()][:8]
    else:
        out["hashtags"] = []

    scenes = out.get("scenes") or []
    if isinstance(scenes, list) and scenes:
        refined: list[dict[str, Any]] = []
        for idx, scene in enumerate(scenes[:5]):
            if isinstance(scene, dict):
                refined.append(_rewrite_video_scene(scene, idx, platform))
            else:
                refined.append(
                    {
                        "layout": "hook" if idx == 0 else ("cta" if idx == len(scenes[:5]) - 1 else "steps"),
                        "badge": "VELRIX AI" if idx == 0 else "",
                        "headline": _truncate_words(str(scene), VIDEO_HOOK_WORD_LIMIT if idx == 0 else 8),
                        "subtext": _truncate_words(str(scene), VIDEO_SUBTEXT_WORD_LIMIT),
                        "voiceover": _truncate_words(str(scene), VIDEO_VOICEOVER_WORD_LIMIT),
                        "cta_keyword": cta_keyword if idx == len(scenes[:5]) - 1 else "",
                    }
                )
        if refined:
            refined[-1].setdefault("cta_keyword", cta_keyword)
            refined[-1]["cta_keyword"] = cta_keyword
        out["scenes"] = refined

    out["hook_type"] = str(out.get("hook_type") or "mimari")
    out.setdefault("quality_gate", {"hook_target": 8, "cta_keyword": cta_keyword})
    return out


def enhance_linkedin_post(package: dict[str, Any], *, brand_memory: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(package)
    topic = _clean_spaces(str(out.get("topic") or ""))
    cta_keyword = str((brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip().upper()
    contact_url = str((brand_memory.get("cta_policy") or {}).get("contact_url") or "").strip()

    raw = _clean_spaces(str(out.get("text") or out.get("caption") or ""))
    if not raw:
        raw = f"Fabrikalarda en pahalı şey makine değil, bekleme süresi. {topic} bunu görünür kılıyor."

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw) if s.strip()]
    opener = sentences[0] if sentences else raw
    opener = _truncate_words(opener, 22)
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
    hashtags = out.get("hashtags") or []
    if isinstance(hashtags, list):
        out["hashtags"] = [str(tag).strip() for tag in hashtags if str(tag).strip()][:6]
    else:
        out["hashtags"] = []

    out["hook_type"] = str(out.get("hook_type") or "mimari")
    return out
