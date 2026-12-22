import json
import os
import re
import time
import requests

FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-2.5-flash-lite",
]
RETRY_STATUSES = {500, 502, 503, 504}

HOOK_GUIDE = {
    "pattern_interrupt": "Ezber bozan, doğrudan ilk saniyede durduran kısa iddia (ör. 'Bu süreci hâlâ e-postayla yönetmek yanlış.')",
    "cost_comparison": "İki net yaklaşımın zaman/hata farkını hemen ilk cümlede yüzleştir (rakam veriyorsan 'örnek senaryo' belirt).",
    "before_after": "Önceki kaotik durum ile otomatik akış arasındaki keskin kontrastla aç.",
    "myth_breaker": "Yöneticilerin doğru sandığı yaygın bir yanlışı sakin ama sert bir dille kır.",
    "diagnostic_question": "Fabrika müdürü veya CEO'nun 'evet bu bizde oluyor' diyeceği nokta atışı tek bir soru sor.",
}


def _model_order() -> list[str]:
    primary = (os.environ.get("GEMINI_MODEL") or "").strip()
    ordered = []
    for name in [primary, *FALLBACK_MODELS]:
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def _call_gemini_json(system_prompt: str, user_prompt: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY tanımlı değil.")

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.8,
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
                    time.sleep(6 * (attempt + 1))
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
    target_sec = int(strat.get("target_duration_sec", 28))
    hook_formula = strat.get("hook_formula", "pattern_interrupt")
    pillar = strat.get("pillar", "Operasyonel onay ve belge süreçleri")
    target_words = max(42, int(target_sec * 2.55))
    scene_count = 4 if target_sec <= 23 else (5 if target_sec <= 36 else 6)

    layout_plan = (
        ["hook", "comparison", "metric_bar", "cta"]
        if scene_count == 4
        else (
            ["hook", "comparison", "steps", "metric_bar", "cta"]
            if scene_count == 5
            else ["hook", "comparison", "metric_bar", "steps", "comparison", "cta"]
        )
    )

    system_prompt = f"""
Sen viral B2B kısa video (Reels / Shorts) yönetmeni ve kurumsal büyüme stratejistisin.
Hedef kitle: CEO, COO, CFO, Fabrika Müdürü ve IT Yöneticileri.

KESİN KURALLAR:
1. Video tam {target_sec} saniye civarında bitecek şekilde TOPLAM ~{target_words} kelime seslendirme yaz.
2. İlk sahne (hook) EN FAZLA 8-10 kelime seslendirme olsun; ilk 2 saniyede izleyiciyi durdursun.
3. YASAK KLIŞELER: "Görünmeyen maliyet", "Gizli maliyet", "Mühendisler gününü...", "Devrim niteliğinde", "İnanılmaz", "Çığır açan".
4. Asla uydurma müşteri adı, gerçekmiş gibi sunulan uydurma istatistik veya fiyat yazma. Örnek bar/karşılaştırma veriyorsan "is_example": true yap.
5. Her sahne aşağıdaki tam layout sırasını kullansın: {layout_plan}
6. Başlıklar kısa, keskin ve yüksek kontrastlı olsun.
7. Sadece geçerli JSON döndür.
"""
    user_prompt = json.dumps(
        {
            "brand": {
                "name": brand_memory["brand_name"],
                "value_proposition": brand_memory["value_proposition"],
                "cta_keyword": brand_memory["cta_policy"]["keyword"],
                "contact_url": brand_memory["cta_policy"]["contact_url"],
            },
            "platform": platform,
            "mandatory_pillar": pillar,
            "mandatory_hook_formula": hook_formula,
            "hook_formula_instruction": HOOK_GUIDE.get(hook_formula, ""),
            "viral_title_structure_examples": viral_hooks[:4] if viral_hooks else [],
            "fresh_news_signals": market_signals[:5],
            "past_performance_learnings": learning_context,
            "do_not_repeat_topics": avoid_topics or [],
            "target_duration_sec": target_sec,
            "required_output_schema": {
                "topic": "Net video konusu",
                "hook_type": "roi_hesabi | hata_maliyeti | mimari | vaka",
                "title": "60 karakteri geçmeyen dikkat çekici B2B başlık",
                "caption": "Sert ilk satır + kısa çıkarım + yoruma ANALİZ CTA",
                "hashtags": ["#Ornek1", "#Ornek2", "#Ornek3", "#Ornek4", "#Ornek5"],
                "scenes": [
                    {
                        "layout": "hook | comparison | metric_bar | steps | cta",
                        "badge": "Kısa rozet (2 kelime max)",
                        "headline": "Büyük çarpıcı başlık (max 7 kelime)",
                        "subtext": "Kısa destek satırı (max 12 kelime)",
                        "metric": "hook veya metric_bar için kısa vurgu (ör. '2 GÜN → 5 DK' veya '')",
                        "left_title": "comparison için üst/eski başlık (ör. 'MANUEL AKIŞ')",
                        "left_items": ["comparison için 2 kısa sorun maddesi"],
                        "right_title": "comparison için alt/yeni başlık (ör. 'VELRIX AI')",
                        "right_items": ["comparison için 2 kısa çözüm maddesi"],
                        "bars": [
                            {"label": "Eski Süreç", "value": 92, "note": "Yüksek bekleme"},
                            {"label": "Otomatik Akış", "value": 18, "note": "Tek ekran"}
                        ],
                        "is_example": True,
                        "steps": ["1. kısa adım", "2. kısa adım", "3. kısa adım"],
                        "cta_keyword": "ANALİZ",
                        "voiceover": "Bu sahnede doğal okunacak seslendirme cümlesi",
                    }
                ],
            },
        },
        ensure_ascii=False,
    )
    return _call_gemini_json(system_prompt, user_prompt)


def generate_linkedin_post(
    brand_memory: dict,
    learning_context: dict,
    market_signals: list[str],
    avoid_topics: list[str] | None = None,
    pillar: str | None = None,
) -> dict:
    system_prompt = """
Sen sanayi ve kurumsal yazılım alanında yazan bir kurucu / B2B stratejistisin.
LinkedIn'de CEO, COO, Fabrika Müdürü ve IT direktörlerine yönelik sade, keskin, mühendislik odaklı bir Türkçe gönderi yaz.
Kurallar:
- Uydurma rakam, müşteri adı veya abartılı vaat kullanma.
- İlk 2 satır sert ve tanıdık bir operasyonel gerçeği vursun.
- Sonda yorum başlatan net bir soru ve sade bir CTA olsun.
- Sadece geçerli JSON döndür.
"""
    user_prompt = json.dumps(
        {
            "brand": brand_memory["brand_name"],
            "cta_policy": brand_memory["cta_policy"],
            "mandatory_pillar": pillar or "",
            "past_performance_learnings": learning_context,
            "do_not_repeat_recent_topics": avoid_topics or [],
            "recent_industry_signals": market_signals[:5],
            "required_output_schema": {
                "topic": "Gönderi konusu (kısa)",
                "hook_type": "roi_hesabi | hata_maliyeti | mimari | vaka",
                "text": "LinkedIn gönderi gövdesi (hashtagler hariç)",
                "hashtags": ["#Ornek1", "#Ornek2", "#Ornek3", "#Ornek4"],
            },
        },
        ensure_ascii=False,
    )
    return _call_gemini_json(system_prompt, user_prompt)


def classify_and_draft_comment_reply(
    brand_memory: dict,
    post_topic: str,
    comment_text: str,
) -> dict:
    system_prompt = """
Sen kurumsal bir yazılım şirketinin iletişim yöneticisisin.
Gelen yorumu analiz et:
- "spam": küfür, reklam, alakasız bot veya trol -> action="ignore"
- "lead": fiyat, demo, nasıl çalışır, bizim şirkete uyar mı, bilgi istiyorum, ANALİZ -> action="reply", net değer + ücretsiz analiz/iletişim yönlendirmesi
- "technical": mimari, entegrasyon, güvenlik, gizlilik sorusu -> action="reply", dürüst ve net cevap
- "general": teşekkür, onay, görüş -> action="reply", kısa ve olgun karşılık
Fiyat veya garanti taahhüdü uydurma. Türkçe, profesyonel ve kısa yanıt yaz.
Sadece JSON döndür.
"""
    user_prompt = json.dumps(
        {
            "brand": brand_memory["brand_name"],
            "cta_policy": brand_memory["cta_policy"],
            "post_topic": post_topic,
            "comment": comment_text,
            "schema": {
                "action": "reply | ignore",
                "category": "lead | technical | general | spam",
                "reply": "Gönderilecek yanıt veya boş string",
            },
        },
        ensure_ascii=False,
    )
    return _call_gemini_json(system_prompt, user_prompt)
