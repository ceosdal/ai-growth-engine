from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

import requests

from .config import TZ_TR, load_config
from .memory_store import ApexMemory

_TR_MAP = str.maketrans({
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
})


def _now() -> str:
    return datetime.now(TZ_TR).isoformat()


def _slug(text: str) -> str:
    ascii_text = str(text or "").translate(_TR_MAP).lower().strip()
    ascii_text = re.sub(r"[^a-z0-9 _-]+", "", ascii_text)
    ascii_text = re.sub(r"[\s-]+", "_", ascii_text)
    return re.sub(r"_+", "_", ascii_text).strip("_")[:56] or "velrix_pack"


def _clean(s: str) -> str:
    return " ".join(str(s or "").replace("\n", " ").split()).strip()


def _short_hash(text: str, length: int = 12) -> str:
    return sha256(text.encode("utf-8")).hexdigest()[:length]


@dataclass(slots=True)
class SceneSpec:
    index: int
    stage: str
    headline: str
    subtext: str
    voiceover: str
    seconds: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PlatformCopy:
    title: str
    caption: str
    hashtags: list[str]
    first_comment: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ContentPackage:
    package_id: str
    created_at: str
    topic: str
    pillar: str
    format: str
    hook: str
    problem: str
    solution: str
    metric: str
    roi: str
    cta: str
    scenes: list[SceneSpec]
    title: str
    narration: str
    platform_texts: dict[str, PlatformCopy]
    hashtags: list[str]
    metadata: dict[str, Any]
    file_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["scenes"] = [scene.to_dict() for scene in self.scenes]
        payload["platform_texts"] = {k: v.to_dict() for k, v in self.platform_texts.items()}
        return payload


