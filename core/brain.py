import json
import os
import re
import time
import requests

FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
RETRY_STATUSES = {429, 500, 502, 503, 504}

TR_INDUSTRY_LEXICON = [
    "vardiya amiri",
    "bakım-onarım formu",
    "WhatsApp onay trafiği",
    "ERP/Excel çakışması",
    "tedarikçi termin gecikmesi",
    "ISO ve kalite denetimi",
    "haftalık patron raporu",
    "depo sayım farkı",
    "müşteri şikayet & garanti dosyası",
    "manuel irsaliye/fatura kontrolü",
    "satınalma teklif onayı",
    "makine arıza geçmişi",
]

DYNAMIC_CTA_KEYWORDS = ["ANALİZ", "CHECKLIST", "ONAY", "RAPOR", "SÜREÇ"]

HOOK_GUIDE = {
    "curiosity_gap": "Ilk 1.2 saniyede merak boslugu acan tek cumle (or. 'Fabrikada kimsenin fark etmedigi o 17 dakikalik kayip...').",
    "contrarian_take": "Alisilmis bilgiye meydan okuyan sert acilis (or. 'Daha cok eleman almak uretimi hizlandirmiyor, aksine yavaslatiyor.').",
    "pattern_interrupt": "Duolingo tarz? hafif abs?rt, enerjik ve ilk 1.2 saniyede kayd?rmay? durduran ?ok c?mle (?r. 'Excel dosyan?z az ?nce a?layarak kapand?.').",
    "cost_comparison": "Hi? bu i?i yapmayan birinin bile merak edece?i ?arp?c? zaman/para fark?yla a? (?r. '3 g?nl?k i? 8 saniyede biterse ne olur?').",
    "before_after": "Kaotik, stresli insan s?reci ile tek t?kta akan yapay zeka aras?ndaki komik/keskin kontrastla a?.",
    "myth_breaker": "Herkesin normal sand??? ama asl?nda komik/pahal? bir i? al??kanl???n? zeki bir espriyle k?r.",
    "diagnostic_question": "Hem ?al??anlar?n hem patronlar?n 'vallahi bizde de b?yle' diye g?l?p yorum yapaca?? tek c?mlelik soru sor.",
}


def _model_order() -> list[str]:
    primary = (os.environ.get("GEMINI_MODEL") or "").strip()
    ordered = []
    for name in [primary, *FALLBACK_MODELS]:
        if name and name not in ordered:
            ordered.append(name)
    return ordered



def _live_trends_block(limit: int = 10) -> str:
    """Sifir API key ile Google Trends TR, Google News, Reddit ve Hacker News trendlerini ceker."""
    import json
    import urllib.request
    import xml.etree.ElementTree as ET

    titles = []

    # 1. Google Trends TR & Google News RSS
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
                    titles.append(f"[G?ndem] {txt}")
                if len(titles) >= limit:
                    break
        except Exception:
            continue

    # 2. Reddit (acik JSON API - sifir key)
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
                t = (child.get("data", {}).get("title") or "").strip()
                if t and f"[r/{sub}] {t}" not in titles:
                    titles.append(f"[r/{sub}] {t}")
                if len(titles) >= limit:
                    break
        except Exception:
            continue

    # 3. Hacker News (acik API - sifir key)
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
                t = (item.get("title") or "").strip()
                if t:
                    titles.append(f"[HN] {t}")
        except Exception:
            pass

    cta_rule = (
        "\n\nMUSTERI KAZANIMI (CTA) KILIDI:\n"
        "- Her videonun SON sahnesini ve gonderi aciklamasini (caption) sadece 'takip et/begen' ile BITIRME.\n"
        "- Somut bir yorum/DM tetikleyicisi kullan: Ornegin \"Yoruma 'OTOMASYON' yaz, "
        "fabrikanizda veya ekibinizde belge ve onay sureclerinin kac saat kaybettigini gosteren "
        "ucretsiz 1 dakikalik surec analizini DM'den atayim.\" tarzinda net, dusuk surtunmeli bir B2B teklifle bitir."
    )

    if not titles:
        try:
            from core.analytics_optimizer import get_winning_formula_block
            win_block = get_winning_formula_block()
            viral_block = _competitor_viral_topics_block()
            if viral_block:
                lines.append('')
                lines.append(viral_block)
            if win_block:
                lines.append('')
                lines.append(win_block)
        except Exception:
            pass
    return cta_rule

    bullet = chr(10).join(f"- {t}" for t in titles[:limit])
    return (
        chr(10) + chr(10) + "COK KANALLI CANLI TREND RADARI (Google Trends TR, Haberler, Reddit, Hacker News):" + chr(10)
        + bullet + chr(10)
        + "Eger uygunsa ilk cumledeki kancani veya ornegini bu canli gundemlerden biriyle zekice bagla; "
        + "alakali degilse sadece bu guncel ve enerjik tonu koru."
        + cta_rule
    )

