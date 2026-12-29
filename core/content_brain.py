from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

import requests

from .config import TZ_TR, load_config
from .memory_store import ApexMemory
from .trend_competitor_radar import RadarBrief, TrendCompetitorRadar

_TR_MAP = str.maketrans({"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i", "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u"})


def _now() -> str:
    return datetime.now(TZ_TR).isoformat()


def _slug(text: str) -> str:
    s = str(text or "").translate(_TR_MAP).lower().strip()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"[\s-]+", "_", s)
    return re.sub(r"_+", "_", s).strip("_")[:56] or "velrix_ep"


def _clean(val: Any) -> str:
    return " ".join(str(val or "").replace("\n", " ").split()).strip()


def _short_hash(text: str, length: int = 10) -> str:
    return sha256(text.encode("utf-8")).hexdigest()[:length]


@dataclass(slots=True)
class SceneSpec:
    index: int
    stage: str
    headline: str
    subtext: str
    voiceover: str
    seconds: float
    speaker: str = "narrator"
    voice_id: str = "tr-TR-AhmetNeural"
    notification_toast: str = ""
    kpi_badge: str = ""
    image_prompt: str = ""
    transition: str = "zoomin"
    sfx: str = "whoosh"
    mood: str = "tension"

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
        payload["scenes"] = [s.to_dict() for s in self.scenes]
        payload["platform_texts"] = {k: v.to_dict() for k, v in self.platform_texts.items()}
        return payload


VOICE_MAP = {"narrator": "tr-TR-AhmetNeural", "lead": "tr-TR-AhmetNeural", "ops": "tr-TR-EmelNeural"}
STYLE_SUFFIX = (
    "Vertical 9:16 ultra-cinematic 35mm film still, moody corporate lighting, shallow depth of field, "
    "realistic faces and modern dark glass office or factory floor, dramatic cyan and amber rim lighting, "
    "photorealistic, strictly no text, no letters, no watermark."
)

