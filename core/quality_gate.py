from __future__ import annotations

from copy import deepcopy
from typing import Any

BANNED_PHRASES = {
    "devrim niteliğinde",
    "inanılmaz",
    "çığır açan",
    "görünmeyen maliyet",
    "gizli maliyet",
    "yapay zeka çağı",
    "mühendisler gününü",
}

DEFAULT_HASHTAGS = ["#VelrixAI", "#Sanayi", "#Otomasyon", "#Verimlilik", "#AI"]


def _env_brand_name(brand_memory: dict[str, Any] | None) -> str:
    brand = brand_memory or {}
    return str(brand.get("brand_name") or "Velrix AI").strip() or "Velrix AI"


def _cta_keyword(brand_memory: dict[str, Any] | None) -> str:
    brand = brand_memory or {}
    return str((brand.get("cta_policy") or {}).get("keyword") or "ANALİZ").strip() or "ANALİZ"


def _contact_url(brand_memory: dict[str, Any] | None) -> str:
    brand = brand_memory or {}
    return str((brand.get("cta_policy") or {}).get("contact_url") or "").strip()


def _shorten_words(text: str, max_words: int) -> str:
    words = [word for word in (text or "").split() if word]
    return " ".join(words[:max_words]).strip()


def _contains_banned(text: str) -> bool:
    low = (text or "").lower()
    return any(phrase in low for phrase in BANNED_PHRASES)


def _normalize_hashtags(hashtags: list[str] | None, minimum: int = 4, maximum: int = 5) -> list[str]:
    normalized: list[str] = []
    for raw in hashtags or []:
        tag = str(raw).strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag.lstrip('#')}"
        if tag not in normalized:
            normalized.append(tag)

    for fallback in DEFAULT_HASHTAGS:
        if len(normalized) >= minimum:
            break
        if fallback not in normalized:
            normalized.append(fallback)

    return normalized[:maximum]


def _score_common_text(text: str) -> tuple[int, list[str]]:
    score = 0
    flags: list[str] = []
    clean = (text or "").strip()
    words = [w for w in clean.split() if w]

    if clean:
        score += 12
    else:
        flags.append("empty_text")

    if 40 <= len(clean) <= 1800:
        score += 12
    else:
        flags.append("text_length_out_of_range")

    if len(words) >= 8:
        score += 6
    else:
        flags.append("too_short")

    if not _contains_banned(clean):
        score += 10
    else:
        flags.append("banned_phrase")

    if "yoruma" in clean.lower() or "analiz" in clean.lower():
        score += 8
    else:
        flags.append("cta_missing")

    return score, flags


def _score_hashtags(hashtags: list[str]) -> tuple[int, list[str]]:
    score = 0
    flags: list[str] = []
    count = len(hashtags)
    if 4 <= count <= 5:
        score += 10
    else:
        flags.append("hashtags_count")
    if len(set(hashtags)) == count:
        score += 4
    else:
        flags.append("duplicate_hashtags")
    return score, flags


def _score_scenes(scenes: list[dict[str, Any]]) -> tuple[int, list[str]]:
    score = 0
    flags: list[str] = []
    count = len(scenes)
    if 4 <= count <= 7:
        score += 16
    elif count == 0:
        flags.append("missing_scenes")
    else:
        flags.append("scene_count_out_of_range")

    if scenes:
        hook = scenes[0] or {}
        finale = scenes[-1] or {}
        hook_text = " ".join(str(hook.get(field, "")) for field in ("headline", "subtext", "voiceover"))
        finale_text = " ".join(str(finale.get(field, "")) for field in ("headline", "subtext", "voiceover"))
        if hook_text:
            score += 10
        else:
            flags.append("hook_missing")
        if finale_text and ("yoruma" in finale_text.lower() or "analiz" in finale_text.lower()):
            score += 10
        else:
            flags.append("cta_scene_missing")

    return score, flags