SCENARIO_LIBRARY: list[dict[str, Any]] = [
    {
        "pillar": "Mesai Savaşları",
        "format": "reel",
        "topic": "Fatura onayı 4 saatten 8 saniyeye",
        "problem": "Cuma 17:55’te ek dosyalar, e-postalar ve WhatsApp mesajları arasında kaybolan fatura onayı.",
        "solution": "Velrix AI belgeyi okur, hataları ayıklar ve onay akışını tek ekranda tamamlar.",
        "metric": "4 saat → 8 saniye",
        "roi": "%92 daha hızlı onay akışı",
        "cta": "Demo için yoruma VELRIX yaz",
        "question": "Sizde bir fatura onayı ortalama kaç saat sürüyor?",
        "hashtags": ["#VelrixAI", "#Otomasyon", "#Fatura", "#B2B", "#YapayZeka", "#MesaiSavaslari"],
        "hook_pool": [
            "Bir faturanın onayı neden hâlâ 4 saat sürüyor?",
            "Cuma 17:55’te yine fatura peşinde misiniz?",
            "WhatsApp grubunda fatura onayı dönemi bitti.",
        ],
    },
    {
        "pillar": "Kriz Anatomisi",
        "format": "reel",
        "topic": "Sözleşme arama süresi 27 dakikadan 11 saniyeye",
        "problem": "Klasörler dağınık, doğru revizyon bulunamıyor, ekip aynı sözleşmeyi üç kişiye birden soruyor.",
        "solution": "Velrix AI tüm kurumsal arşivi anında tarar, ilgili maddeyi saniyeler içinde öne çıkarır.",
        "metric": "27 dk → 11 sn",
        "roi": "Arama maliyeti %95 düşüş",
        "cta": "Kurumsal demo için VELRIX yaz",
        "question": "Eski bir sözleşmeyi bulmak ekibinizin kaç dakikasını alıyor?",
        "hashtags": ["#VelrixAI", "#DokumanYonetimi", "#KurumsalArama", "#Operasyon", "#YapayZeka"],
        "hook_pool": [
            "Bir sözleşmeyi bulmak neden 27 dakika sürüyor?",
            "Arşiv var ama kimse aradığı maddeyi bulamıyor mu?",
            "Aynı PDF dosyasını günde kaç kez arıyorsunuz?",
        ],
    },
    {
        "pillar": "Önce vs Velrix Sonrası",
        "format": "reel",
        "topic": "Onay süreci 6 adımdan 1 akışa indi",
        "problem": "E-posta, PDF, Excel ve telefon trafiği arasında kopan takip zinciri.",
        "solution": "Velrix AI belgeyi sınıflandırır, doğru yetkiliye iletir ve anlık denetim izi tutar.",
        "metric": "6 adım → 1 akış",
        "roi": "%70 daha az manuel takip",
        "cta": "Örnek akış için yoruma VELRIX yaz",
        "question": "Onay süreçlerinizde en çok hangi adımda tıkanıyorsunuz?",
        "hashtags": ["#VelrixAI", "#Workflow", "#KurumsalAI", "#DijitalDonusum", "#ROI"],
        "hook_pool": [
            "Önce 6 adım ve kaos, sonra tek akış.",
            "Aynı onayı neden altı farklı kanaldan takip ediyorsunuz?",
            "Manuel takip, şirketinizin en büyük gizli maliyeti.",
        ],
    },
    {
        "pillar": "Yönetici / COO İçgörüsü",
        "format": "reel",
        "topic": "Yönetici gözüyle darboğaz görünürlüğü",
        "problem": "Raporlar geç geliyor, işin nerede tıkandığı ancak kriz büyüyünce fark ediliyor.",
        "solution": "Velrix AI bekleyen tüm onay ve belgeleri tek yönetici panelinde gerçek zamanlı gösterir.",
        "metric": "1 panel, 0 kör nokta",
        "roi": "Karar hızında %60 artış",
        "cta": "Yönetici demosu için VELRIX yaz",
        "question": "Operasyonda işin nerede tıkandığını anlık görebiliyor musunuz?",
        "hashtags": ["#VelrixAI", "#COO", "#Yonetim", "#Operasyon", "#YapayZeka"],
        "hook_pool": [
            "Yönetici operasyonu değil, darboğazı anlık görmeli.",
            "Rapor çok ama net cevap yok mu?",
            "Kriz büyümeden hangi masada iş beklediğini görebilirsiniz.",
        ],
    },
    {
        "pillar": "Kriz Anatomisi",
        "format": "reel",
        "topic": "Satın alma talebi 18 dakikadan 22 saniyeye",
        "problem": "Eksik talep formları yüzünden satın alma ve üretim birimleri arasında bitmeyen yazışmalar.",
        "solution": "Velrix AI eksik alanları anında yakalar, bütçe kontrolünü yapar ve onaycıya yönlendirir.",
        "metric": "18 dk → 22 sn",
        "roi": "Operasyon yükünde %78 düşüş",
        "cta": "Satın alma demosu için VELRIX yaz",
        "question": "Eksik talep formları ekibinize haftada kaç saat kaybettiriyor?",
        "hashtags": ["#VelrixAI", "#Satinalma", "#Sanayi", "#Otomasyon", "#B2B"],
        "hook_pool": [
            "Bir satın alma talebi neden üç gün masada bekler?",
            "Eksik form yüzünden üretim hattı bekliyor mu?",
            "Satın alma sürecindeki görünmez zaman kaybını durdurun.",
        ],
    },
    {
        "pillar": "Mesai Savaşları",
        "format": "reel",
        "topic": "Vardiya devir raporu 35 dakikadan 40 saniyeye",
        "problem": "Gece vardiyası notları sabah ekibine eksik geçiyor, kritik arıza kayıtları gözden kaçıyor.",
        "solution": "Velrix AI vardiya kayıtlarını otomatik özetler, öncelikli aksiyon listesini sabah hazır eder.",
        "metric": "35 dk → 40 sn",
        "roi": "Tekrarlayan hata %66 azalır",
        "cta": "Fabrika demosu için VELRIX yaz",
        "question": "Vardiya devirlerinde en sık hangi bilgi kayboluyor?",
        "hashtags": ["#VelrixAI", "#Uretim", "#Sanayi40", "#Vardiya", "#Otomasyon"],
        "hook_pool": [
            "Sabah vardiya ekibi gece ne olduğunu neden arıyor?",
            "35 dakikalık vardiya devrini 40 saniyeye indirin.",
            "Eksik vardiya notu, günün ilk üretim kaybıdır.",
        ],
    },
    {
        "pillar": "Kriz Anatomisi",
        "format": "reel",
        "topic": "Kalite uygunsuzluk takibi tek kartta",
        "problem": "Fotoğraflar telefonda, kök neden analizi Excel’de, aksiyonlar e-postada dağınık kalıyor.",
        "solution": "Velrix AI uygunsuzluk kaydını oluşturur, sorumlu atar ve kapanış sürecini takip eder.",
        "metric": "Tek kart, tam izlenebilirlik",
        "roi": "Kapanış süresi %72 kısalır",
        "cta": "Kalite akışı için VELRIX yaz",
        "question": "Kalite uygunsuzluklarını hâlâ Excel’de mi takip ediyorsunuz?",
        "hashtags": ["#VelrixAI", "#KaliteYonetimi", "#Uretim", "#B2B", "#YapayZeka"],
        "hook_pool": [
            "Kalite kayıtları üç farklı yerde duruyorsa takip kopar.",
            "Uygunsuzluk raporlarını tek akışta kapatın.",
            "Denetim geldiğinde belge aramak zorunda değilsiniz.",
        ],
    },
    {
        "pillar": "Yönetici / COO İçgörüsü",
        "format": "reel",
        "topic": "Sabah 07:30 otonom operasyon brifingi",
        "problem": "Güne başlarken 15 farklı tablo ve e-posta kutusunu taramak yöneticinin ilk saatini tüketiyor.",
        "solution": "Velrix AI gece boyunca verileri derler, sabah 07:30’da sadece kritik aksiyonları sunar.",
        "metric": "07:30 hazır brifing",
        "roi": "Günde +90 dk yönetici odağı",
        "cta": "Brifing örneği için VELRIX yaz",
        "question": "Sabah ilk bir saatiniz rapor aramakla mı geçiyor?",
        "hashtags": ["#VelrixAI", "#Yonetici", "#Verimlilik", "#KurumsalAI", "#B2B"],
        "hook_pool": [
            "Güne 15 Excel tablosu açmadan başlamak ister misiniz?",
            "Sabah 07:30’da şirketinizin röntgeni önünüzde hazır.",
            "Veri toplamak yapay zekanın, karar vermek sizin işiniz.",
        ],
    },
    {
        "pillar": "Önce vs Velrix Sonrası",
        "format": "reel",
        "topic": "Depo sayım ve irsaliye eşleştirme",
        "problem": "Gelen irsaliyeleri ERP kayıtlarıyla elle karşılaştırmak hem yavaş hem hataya açık.",
        "solution": "Velrix AI irsaliye görselini okur, siparişle eşleştirir ve farkları anında işaretler.",
        "metric": "12 fark → 0 kaçak",
        "roi": "Stok doğrulama hızı 8x",
        "cta": "Depo otomasyonu için VELRIX yaz",
        "question": "İrsaliye kontrolü deponuzda günde kaç saat sürüyor?",
        "hashtags": ["#VelrixAI", "#Lojistik", "#Depo", "#ERP", "#Otomasyon"],
        "hook_pool": [
            "İrsaliyeleri hâlâ satır satır gözle mi kontrol ediyorsunuz?",
            "Depodaki küçük stok farkları yıl sonunda büyük zarar yazar.",
            "İrsaliyeden ERP’ye saniyeler içinde sıfır hata.",
        ],
    },
    {
        "pillar": "Mesai Savaşları",
        "format": "reel",
        "topic": "İK ve izin onayları 9 mesajdan 1 tıkta",
        "problem": "İzin, avans ve belge talepleri yöneticinin mesaj kutusunda kayboluyor, İK tekrar soruyor.",
        "solution": "Velrix AI talebi standartlaştırır, onay akışını başlatır ve bordro klasörüne işler.",
        "metric": "9 mesaj → 1 tık",
        "roi": "%84 daha az İK operasyon yükü",
        "cta": "İK otomasyonu için VELRIX yaz",
        "question": "Bir izin onayı şirketinizde kaç mesajda çözülüyor?",
        "hashtags": ["#VelrixAI", "#InsanKaynaklari", "#OfisHayati", "#Workflow", "#AI"],
        "hook_pool": [
            "Bir izin talebi için dokuz mesaj atmak normal mi?",
            "İK ekibini belge peşinde koşmaktan kurtarın.",
            "Mesajla yürüyen süreç kontrol değil, kaostur.",
        ],
    },
    {
        "pillar": "Kriz Anatomisi",
        "format": "reel",
        "topic": "Tedarikçi e-postaları 60 saniyede sınıflandı",
        "problem": "Teklif, gecikme uyarısı, fatura ve şikayet aynı ortak gelen kutusunda birbirine karışıyor.",
        "solution": "Velrix AI gelen her e-postayı ekleriyle okuyup ilgili departmana öncelik sırasıyla atar.",
        "metric": "60 sn otonom triyaj",
        "roi": "Tedarikçi dönüş hızı 5x",
        "cta": "E-posta otomasyonu için VELRIX yaz",
        "question": "Ortak gelen kutunuzda her sabah kaç okunmamış mail bekliyor?",
        "hashtags": ["#VelrixAI", "#TedarikZinciri", "#EmailOtomasyonu", "#B2B", "#YapayZeka"],
        "hook_pool": [
            "Tedarikçi e-posta kutusu her sabah yangın yeri mi?",
            "Kritik gecikme maili tekliflerin arasında kaybolmasın.",
            "Gelen kutunuzu yapay zeka saniyeler içinde sınıflandırsın.",
        ],
    },
    {
        "pillar": "Önce vs Velrix Sonrası",
        "format": "reel",
        "topic": "Teknik şartname incelemesi 3 saatten 2 dakikaya",
        "problem": "120 sayfalık ihale veya müşteri şartnamesindeki riskli maddeleri tek tek aramak saatler alıyor.",
        "solution": "Velrix AI tüm şartnameyi tarar, riskleri, terminleri ve maliyet kalemlerini tablo hâlinde çıkarır.",
        "metric": "3 saat → 2 dakika",
        "roi": "Teklif hazırlama kapasitesi 4x",
        "cta": "Şartname analizi için VELRIX yaz",
        "question": "Uzun bir teknik şartnameyi incelemek ekibinizin kaç saatini alıyor?",
        "hashtags": ["#VelrixAI", "#Sartname", "#Muhendislik", "#B2B", "#YapayZeka"],
        "hook_pool": [
            "120 sayfalık şartnameyi 2 dakikada analiz edebilirsiniz.",
            "Tek bir gözden kaçan madde tüm proje kârını eritebilir.",
            "Teklif ekibiniz okuma yükünü değil, kazanma stratejisini yönetsin.",
        ],
    },
]