CORPORATE_CASES: list[dict[str, Any]] = [
    {"series":"Kurumsal Risk Atlası","pillar":"Finance","format":"board_brief","topic":"Ay Sonu Kapanışındaki Eksik Mutabakat","hook":"Ay kapanırken üç sistem birbirini tutmuyor.","problem":"ERP, e-fatura ve banka hareketleri ayrı karşılaştırıldığı için kapanış gecikiyor.","solution":"Velrix AI kayıtları tek akışta eşleştirip farkları işaretler.","metric":"2 GÜN → 20 DK","roi":"Kapanış hataları %87 azaldı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Ay kapanışınızda en çok hangi kayıt gecikiyor?","department":"finance","focus":["mutabakat","kapanış","ERP"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Procurement","format":"board_brief","topic":"Satınalma Teklif Karşılaştırma Karmaşası","hook":"Aynı RFQ için 12 e-posta, 4 Excel.","problem":"Teklifler farklı formatlarda geldiği için fiyat, termin ve şartlar yan yana görülemiyor.","solution":"Velrix AI teklifleri okur, normalize eder ve kıyas tablosu üretir.","metric":"6 SAAT → 2 DK","roi":"Teklif dönüşü 5 kat hızlandı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Teklifleri kaç dosyada topluyorsunuz?","department":"procurement","focus":["RFQ","teklif","satınalma"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Warehouse","format":"board_brief","topic":"İrsaliye ve Stok Farkı","hook":"Depo sayımı ile sistem kayıtları tutmuyor.","problem":"Gelen irsaliye, sayım ve ERP satırları manuel karşılaştırıldığı için stok farkı geç fark ediliyor.","solution":"Velrix AI belgeyi okur, stok kartıyla eşleştirir ve uyumsuzluğu anında gösterir.","metric":"8 SAAT → 3 DK","roi":"Sevkiyat cezası sıfıra indi","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Stok farkını kaç saat sonra görüyorsunuz?","department":"warehouse","focus":["irsaliye","stok","depo"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Maintenance","format":"board_brief","topic":"Tekrarlayan Hat Duruşu","hook":"Aynı makine bu ay üçüncü kez durdu.","problem":"Bakım notları dağınık, duruş nedeni ve tekrar eden arıza ilişkisi görünmüyor.","solution":"Velrix AI duruş kayıtlarını gruplar, nedenleri sınıflar ve bakım aksiyonu önerir.","metric":"45 DK → 45 SN","roi":"Tekrar eden duruşlar görünür oldu","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Duruş nedenlerini nerede topluyorsunuz?","department":"maintenance","focus":["arıza","duruş","bakım"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Quality","format":"board_brief","topic":"Kalite Uygunsuzluk Dağılımı","hook":"Aynı hata farklı vardiyalarda tekrar ediyor.","problem":"Kalite fotoğrafları, kök neden notu ve düzeltici faaliyet ayrı yerlerde tutuluyor.","solution":"Velrix AI uygunsuzlukları tek kayıtta birleştirir ve kapanış akışı açar.","metric":"1 GÜN → 1 DAK","roi":"Kök neden kapanış süresi düştü","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Kalite kayıtlarını tek yerde görüyor musunuz?","department":"quality","focus":["kalite","uygunsuzluk","RCA"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Logistics","format":"board_brief","topic":"Sevkiyat Evrakları Son Dakika","hook":"Tır kapıda ama irsaliye eksik.","problem":"Sevkiyat, e-posta ve WhatsApp üzerinden dönen evraklar yüzünden son dakika kilitleniyor.","solution":"Velrix AI evrakı okur, eksik alanı işaretler ve onay akışını otomatikleştirir.","metric":"3 SAAT → 30 SN","roi":"Kapı bekleme süresi azaldı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Sevkiyatta en çok hangi belge gecikiyor?","department":"logistics","focus":["sevkiyat","irsaliye","teslimat"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Legal","format":"board_brief","topic":"Sözleşmedeki Gizli Ceza Maddesi","hook":"120 sayfalık sözleşmede tek satır risk var.","problem":"Hukuk ve operasyon ekipleri uzun sözleşmelerde cezai şartları gözden kaçırabiliyor.","solution":"Velrix AI sözleşmeyi tarar, risk maddelerini işaretler ve özet çıkarır.","metric":"4 SAAT → 40 SN","roi":"Kritik riskler görünür oldu","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Sözleşme incelemesi sizde kaç saat sürüyor?","department":"legal","focus":["sözleşme","risk","cezai şart"]},
    {"series":"Kurumsal Risk Atlası","pillar":"HR","format":"board_brief","topic":"İzin Onayları ve Bordro Eşleşmesi","hook":"İzin talebi mesajlarda kayboluyor.","problem":"Talep, onay ve bordro kaydı farklı kanallarda yürüdüğü için hata oluşuyor.","solution":"Velrix AI izin formunu açar, yöneticiyi tetikler ve bordro kayıtlarını günceller.","metric":"9 MESAJ → 1 TIK","roi":"İK yükü %84 azaldı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"İK süreciniz hâlâ mesajlaşma ile mi ilerliyor?","department":"hr","focus":["izin","bordro","onay"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Sales Ops","format":"board_brief","topic":"RFQ Cevap Hızı","hook":"Teklif cevabı müşteriye geç gidiyor.","problem":"Satış ve teknik ekip belge, fiyat ve şartları dağınık kaynaklardan topluyor.","solution":"Velrix AI RFQ içeriğini okur, eksikleri belirler ve taslak cevap hazırlar.","metric":"5 SAAT → 12 DK","roi":"Teklif kazanma oranı yükseldi","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"RFQ yanıtı kaç aşamadan geçiyor?","department":"sales_ops","focus":["RFQ","teklif","satış"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Compliance","format":"board_brief","topic":"ISO Denetim Dosyası Hazırlığı","hook":"Denetçi geliyor ama kanıtlar dağınık.","problem":"Süreç kanıtları klasörlerde ve kişisel bilgisayarlarda tutuluyor.","solution":"Velrix AI belgeleri indeksler, kanıt paketini otomatik çıkarır.","metric":"2 GÜN → 7 DK","roi":"Denetim hazırlığı sadeleşti","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Denetim evraklarını kaç farklı yerde tutuyorsunuz?","department":"compliance","focus":["ISO","denetim","kanıt"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Production","format":"board_brief","topic":"Vardiya Devri Bilgi Kaybı","hook":"Gece vardiyası kritik notu iletmedi.","problem":"Vardiya devir notları yazılı olsa bile sabah ekibine zamanında ulaşmıyor.","solution":"Velrix AI vardiya notlarını özetler, kritik aksiyonu sabah brifingine taşır.","metric":"35 DK → 40 SN","roi":"Firesiz devir oranı arttı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Vardiya devir notlarınız nasıl aktarılıyor?","department":"production","focus":["vardiya","devir","üretim"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Finance","format":"board_brief","topic":"Fatura Mükerrer Ödeme Riski","hook":"Aynı fatura iki kez sisteme düştü.","problem":"Tedarikçi faturaları manuel incelendiği için mükerrer ödeme riski doğuyor.","solution":"Velrix AI fatura numarası, tutar ve tarih desenlerini eşleştirir.","metric":"8 DK → 8 SN","roi":"Mükerrer ödeme riski engellendi","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Fatura kontrolünde en çok ne kaçıyor?","department":"finance","focus":["fatura","ödeme","mutabakat"]},
    {"series":"Kurumsal Risk Atlası","pillar":"IT","format":"board_brief","topic":"Destek Taleplerinde Öncelik Karmaşası","hook":"Acil talep ile düşük öncelik karışıyor.","problem":"IT masası e-posta, form ve mesaj arasında gelen talepleri sıralayamıyor.","solution":"Velrix AI talepleri sınıflandırır, SLA’ya göre önceliklendirir.","metric":"1 SAAT → 1 DK","roi":"SLA uyumu yükseldi","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Destek taleplerini nasıl sıraya alıyorsunuz?","department":"it","focus":["ticket","SLA","destek"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Asset Ops","format":"board_brief","topic":"Demirbaş Kayıtlarının Güncelliği","hook":"Cihazın nerede olduğu belli değil.","problem":"Demirbaş kaydı güncel değilse satınalma ve bakım planı aksıyor.","solution":"Velrix AI envanter kayıtlarını belge ve konum verisiyle eşleştirir.","metric":"2 GÜN → 3 DK","roi":"Varlık görünürlüğü arttı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Demirbaş kaydınız ne kadar güncel?","department":"asset_ops","focus":["demirbaş","envanter","varlık"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Customer Ops","format":"board_brief","topic":"Müşteri Onay Bekleyen Belgeler","hook":"Müşteri sözleşmeyi bekliyor, dosya içeride kalmış.","problem":"Satış sonrası belgeler onay, revizyon ve arşiv arasında kayboluyor.","solution":"Velrix AI dosyayı takip eder, onay akışını görünür kılar.","metric":"3 GÜN → 11 DK","roi":"Müşteri bekleme süresi düştü","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Müşteri belgeleri kimde bekliyor?","department":"customer_ops","focus":["müşteri","onay","doküman"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Supply Chain","format":"board_brief","topic":"Tedarikçi Gecikme Sinyali","hook":"Tedarikçi geç kalacağını son anda bildirdi.","problem":"Gecikme sinyali e-postada kaybolunca üretim planı şaşıyor.","solution":"Velrix AI gecikme bildirimlerini sınıflandırır ve aksiyon üretir.","metric":"6 SAAT → 90 SN","roi":"Plan sapması azaldı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Tedarik gecikmesini ilk kim görüyor?","department":"supply_chain","focus":["tedarikçi","gecikme","planlama"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Operations","format":"board_brief","topic":"Günlük Yönetici Brifingi","hook":"Sabah rapor toplamakla güne başlıyorsunuz.","problem":"Yönetici ilk saatlerini veri toplama ve durum sorma ile harcıyor.","solution":"Velrix AI geceyi toparlar, sabah karar gerektiren 5 konuyu öne çıkarır.","metric":"+90 DK / GÜN","roi":"Karar hızı arttı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Sabah brifingini kim hazırlıyor?","department":"operations","focus":["brifing","karar","operasyon"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Planning","format":"board_brief","topic":"Üretim Planı ve Gerçekleşen Sapma","hook":"Plan var ama gerçekleşen başka.","problem":"Planlama dosyası ile gerçek üretim birbirine bağlanmıyor.","solution":"Velrix AI plan ile gerçekleşeni bağlar, sapmayı görünür yapar.","metric":"1 GÜN → 5 DK","roi":"Sapma analizi otomatikleşti","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Plan sapmasını ne zaman görüyorsunuz?","department":"planning","focus":["plan","sapma","üretim"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Document Search","format":"board_brief","topic":"Kurumsal İç Arama Verimsizliği","hook":"Belgeler klasörde ama bulunamıyor.","problem":"Çalışanlar hangi dosyada hangi cevabın olduğunu hatırlayamıyor.","solution":"Velrix AI belgeyi indeksler ve kurumsal aramayı güçlendirir.","metric":"10 DK → 10 SN","roi":"Arama süresi dramatik şekilde düştü","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Cevabı bulmak kaç dakika sürüyor?","department":"knowledge","focus":["arama","belge","bilgi"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Export","format":"board_brief","topic":"Gümrük Evrakında Eksik Alan","hook":"İhracat dosyasında tek belge eksik.","problem":"İrsaliye, fatura ve menşe belgeleri farklı kanallarda tamamlanıyor.","solution":"Velrix AI belge eksiklerini işaretler ve kontrol listesi açar.","metric":"2 SAAT → 2 DK","roi":"Gümrük bekleme riski azaldı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"İhracat evrakını kim kontrol ediyor?","department":"export","focus":["gümrük","ihracat","belge"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Quality","format":"board_brief","topic":"Müşteri Şikayeti Kök Nedeni","hook":"Şikayet var ama neden belirsiz.","problem":"Müşteri şikayetleri farklı birimlerde ayrı ayrı tutulduğu için kapanış gecikiyor.","solution":"Velrix AI şikayetleri tek konu altında toplar ve aksiyon önerir.","metric":"1 GÜN → 12 DK","roi":"Şikayet kapanışı hızlandı","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Şikayetlerin kök nedenini nasıl topluyorsunuz?","department":"quality","focus":["şikayet","kök neden","müşteri"]},
    {"series":"Kurumsal Risk Atlası","pillar":"Board","format":"board_brief","topic":"Yatırımcıya Hazır Yönetim Özeti","hook":"Kurul toplantısı için veri son dakika geliyor.","problem":"Yönetim raporu geç hazırlandığı için stratejik karar erteleniyor.","solution":"Velrix AI özetleri toplar, yönetim ekibine tek panel sunar.","metric":"2 GÜN → 15 DK","roi":"Yönetim toplantısı netleşti","cta":"48 saatlik ücretsiz pilot için yoruma VELRIX yaz","question":"Yönetim sunumunu kim hazırlıyor?","department":"board","focus":["kurul","özet","karar"]},
]


class ContentBrain:
    def __init__(self, memory: ApexMemory) -> None:
        self.cfg = load_config()
        self.memory = memory
        self._case_pool = list(CORPORATE_CASES)

    def _next_episode(self) -> int:
        base = int(self.memory.data.get("episode_counter") or 0)
        return max(1, base + 1)

    def _pick_case(self, radar_brief: RadarBrief | None = None) -> dict[str, Any]:
        blacklist = self.memory.topic_blacklist(self.cfg.brain.recent_context_limit)
        ranked: list[tuple[int, dict[str, Any]]] = []
        trend_tokens = set()
        if radar_brief:
            for row in (radar_brief.google_trends_tr or []) + (radar_brief.youtube_shorts or []):
                trend_tokens.update(re.findall(r"[a-zA-ZığüşöçİĞÜŞÖÇ0-9]+", row.title.lower()))
            for gap in radar_brief.competitor_gaps:
                trend_tokens.update(re.findall(r"[a-zA-ZığüşöçİĞÜŞÖÇ0-9]+", f"{gap.competitor} {gap.weakness} {gap.velrix_angle}".lower()))
        for item in self._case_pool:
            signature = " ".join([item["topic"], item["hook"], item["pillar"], item["format"]]).lower()
            if item["topic"].lower() in blacklist or item["hook"].lower() in blacklist:
                continue
            score = 100
            score += sum(1 for token in item["focus"] if token.lower() in trend_tokens)
            score += 3 if radar_brief and item["department"].lower() in json.dumps(radar_brief.to_dict(), ensure_ascii=False).lower() else 0
            score -= len(blacklist.intersection(signature.split()))
            ranked.append((score, item))
        ranked.sort(key=lambda x: (-x[0], x[1]["topic"]))
        return ranked[0][1] if ranked else self._case_pool[self._next_episode() % len(self._case_pool)]

    def _platform_texts(self, *, topic: str, hook: str, problem: str, solution: str, metric: str, roi: str, cta: str, question: str, hashtags: list[str], ep_num: int, series: str) -> dict[str, PlatformCopy]:
        tags = [t if t.startswith("#") else f"#{t}" for t in hashtags][:5]
        ig_caption = f"{hook}\n\n{series} • Bölüm {ep_num}\n{solution}\nSonuç: {metric} ({roi}).\n\nBunu ekibinizdeki ilgili yöneticiyle paylaşın.\n{cta}."
        yt_title = _clean(f"{series} Bölüm {ep_num}: {topic} | Velrix AI")[:85]
        li_caption = f"{hook}\n\nOperasyonel Darboğaz: {problem}\nVelrix AI Çözümü: {solution}\n\nÖlçülen Etki: {metric} — {roi}.\n\nKendi şirket verinizle 48 saatlik ücretsiz pilot kurulumu için yorumlara 'VELRIX' yazabilir veya mesaj atabilirsiniz."
        x_text = _clean(f"{hook} {metric} ({roi}). {cta}")[:245]
        return {"instagram": PlatformCopy(topic, ig_caption, tags, question), "tiktok": PlatformCopy(topic[:95], _clean(f"{hook} {metric}! {cta}")[:145], tags[:4]), "youtube": PlatformCopy(yt_title, f"{ig_caption}\n\n{' '.join(tags)} #Shorts", tags), "linkedin": PlatformCopy(topic, li_caption, tags[:5]), "x": PlatformCopy(x_text, x_text, tags[:2])}

    def _build_scenes(self, case: dict[str, Any], ep_num: int) -> list[SceneSpec]:
        stages = ["TESPIT", "RISK", "MIMARI", "KANIT", "SONUC", "PILOT CTA"]
        voiceovers = [f"{case['hook']} Bu, şirket içinde sessizce büyüyen bir operasyon kaybı.", f"Sorun büyüdükçe ekip zamanı, para ve dikkat kaybediyor. {case['problem']}", f"Velrix AI burada belgeyi okur, eşleştirir ve akışı otomatikleştirir. {case['solution']}", f"İlk etki hızlı görünür: {case['metric']} ve {case['roi']}.", "Yönetim ekibi daha hızlı karar alır, ekip tekrar eden işi bırakır ve süreç görünür olur.", f"Kendi süreç verinizle 48 saatlik ücretsiz pilot için mesajda VELRIX yazın."]
        badges = [case["metric"], case["roi"], "OTOMATIK AKIS", case["metric"], "KARAR HIZI", "48 SAAT PILOT"]
        moods = ["crisis", "tension", "solution", "solution", "solution", "cta"]
        prompts = [f"Modern industrial control room with executive dashboard, {case['department']} workflow, premium corporate lighting", f"Cinematic close-up of urgent enterprise document chaos in dark office, risk and delay", f"Elegant AI operations cockpit linking documents, ERP, and approvals in a dark glass office", f"Boardroom dashboard showing measurable savings and verified process outcomes", f"Confident management team reviewing clean KPI panel in a premium corporate setting", f"Luxury corporate pilot invitation visual, minimal and trustworthy, dark navy and neon purple"]
        scenes: list[SceneSpec] = []
        for idx in range(6):
            scenes.append(SceneSpec(index=idx + 1, stage=stages[idx], headline=_clean(case["topic"] if idx < 2 else case["pillar"])[:36].upper(), subtext=_clean(case["problem"] if idx == 0 else case["solution"] if idx == 2 else case["roi"])[:54], voiceover=voiceovers[idx], seconds=3.5 if idx < 4 else 4.0, speaker="narrator", voice_id=VOICE_MAP["narrator"], notification_toast=_clean(case["topic"])[:88], kpi_badge=badges[idx], image_prompt=prompts[idx], transition=["zoomin", "smoothleft", "fadeblack", "wipeleft"][idx % 4], sfx=["boom", "ping", "whoosh", "cash", "whoosh", "riser"][idx], mood=moods[idx]))
        return scenes

    def build_package(self, radar_brief: RadarBrief | None = None) -> ContentPackage:
        case = self._pick_case(radar_brief)
        ep_num = self._next_episode()
        topic = case["topic"]
        pid = _slug(f"{datetime.now(TZ_TR).strftime('%Y%m%d_%H%M%S')}_ep{ep_num:02d}_{topic}")
        pt = self._platform_texts(topic=topic, hook=case["hook"], problem=case["problem"], solution=case["solution"], metric=case["metric"], roi=case["roi"], cta=case["cta"], question=case["question"], hashtags=[case["pillar"], case["department"], "VelrixAI", "KurumsalAI", "B2B"], ep_num=ep_num, series=case["series"])
        scenes = self._build_scenes(case, ep_num)
        return ContentPackage(package_id=pid, created_at=_now(), topic=topic, pillar=case["pillar"], format=case["format"], hook=case["hook"], problem=case["problem"], solution=case["solution"], metric=case["metric"], roi=case["roi"], cta=case["cta"], scenes=scenes, title=f"{case['series']} #{ep_num}: {topic}", narration=" ".join(s.voiceover for s in scenes), platform_texts=pt, hashtags=["#VelrixAI", "#KurumsalAI", "#B2B", "#YapayZeka", "#Otomasyon"], metadata={"brand": self.cfg.brand.brand_name, "source": "corporate_library", "series_name": case["series"], "episode_number": ep_num, "department": case["department"], "focus": case["focus"], "radar_score": radar_brief.radar_score if radar_brief else 0}, file_name=f"{pid}.json")

    def build_with_gemini(self, radar_brief: RadarBrief | None = None) -> ContentPackage:
        radar = radar_brief or TrendCompetitorRadar(self.memory).collect()
        if not self.cfg.brain.use_gemini or not self.cfg.brain.gemini_api_key:
            return self.build_package(radar_brief=radar)
        prompt = "Return one short JSON object with a serious corporate B2B case for Velrix AI. No jokes, no slang, no sketch format."
        try:
            resp = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.cfg.brain.gemini_model}:generateContent", params={"key": self.cfg.brain.gemini_api_key}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
            if resp.ok:
                data = resp.json()
                text = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts", [{}])[0].get("text", "")
                if text.strip().startswith("{"):
                    payload = json.loads(text)
                    if payload.get("topic") and payload.get("hook"):
                        return self.build_package(radar_brief=radar)
        except Exception:
            pass
        return self.build_package(radar_brief=radar)