def score_video_package(package: dict[str, Any], brand_memory: dict[str, Any] | None = None) -> dict[str, Any]:
    refined = deepcopy(package)
    title = str(refined.get("title") or "").strip()
    caption = str(refined.get("caption") or "").strip()
    hashtags = _normalize_hashtags(list(refined.get("hashtags") or []))
    scenes = [scene for scene in (refined.get("scenes") or []) if isinstance(scene, dict)]

    score = 40
    flags: list[str] = []

    if title:
        score += 12
    else:
        flags.append("missing_title")

    if len(title) <= 88:
        score += 6
    else:
        flags.append("title_too_long")

    text_score, text_flags = _score_common_text(caption)
    score += text_score
    flags.extend(text_flags)

    tag_score, tag_flags = _score_hashtags(hashtags)
    score += tag_score
    flags.extend(tag_flags)

    scene_score, scene_flags = _score_scenes(scenes)
    score += scene_score
    flags.extend(scene_flags)

    if _env_brand_name(brand_memory) in caption:
        score += 3

    score = max(0, min(100, score))
    return {
        "score": score,
        "flags": sorted(set(flags)),
        "platform": refined.get("platform"),
        "title": title,
        "caption": caption,
        "hashtags": hashtags,
    }


def score_linkedin_post(package: dict[str, Any], brand_memory: dict[str, Any] | None = None) -> dict[str, Any]:
    refined = deepcopy(package)
    text = str(refined.get("text") or refined.get("caption") or "").strip()
    hashtags = _normalize_hashtags(list(refined.get("hashtags") or []), minimum=3, maximum=4)
    topic = str(refined.get("topic") or "").strip()

    score = 45
    flags: list[str] = []

    text_score, text_flags = _score_common_text(text)
    score += text_score
    flags.extend(text_flags)

    tag_score, tag_flags = _score_hashtags(hashtags)
    score += tag_score
    flags.extend(tag_flags)

    if topic:
        score += 5
    else:
        flags.append("missing_topic")

    if len(text) <= 1800:
        score += 5
    else:
        flags.append("linkedin_text_too_long")

    score = max(0, min(100, score))
    return {
        "score": score,
        "flags": sorted(set(flags)),
        "platform": refined.get("platform", "linkedin"),
        "text": text,
        "hashtags": hashtags,
        "topic": topic,
    }