def _pick_template(memory: ApexMemory, rng: random.Random) -> dict[str, Any]:
    blacklist = memory.topic_blacklist(limit=50)
    candidates = [item for item in SCENARIO_LIBRARY if item["topic"].lower() not in blacklist]
    return rng.choice(candidates or SCENARIO_LIBRARY)


def _maybe_gemini_json(prompt: str, api_key: str, model: str) -> dict[str, Any] | None:
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.8,
            "topP": 0.95,
            "maxOutputTokens": 2400,
            "responseMimeType": "application/json",
        },
    }
    try:
        resp = requests.post(url, json=payload, timeout=90)
        if not resp.ok:
            return None
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text.startswith("```"):
            text = text.strip("`")
            if "\n" in text:
                text = text.split("\n", 1)[-1]
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _validate_gemini_payload(payload: dict[str, Any]) -> None:
    required = {
        "topic", "pillar", "format", "hook", "problem", "solution",
        "metric", "roi", "cta", "title", "narration", "scenes", "platform_texts", "hashtags",
    }
    missing = sorted(required - set(payload.keys()))
    if missing:
        raise ValueError(f"missing_keys:{','.join(missing)}")
    scenes = payload["scenes"]
    if not isinstance(scenes, list) or not (4 <= len(scenes) <= 6):
        raise ValueError("invalid_scenes_count")
    for idx, sc in enumerate(scenes, start=1):
        if not isinstance(sc, dict):
            raise ValueError(f"scene_not_dict:{idx}")
        for k in ("index", "stage", "headline", "subtext", "voiceover", "seconds"):
            if k not in sc:
                raise ValueError(f"scene_missing:{idx}:{k}")
    pt = payload["platform_texts"]
    for key in ("instagram", "tiktok", "youtube", "linkedin", "x"):
        if key not in pt or not isinstance(pt[key], dict):
            raise ValueError(f"platform_missing:{key}")
        for sub in ("title", "caption", "hashtags"):
            if sub not in pt[key]:
                raise ValueError(f"platform_field_missing:{key}:{sub}")