def _recent_topics_block(days: int = 14, limit: int = 20) -> str:
    """Son N gunde kullanilan konulari DB'den cekip tekrar engelleme notu uretir."""
    try:
        from datetime import datetime, timedelta
        from core.analytics_optimizer import TZ_TR, get_conn
        since = (datetime.now(TZ_TR) - timedelta(days=days)).isoformat()
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT topic FROM posts
                WHERE topic IS NOT NULL AND TRIM(topic) != ''
                  AND scheduled_at >= ?
                ORDER BY scheduled_at DESC
                LIMIT ?
                """,
                (since, limit),
            ).fetchall()
        topics = [r[0].strip() for r in rows if r[0]]
        if not topics:
            return ""
        bullet = "\n".join(f"- {t}" for t in topics)
        return (
            "\n\nTEKRAR ENGELLEME KURALI (Son 14 günde işlenen konular):\n"
            f"{bullet}\n"
            "Bu konularla aynı veya çok benzer bir başlık/açı üretme; farklı bir problem veya süreç seç."
        )
    except Exception:
        return ""


def _call_gemini_json(system_prompt: str, user_prompt: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY tanımlı değil.")

    _trend_note = _live_trends_block()
    _final_user_prompt = user_prompt + _trend_note if _trend_note else user_prompt
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": _final_user_prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }

    last_error = None
    for model in _model_order():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(2):
            try:
                resp = requests.post(
                    url,
                    headers={"x-goog-api-key": api_key},
                    json=payload,
                    timeout=75,
                )
                if resp.status_code in RETRY_STATUSES:
                    last_error = f"{model} ({resp.status_code}): {resp.text[:200]}"
                    print(f"[AI] Geçici yoğunluk ({model}, HTTP {resp.status_code}), tekrar deneniyor...")
                    time.sleep(8 * (attempt + 1))
                    continue
                if not resp.ok:
                    last_error = f"{model} ({resp.status_code}): {resp.text[:300]}"
                    break

                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text)
                return json.loads(raw_text)
            except (requests.RequestException, KeyError, json.JSONDecodeError) as exc:
                last_error = f"{model}: {exc}"
                time.sleep(2 * (attempt + 1))

    raise RuntimeError(f"Tüm Gemini modelleri başarısız oldu. Son hata: {last_error}")


def _score_and_refine_hook(package: dict, target_platform: str) -> dict:
    if isinstance(package, list):
        package = {"scenes": package}
    elif not isinstance(package, dict):
        package = {}

    scenes = package.get("scenes") or []
    if not scenes or not isinstance(scenes[0], dict):
        return package

    hook_scene = scenes[0]
    system_prompt = """
Sen acımasız bir kısa video (Reels/Shorts/TikTok) kanca editörüsün.
Verilen ilk sahne (hook) bir fabrika müdürünü, COO'yu veya şirket sahibini ilk 2 saniyede kaydırırken durdurur mu?
Değerlendir:
- Genel/klişe laflar, soyut "yapay zeka devrimi" dili veya uzun cümleler -> DÜŞÜK PUAN (1-6).
- Somut operasyonel acı, tanıdık bir kaos, net kontrast veya nokta atışı soru -> YÜKSEK PUAN (8-10).
Eğer puan 8'in altındaysa daha sert, kısa (max 7 kelime başlık, max 9 kelime seslendirme) bir hook yaz.
Sadece geçerli JSON döndür.
"""
    user_prompt = json.dumps(
        {
            "platform": target_platform,
            "topic": package.get("topic", ""),
            "current_hook": {
                "badge": hook_scene.get("badge", ""),
                "headline": hook_scene.get("headline", ""),
                "subtext": hook_scene.get("subtext", ""),
                "voiceover": hook_scene.get("voiceover", ""),
            },
            "schema": {
                "score": 8,
                "reason": "Kısa neden",
                "improved_headline": "Eğer score < 8 ise yeni başlık (max 7 kelime)",
                "improved_subtext": "Eğer score < 8 ise yeni alt metin (max 11 kelime)",
                "improved_voiceover": "Eğer score < 8 ise yeni seslendirme (max 9 kelime)",
            },
        },
        ensure_ascii=False,
    )
    try:
        review = _call_gemini_json(system_prompt, user_prompt)
        score = int(review.get("score", 8))
        if score < 8:
            if review.get("improved_headline"):
                hook_scene["headline"] = review["improved_headline"]
            if review.get("improved_subtext"):
                hook_scene["subtext"] = review["improved_subtext"]
            if review.get("improved_voiceover"):
                hook_scene["voiceover"] = review["improved_voiceover"]
            print(f"[HookGate] Kanca {score}/10 idi -> güçlendirildi: {hook_scene['headline']}")
        else:
            print(f"[HookGate] Kanca onaylandı ({score}/10): {hook_scene.get('headline', '')}")
    except Exception as exc:
        print(f"[HookGate] Atlama (hata: {exc})")
    return package


def generate_b2b_video_package(
    brand_memory: dict,
    learning_context: dict,
    market_signals: list[str],
    platform: str,
    avoid_topics: list[str] | None = None,
    strategy: dict | None = None,
    viral_hooks: list[str] | None = None,
) -> dict:
    strat = strategy or {}
    target_sec = min(20, int(strat.get("target_duration_sec", 17)))
    hook_formula = strat.get("hook_formula", "pattern_interrupt")
    pillar = strat.get("pillar", "Operasyonel onay ve belge süreçleri")
    target_words = max(42, int(target_sec * 2.55))
    scene_count = 4 if target_sec <= 23 else (5 if target_sec <= 36 else 6)

    import random as _rnd
    _plans_4 = [
        ["hook", "steps", "metric_bar", "cta"],
        ["hook", "metric_bar", "comparison", "cta"],
        ["hook", "comparison", "steps", "cta"],
        [... trimmed ...]