def upgrade_video_package(
    package: dict[str, Any],
    *,
    brand_memory: dict[str, Any] | None = None,
    platform: str = "instagram",
    strategy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    refined = deepcopy(package)
    strategy = strategy or {}
    brand_name = _env_brand_name(brand_memory)
    cta_kw = _cta_keyword(brand_memory)
    contact_url = _contact_url(brand_memory)
    topic = str(refined.get("topic") or strategy.get("pillar") or brand_name).strip() or brand_name
    formula = str(strategy.get("hook_formula") or "pattern_interrupt")

    scenes = [scene for scene in (refined.get("scenes") or []) if isinstance(scene, dict)]
    normalized_scenes: list[dict[str, Any]] = []

    for idx, scene in enumerate(scenes[:7]):
        safe = dict(scene)
        safe.setdefault("badge", "VELRIX AI")
        safe.setdefault("headline", _shorten_words(topic, 8))
        safe.setdefault("subtext", "")
        safe.setdefault("voiceover", "")
        safe.setdefault("metric", "")
        safe.setdefault("cta_keyword", cta_kw)

        if idx == 0:
            safe["headline"] = _shorten_words(safe.get("headline") or topic, 8)
            safe["subtext"] = _shorten_words(safe.get("subtext") or topic, 10)
            safe["voiceover"] = _shorten_words(safe.get("voiceover") or safe["subtext"] or topic, 12)
            safe["metric"] = safe.get("metric") or "DURAKLAT"
        elif idx == len(scenes[:7]) - 1:
            safe["badge"] = "SON ADIM"
            safe["headline"] = f"Yoruma {cta_kw} yaz"
            safe["subtext"] = "1 dakikalık süreç analizi al"
            safe["voiceover"] = f"Yoruma {cta_kw} yaz, birlikte bakalım."
            safe["metric"] = ""
        else:
            safe["headline"] = _shorten_words(safe.get("headline") or topic, 8)
            safe["subtext"] = _shorten_words(safe.get("subtext") or safe.get("voiceover") or "", 12)
            safe["voiceover"] = _shorten_words(safe.get("voiceover") or safe["subtext"] or "", 12)
            safe["metric"] = _shorten_words(safe.get("metric") or "", 4)

        for key in ("headline", "subtext", "voiceover"):
            if _contains_banned(str(safe.get(key, ""))):
                safe[key] = _shorten_words(topic, 8) if key == "headline" else "Süreç daha hızlı ilerleyebilir."

        normalized_scenes.append(safe)

    if not normalized_scenes:
        normalized_scenes = [
            {
                "badge": "VELRIX AI",
                "headline": _shorten_words(topic, 8),
                "subtext": "Operasyonel akışın nerede tıkandığını görün.",
                "voiceover": "Operasyonel akışın nerede tıkandığını görün.",
                "metric": "DURAKLAT",
                "cta_keyword": cta_kw,
            },
            {
                "badge": "SON ADIM",
                "headline": f"Yoruma {cta_kw} yaz",
                "subtext": "1 dakikalık süreç analizi al",
                "voiceover": f"Yoruma {cta_kw} yaz, birlikte bakalım.",
                "metric": "",
                "cta_keyword": cta_kw,
            },
        ]

    title = _shorten_words(str(refined.get("title") or topic), 10)
    if _contains_banned(title):
        title = _shorten_words(topic, 10)
    refined["title"] = title[:88]

    caption_parts = []
    base_caption = _shorten_words(str(refined.get("caption") or ""), 18)
    if base_caption:
        caption_parts.append(base_caption)
    else:
        caption_parts.append(_shorten_words(topic, 16))
    caption_parts.append(f"Yoruma {cta_kw} yaz.")
    if contact_url:
        caption_parts.append(contact_url)
    refined["caption"] = "\n".join(part for part in caption_parts if part)

    hashtags = _normalize_hashtags(list(refined.get("hashtags") or []), minimum=4, maximum=5)
    refined["hashtags"] = hashtags
    refined["hook_type"] = str(refined.get("hook_type") or formula or "mimari")
    refined["content_pillar"] = str(strategy.get("pillar") or refined.get("content_pillar") or "Operasyonel süreç otomasyonu")
    refined["topic"] = topic
    refined["platform"] = platform
    refined["scenes"] = normalized_scenes
    refined["quality_gate"] = score_video_package(refined, brand_memory)
    return refined


def upgrade_linkedin_post(
    package: dict[str, Any],
    *,
    brand_memory: dict[str, Any] | None = None,
    strategy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    refined = deepcopy(package)
    strategy = strategy or {}
    cta_kw = _cta_keyword(brand_memory)
    contact_url = _contact_url(brand_memory)

    text = str(refined.get("text") or refined.get("caption") or "").replace("görünmeyen maliyet", "operasyon kaybı")
    text = _shorten_words(text, 180)
    if cta_kw.lower() not in text.lower():
        text = f"{text}\n\nYoruma {cta_kw} yaz.".strip()
    if contact_url and contact_url not in text:
        text = f"{text}\n{contact_url}".strip()

    hashtags = _normalize_hashtags(list(refined.get("hashtags") or []), minimum=3, maximum=4)
    topic = _shorten_words(str(refined.get("topic") or strategy.get("pillar") or "Operasyon konusu"), 10)

    refined["text"] = text
    refined["topic"] = topic
    refined["hashtags"] = hashtags
    refined["platform"] = "linkedin"
    refined["quality_gate"] = score_linkedin_post(refined, brand_memory)
    return refined


def main() -> int:
    sample = {
        "title": "Operasyon akışında kaybolan süre",
        "caption": "WhatsApp, Excel ve onay beklemek işleri yavaşlatıyor. Yoruma ANALİZ yaz.",
        "hashtags": ["VelrixAI", "Sanayi", "Otomasyon"],
        "scenes": [
            {"headline": "Excel yine işi bozdu", "subtext": "Yavaş akış", "voiceover": "Yavaş akış"},
            {"headline": "Sorun kapasite değil", "subtext": "Sorun akış", "voiceover": "Sorun akış"},
            {"headline": "Yoruma ANALİZ yaz", "subtext": "1 dakikalık süreç analizi al", "voiceover": "Yoruma ANALİZ yaz, birlikte bakalım."},
        ],
    }
    print(score_video_package(sample))
    print(upgrade_video_package(sample, brand_memory={"brand_name": "Velrix AI", "cta_policy": {"keyword": "ANALİZ"}}))
    print(score_linkedin_post({"text": "Kısa bir test postu", "hashtags": ["#VelrixAI"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