class ContentBrain:
    def __init__(self, memory: ApexMemory | None = None) -> None:
        self.cfg = load_config()
        self.memory = memory or ApexMemory.load()

    def _seed(self) -> int:
        stamp = datetime.now(TZ_TR).strftime("%Y%m%d%H%M")
        recent = self.memory.recent_topics(limit=30)
        basis = stamp + _short_hash(json.dumps(recent, ensure_ascii=False, sort_keys=True))
        return int(_short_hash(basis, 8), 16)

    def _scene_plan(self, t: dict[str, Any], hook: str) -> list[SceneSpec]:
        return [
            SceneSpec(1, "KANCA", hook, t["problem"], f"{hook} {t['problem']}", 4.8),
            SceneSpec(2, "DARBOĞAZ", "Görünmeyen bekleme, sessiz maliyet.", "Tekrarlayan manuel takip ekibin odağını ve hızını tüketir.", "Görünmeyen bekleme, en büyük sessiz maliyettir. Tekrarlayan manuel takip ekibin hızını tüketir.", 4.8),
            SceneSpec(3, "ETKİ", t["metric"], t["roi"], f"Sonuç net: {t['metric']}. {t['roi']}.", 4.8),
            SceneSpec(4, "VELRİX ÇÖZÜMÜ", "Tek akış, tam kontrol.", t["solution"], f"{t['solution']}", 4.8),
            SceneSpec(5, "AKSİYON", t["cta"], "Kurumsal süreçlerinizi bugün hızlandırın.", f"{t['cta']}. Kurumsal süreçlerinizi bugün hızlandırın.", 4.4),
        ]

    def _platform_copy(self, t: dict[str, Any], hook: str) -> dict[str, PlatformCopy]:
        cta = t["cta"]
        tags = list(t["hashtags"])
        topic = t["topic"]
        ig_caption = f"{hook}\n\n{t['problem']}\n{t['solution']}\n\nSonuç: {t['metric']} ({t['roi']}).\n{cta}"
        tt_caption = _clean(f"{hook} {t['metric']}! {cta}")[:145]
        yt_title = _clean(f"{topic} | Velrix AI")[:85]
        li_caption = (
            f"{hook}\n\n"
            f"Darboğaz: {t['problem']}\n"
            f"Çözüm: {t['solution']}\n\n"
            f"Ölçülen Etki: {t['metric']} — {t['roi']}.\n\n"
            f"{cta}"
        )
        x_text = _clean(f"{hook} {t['metric']} ({t['roi']}). {cta}")[:245]
        return {
            "instagram": PlatformCopy(topic, ig_caption, tags[:8], t.get("question", "Sizde bu süreç kaç saat sürüyor?")),
            "tiktok": PlatformCopy(topic[:95], tt_caption, tags[:5]),
            "youtube": PlatformCopy(yt_title, f"{ig_caption}\n\n{' '.join(tags)} #Shorts", tags[:8]),
            "linkedin": PlatformCopy(topic, li_caption, tags[:5]),
            "x": PlatformCopy(x_text, x_text, tags[:2]),
        }

    def build_package(self, package_id: str | None = None) -> ContentPackage:
        rng = random.Random(self._seed())
        t = _pick_template(self.memory, rng)
        used = self.memory.topic_blacklist(limit=self.cfg.brain.recent_context_limit)
        hook_choices = [h for h in t["hook_pool"] if h.lower() not in used]
        hook = rng.choice(hook_choices or t["hook_pool"])
        scenes = self._scene_plan(t, hook)
        pid = _slug(package_id or f"{datetime.now(TZ_TR).strftime('%Y%m%d_%H%M%S')}_{t['topic']}")
        return ContentPackage(
            package_id=pid,
            created_at=_now(),
            topic=t["topic"],
            pillar=t["pillar"],
            format=t["format"],
            hook=hook,
            problem=t["problem"],
            solution=t["solution"],
            metric=t["metric"],
            roi=t["roi"],
            cta=t["cta"],
            scenes=scenes,
            title=t["topic"],
            narration=" ".join(s.voiceover for s in scenes),
            platform_texts=self._platform_copy(t, hook),
            hashtags=list(t["hashtags"]),
            metadata={"brand": self.cfg.brand.brand_name, "source": "library", "question": t.get("question", "")},
            file_name=f"{pid}.json",
        )

    def build_with_gemini(self) -> ContentPackage:
        recent = [{"topic": r.get("topic"), "hook": r.get("hook")} for r in self.memory.recent_topics(30)]
        top = self.memory.top_insights(5)
        prompt = (
            "Sen Velrix AI (kurumsal ve sanayi şirketleri için yapay zeka belge, iç arama ve onay otomasyonu platformu) "
            "için ajans seviyesinde Türkçe içerik üreten kıdemli bir kreatif direktörsün.\n"
            "Yalnızca geçerli JSON döndür. Anahtarlar:\n"
            "topic, pillar, format, hook, problem, solution, metric, roi, cta, title, narration, scenes, platform_texts, hashtags.\n"
            f"Tekrar edilmeyecek son içerikler: {json.dumps(recent, ensure_ascii=False)}\n"
            f"Yüksek performanslı geçmiş örnekler: {json.dumps(top, ensure_ascii=False)}\n"
            "Kurallar:\n"
            "- scenes 5 öğe olsun; her öğede index (1..5), stage (KANCA/DARBOĞAZ/ETKİ/VELRİX ÇÖZÜMÜ/AKSİYON), "
            "headline (kısa vurucu Türkçe), subtext (1 kısa cümle), voiceover (doğal Türkçe konuşma), seconds (4.2..5.5).\n"
            "- Toplam sahne süresi 22-28 saniye olsun.\n"
            "- platform_texts içinde instagram, tiktok, youtube, linkedin, x olsun (her birinde title, caption, hashtags, first_comment).\n"
            "- X caption en fazla 240 karakter olsun. İngilizce geliştirici notu veya klişe çeviri cümlesi yazma."
        )
        for _ in range(3):
            parsed = _maybe_gemini_json(prompt, self.cfg.brain.gemini_api_key, self.cfg.brain.gemini_model)
            if not parsed:
                continue
            try:
                _validate_gemini_payload(parsed)
                topic = _clean(parsed["topic"])
                scenes = [
                    SceneSpec(
                        index=int(s["index"]),
                        stage=_clean(s["stage"]).upper()[:22],
                        headline=_clean(s["headline"]),
                        subtext=_clean(s["subtext"]),
                        voiceover=_clean(s["voiceover"]),
                        seconds=max(3.5, min(6.5, float(s["seconds"]))),
                    )
                    for s in parsed["scenes"]
                ]
                pt = {
                    k: PlatformCopy(
                        title=_clean(v["title"]),
                        caption=str(v["caption"]).strip(),
                        hashtags=[_clean(x) for x in (v.get("hashtags") or []) if _clean(x)],
                        first_comment=_clean(v.get("first_comment", "")),
                    )
                    for k, v in parsed["platform_texts"].items()
                }
                pid = _slug(f"{datetime.now(TZ_TR).strftime('%Y%m%d_%H%M%S')}_{topic}")
                return ContentPackage(
                    package_id=pid,
                    created_at=_now(),
                    topic=topic,
                    pillar=_clean(parsed["pillar"]),
                    format=_clean(parsed["format"]),
                    hook=_clean(parsed["hook"]),
                    problem=_clean(parsed["problem"]),
                    solution=_clean(parsed["solution"]),
                    metric=_clean(parsed["metric"]),
                    roi=_clean(parsed["roi"]),
                    cta=_clean(parsed["cta"]),
                    scenes=scenes,
                    title=_clean(parsed["title"]),
                    narration=" ".join(s.voiceover for s in scenes),
                    platform_texts=pt,
                    hashtags=[_clean(x) for x in (parsed.get("hashtags") or []) if _clean(x)],
                    metadata={"brand": self.cfg.brand.brand_name, "source": "gemini"},
                    file_name=f"{pid}.json",
                )
            except Exception as exc:
                prompt += f"\nÖnceki şema hatasını düzelt: {exc}"
        return self.build_package()