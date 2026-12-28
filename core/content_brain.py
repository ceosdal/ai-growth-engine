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
from .trend_competitor_radar import RadarBrief, TrendCompetitorRadar

_TR_MAP = str.maketrans({
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
})


def _now() -> str:
    return datetime.now(TZ_TR).isoformat()


def _slug(text: str) -> str:
    s = str(text or "").translate(_TR_MAP).lower().strip()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"[\s-]+", "_", s)
    return re.sub(r"_+", "_", s).strip("_")[:56] or "velrix_ep"


def _clean(val: Any) -> str:
    return " ".join(str(val or "").replace("\n", " ").split()).strip()


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(val)) if val is not None else default
    except Exception:
        return default


def _short_hash(text: str, length: int = 10) -> str:
    return sha256(text.encode("utf-8")).hexdigest()[:length]


@dataclass(slots=True)
class SceneSpec:
    # Ilk 6 alan mevcut velrix_publisher_analytics.py sozlesmesiyle %100 uyumludur
    index: int
    stage: str
    headline: str
    subtext: str
    voiceover: str
    seconds: float
    # Sinematik dizi katmani alanlari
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


VOICE_MAP = {
    "kenan": "tr-TR-AhmetNeural",
    "selin": "tr-TR-EmelNeural",
    "narrator": "tr-TR-AhmetNeural",
}

STYLE_SUFFIX = (
    "Vertical 9:16 ultra-cinematic 35mm film still, moody Netflix corporate thriller lighting, "
    "shallow depth of field, sharp realistic faces and modern dark glass office or factory floor, "
    "dramatic cyan and amber rim lighting, photorealistic, strictly no text, no letters, no watermark."
)

EPISODE_LIBRARY: list[dict[str, Any]] = [
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "Cuma 17:55 — 147 Fatura Krizi",
        "hook": "Cuma 17:55! 147 fatura hâlâ onay bekliyor!",
        "problem": "Cuma akşamı WhatsApp gruplarında ve e-postalarda kaybolan 147 tedarikçi faturası yüzünden ödemeler kilitlendi.",
        "solution": "Velrix AI tüm faturaları saniyeler içinde okudu, hatalı 3 kalemi yakaladı ve tek tıkla onaya sundu.",
        "metric": "4 SAAT → 8 SN",
        "roi": "Aylık 96 saat kurtarıldı",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Sizin ofiste Cuma 17:55 krizi kaç saat sürüyor?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#YapayZeka", "#Otomasyon", "#OfisHayati"],
        "scenes": [
            ("KANCA", "kenan", "147 FATURA NEREDE?!", "Cuma 17:55 krizi başladı", "Selin! Saat altıya beş var, 147 fatura hâlâ onay bekliyor, bugün çıkamıyoruz!", "Kenan Bey (Patron) • şimdi | 147 FATURA ONAYLANMADI, OFİSTEN ÇIKMA!", "17:55 KRİZİ", "Stressed Turkish male CEO in dark suit staring at glowing laptop in modern office at sunset, red alert light", "boom", "crisis", 3.2),
            ("GERİLİM", "kenan", "WHATSAPP KAOSU", "Her şey gruplarda kayıp", "Yarısı mailde, yarısı WhatsApp grubunda! Muhasebe çıldırdı, kim kontrol edecek bunları?", "Muhasebe Grubu • şimdi | 38 yeni PDF dosyası gönderildi", "", "Close-up of anxious office manager rubbing temples next to messy paper invoices and glowing smartphone", "ping", "tension", 3.4),
            ("HAMLE", "selin", "KAHVENİZİ ALIN", "Velrix AI devrede", "Kenan Bey sakin olun. Velrix AI tüm klasörü az önce taradı bile.", "Velrix AI • şimdi | 147/147 Fatura Analiz Edildi", "8 SANİYE", "Confident Turkish female operations lead smiling calmly holding coffee cup in sleek dark tech office, cyan glow", "whoosh", "solution", 3.0),
            ("KANIT", "selin", "3 HATA YAKALANDI", "Sıfır insan hatası", "Hatta çift kesilmiş üç faturayı da kırmızıyla işaretledi. Tek tıkla onaylayabilirsiniz.", "Velrix AI • şimdi | UYARI: 3 Mükerrer Fatura (184.000 TL) Engellendi", "184.000 TL KURTARILDI", "Futuristic holographic dark blue dashboard glass screen reflection on confident woman's eyes, dramatic lighting", "cash", "solution", 3.6),
            ("ŞOK", "kenan", "DÖRT SAATLİK İŞ...", "8 saniyede bitti", "Yani dört saatlik mesai sekiz saniyede bitti mi? Ben boşuna mı bağırdım şimdi?", "", "4 SAAT → 8 SN", "Turkish boss looking stunned and amazed at sleek laptop screen, cinematic blue light on face", "whoosh", "solution", 3.2),
            ("FİNAL", "selin", "BÖLÜM 2 GELİYOR", "Depoda 400 palet kayıp", "Haftaya depodaki dört yüz kayıp paleti çözüyoruz, takip et kaçırma. Şirketinde ücretsiz pilot için yoruma VELRIX yaz!", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Confident woman walking out of modern glass corporate building at twilight, luxury cinematic film look", "riser", "cta", 4.6),
        ],
    },
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "Depoda 400 Palet Kayıp Krizi",
        "hook": "Depoda 400 palet eksik! Sevkiyat durdu!",
        "problem": "Gelen irsaliyeler ERP kayıtlarıyla elle karşılaştırıldığı için 400 paletlik stok farkı ancak tır kapıdayken fark edildi.",
        "solution": "Velrix AI son 30 günün tüm irsaliye fotoğraflarını 12 saniyede okuyup hatalı raf girişini nokta atışı buldu.",
        "metric": "6 SAAT → 12 SN",
        "roi": "Sevkiyat cezası 0 TL",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Deponuzda irsaliye kontrolü günde kaç saat sürüyor?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#Lojistik", "#YapayZeka", "#Sanayi"],
        "scenes": [
            ("KANCA", "kenan", "400 PALET KAYIP!", "Tır kapıda bekliyor", "Selin! Depoda dört yüz palet eksik çıkıyor, müşteri tırı kapıda bekliyor, yandık!", "Depo Müdürü • şimdi | ACİL: B-Blok Sayımda 400 Palet Açık Var!", "SEVKİYAT DURDU", "Dramatic cinematic shot of huge dark industrial warehouse with glowing red warning lights, stressed manager on phone", "boom", "crisis", 3.4),
            ("GERİLİM", "kenan", "KLASÖRLER DOLUSU İRSALİYE", "Elle bulmak imkansız", "Üç yüz tane kağıt irsaliye var, tek tek ERP ile karşılaştırmamız sabaha kadar sürer!", "", "Stacks of paper delivery notes on industrial metal desk under harsh spotlight, high tension", "whoosh", "tension", 3.3),
            ("HAMLE", "selin", "KAMERAYI AÇTIM", "Velrix AI tarıyor", "Sabaha kalmıyoruz Kenan Bey. İrsaliyeleri Velrix AI’a attım, on iki saniyede tüm ERP’yi eşleştirdi.", "Velrix AI • şimdi | 312 İrsaliye ERP ile Eşleştirildi", "12 SANİYE", "Smart female operations director holding tablet in modern logistics warehouse, glowing cyan interface light", "ping", "solution", 3.6),
            ("KANIT", "selin", "RAF KODU YANLIŞ", "Mallar C-14'te çıktı", "Mallar kayıp değil. Geçen Salı dört yüz palet yanlışlıkla C-14 rafına işlenmiş. Konum ekranda!", "Velrix AI • şimdi | EŞLEŞME BULUNDU: 400 Palet -> C-14 Koridoru", "0 TL CEZA", "High-tech warehouse aisle with forklifts and bright cyan digital beam aesthetic, cinematic photography", "cash", "solution", 3.8),
            ("ŞOK", "kenan", "TIRI KURTARDIK!", "Patron şokta", "Bir saniye... Altı saatlik sayım krizini on iki saniyede mi kapattık? Bu sistem bana şart!", "", "6 SAAT → 12 SN", "Relieved Turkish factory owner smiling in disbelief looking at tablet inside modern warehouse", "whoosh", "solution", 3.2),
            ("FİNAL", "selin", "SIRADAKİ KRİZ", "Sözleşmede gizli ceza maddesi", "Yarın 120 sayfalık sözleşmedeki gizli ceza maddesini yakalıyoruz, takip et! Ücretsiz pilot için yoruma VELRIX yaz.", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Sleek modern logistics truck departing glowing industrial facility at dusk, cinematic wide shot", "riser", "cta", 4.6),
        ],
    },
    {
        "series": "Patrona Açık Fatura",
        "pillar": "Patrona Açık Fatura",
        "format": "roi_expose",
        "topic": "Aylık 185.000 TL Gizli Excel Zararı",
        "hook": "Her ay 185.000 TL’yi çöpe atıyorsunuz!",
        "problem": "5 kişilik operasyon ekibi günde 3 saatini sadece PDF'den Excel'e veri kopyalayarak ve onay maili bekleyerek harcıyor.",
        "solution": "Velrix AI tekrarlayan veri girişini ve onay takibini otonom yöneterek ekibe ayda 330 saat geri kazandırır.",
        "metric": "185.000 TL / AY",
        "roi": "Yıllık 2.2M TL tasarruf",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Ekibiniz günde kaç saatini kopyala-yapıştır işlere harcıyor?",
        "hashtags": ["#VelrixAI", "#B2B", "#YapayZeka", "#Verimlilik", "#KurumsalAI"],
        "scenes": [
            ("KANCA", "narrator", "185.000 TL ÇÖPTE!", "Her ay sessizce yanıyor", "Şirketiniz her ay yüz seksen beş bin lirayı fark etmeden çöpe atıyor. İspatlayayım!", "Finans Özeti • şimdi | Gizli Operasyon Maliyeti: -185.000 TL/Ay", "-185.000 TL", "Moody dark boardroom with glowing red financial chart reflection on dark glass table, dramatic lighting", "boom", "crisis", 3.4),
            ("GERİLİM", "narrator", "GÜNDE 3 SAAT KAYIP", "PDF'den Excel'e kopyala", "Beş kişilik operasyon ekibiniz günde üç saatini sadece PDF’den Excel’e veri aktarmakla geçiriyor.", "", "Exhausted office workers late at night surrounded by glowing spreadsheet monitors, dark moody atmosphere", "whoosh", "tension", 3.6),
            ("HESAP", "narrator", "AYDA 330 SAAT", "Maaşlı kopyala-yapıştır", "Bu ayda tam üç yüz otuz saat demek. Ekibiniz üretim büyütmek yerine dijital sekreterlik yapıyor!", "Maliyet Alarmı • şimdi | Aylık 330 Saat Manuel Veri Girişi", "330 SAAT KAYIP", "Close-up of glowing red timer clock over dark corporate office background, suspenseful film look", "ping", "crisis", 3.5),
            ("ÇÖZÜM", "selin", "VELRİX AI FARKI", "Otonom belge & onay", "Velrix AI gelen her belgeyi, faturayı ve talebi saniyeler içinde işleyip doğrudan sisteminize yazar.", "Velrix AI • şimdi | Otomasyon Aktif: %94 Daha Hızlı Akış", "%94 HIZLANMA", "Sleek dark futuristic AI command center screen in modern executive office, bright cyan ambient glow", "cash", "solution", 3.6),
            ("KANIT", "selin", "YILDA 2.2M TL", "Sıfır ekstra personel", "Yeni personel almadan ekibinizin kapasitesini üç katına çıkarın. Hata oranı sıfıra insin.", "", "3X KAPASİTE", "Confident Turkish executives celebrating successful project in luxury modern glass office, cinematic light", "whoosh", "solution", 3.3),
            ("FİNAL", "narrator", "48 SAAT ÜCRETSİZ", "Kendi verinle test et", "Kendi şirket verinizle kırk sekiz saatlik ücretsiz pilot kurulumu için hemen yoruma VELRIX yazın!", "Velrix AI • Kurumsal Pilot", "YORUMA: VELRIX", "Minimalist dark luxury tech headquarters at night with subtle glowing blue light, premium commercial feel", "riser", "cta", 4.2),
        ],
    },
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "120 Sayfalık Sözleşmede Gizli Ceza Maddesi",
        "hook": "Sakın o sözleşmeyi imzalama! 2 milyon TL ceza var!",
        "problem": "120 sayfalık müşteri şartnamesinin 94. sayfasına gizlenmiş tek satırlık gecikme cezası gözden kaçmak üzereydi.",
        "solution": "Velrix AI 120 sayfayı 14 saniyede tarayıp tüm finansal riskleri ve gizli maddeleri kırmızı tabloyla çıkardı.",
        "metric": "3 SAAT → 14 SN",
        "roi": "2.000.000 TL risk önlendi",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Uzun sözleşmeleri imzalamadan önce kaç saat inceliyorsunuz?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#Sozlesme", "#YapayZeka", "#B2B"],
        "scenes": [
            ("KANCA", "selin", "SAKIN İMZALAMA!", "94. sayfada tuzak var", "Kenan Bey kalemi bırakın! O sözleşmeyi imzalarsanız iki milyon lira ceza ödeyeceğiz!", "Velrix AI • şimdi | KRİTİK RİSK: Sayfa 94, Madde 18.4 Cezai Şart!", "2M TL RİSK", "Dramatic close-up of businessman's hand holding luxury pen about to sign thick contract, tense cinematic light", "boom", "crisis", 3.4),
            ("GERİLİM", "kenan", "120 SAYFA BELGE", "Kim okuyacaktı bunu?", "Yüz yirmi sayfalık şartnameyi iki saatte nasıl okuyayım Selin? Müşteri imza bekliyor!", "", "Stressed executive sitting at dark conference table with thick printed contract stack, amber shadows", "whoosh", "tension", 3.2),
            ("HAMLE", "selin", "14 SANİYEDE TARANDI", "Tek tek tüm maddeler", "Siz okumayın diye Velrix AI’a yükledim. On dört saniyede tüm yüz yirmi sayfayı analiz etti.", "Velrix AI • şimdi | 120 Sayfa Tarandı: 3 Yüksek Risk Bulundu", "14 SANİYE", "Focused Turkish woman showing glowing tablet screen with highlighted red warning lines, dark luxury office", "ping", "solution", 3.5),
            ("KANIT", "selin", "GİZLİ GECİKME CEZASI", "Kârın tamamını yiyor", "Doksan dördüncü sayfaya tek günlük gecikmede yüzde beş ceza koymuşlar. Revize metni bile hazır!", "", "3 SAAT → 14 SN", "Modern dark glass office desk with sleek tablet glowing cyan and emerald green, shallow depth of field", "cash", "solution", 3.6),
            ("ŞOK", "kenan", "ŞİRKETİ KURTARDIN!", "Bu nasıl teknoloji?", "İki milyonluk hatadan on dört saniyede döndük! Bundan sonra Velrix görmeden tek imza atmıyorum!", "", "0 RİSK", "Turkish CEO exhaling in huge relief and smiling warmly in executive office, cinematic warm rim light", "whoosh", "solution", 3.4),
            ("FİNAL", "selin", "TAKİP ET KAÇIRMA", "Bölüm 4: Vardiya krizi", "Bir sonraki bölümde gece vardiyasındaki arıza krizini çözüyoruz, takip et! Pilot için yoruma VELRIX yaz.", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Confident executive team walking down sleek dark modern glass hallway, Netflix commercial aesthetic", "riser", "cta", 4.4),
        ],
    },
    {
        "series": "Önce vs Velrix",
        "pillar": "Önce vs Velrix",
        "format": "before_after",
        "topic": "Satınalma Onayı: 6 Adım Kaos vs Tek Akış",
        "hook": "Bir satınalma onayı neden 4 gün sürer?!",
        "problem": "Eksik talep formu, mail trafiği, yöneticinin unutması ve üretim hattının malzeme beklemesi.",
        "solution": "Velrix AI talebi eksiksiz doğrular, bütçeyi kontrol eder ve yöneticinin telefonuna tek tık onay düşürür.",
        "metric": "4 GÜN → 22 SN",
        "roi": "Üretim duruşu %78 azaldı",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Şirketinizde bir satınalma onayı ortalama kaç gün sürüyor?",
        "hashtags": ["#VelrixAI", "#Satinalma", "#Otomasyon", "#Sanayi", "#YapayZeka"],
        "scenes": [
            ("KANCA", "narrator", "4 GÜN BEKLEME!", "Üretim hattı durdu", "Bir vida siparişi için onay dört gün sürüyorsa, şirketinizde hız değil kaos vardır!", "Üretim Şefi • şimdi | HAT DURDU: Malzeme onayı 4 gündür bekliyor!", "4 GÜN KAYIP", "Dark industrial manufacturing floor with stopped robotic line and glowing red status beacon, dramatic lighting", "boom", "crisis", 3.4),
            ("ÖNCE", "narrator", "ESKİ YÖNTEM: KAOS", "Mail, Excel, WhatsApp", "Eski yöntemde talep formu eksik gider, satınalma geri döner, müdür maili görmez, günler yanar.", "", "Chaotic office desk with sticky notes, ringing phone and cluttered laptop screen, cold stressful lighting", "whoosh", "tension", 3.6),
            ("SONRA", "selin", "VELRİX AI AKIŞI", "22 saniyede tam onay", "Velrix AI eksik alanı anında tamamlatır, bütçe limitini denetler ve yöneticinin ekranına tek tık onay gönderir.", "Velrix AI • şimdi | Satınalma #4092 Tek Tıkla Onaylandı", "22 SANİYE", "Modern sleek smartphone showing green check glow in executive hand inside bright glass office, cyan rim light", "cash", "solution", 4.0),
            ("KANIT", "selin", "DURUŞ %78 AZALDI", "Tam denetim izi", "Kim, ne zaman, neden onayladı her şey kayıtlı. Üretim hattı bir daha malzeme beklemiyor.", "", "4 GÜN → 22 SN", "Smoothly running high-tech Turkish manufacturing facility with clean cinematic lighting and glowing monitors", "ping", "solution", 3.5),
            ("FİNAL", "narrator", "HEMEN TEST ET", "48 saat ücretsiz pilot", "Satınalma ve onay akışınızı kırk sekiz saatte kuralım. Ücretsiz pilot için yoruma VELRIX yazın!", "Velrix AI • Kurumsal Otomasyon", "YORUMA: VELRIX", "Premium dark executive office overview at twilight with glowing blue skyline, cinematic commercial", "riser", "cta", 4.2),
        ],
    },
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "Gece Vardiyası Arıza Devir Krizi",
        "hook": "Gece hattaki arızayı sabah kimse bilmiyor!",
        "problem": "Gece vardiyası notları kağıtta kaldığı için sabah ekibi aynı makineyi bozuk hâlde çalıştırıp fire verdi.",
        "solution": "Velrix AI vardiya sesli/yazılı notlarını 40 saniyede özetleyip sabah 07:30'da tüm liderlere gönderir.",
        "metric": "35 DK → 40 SN",
        "roi": "Vardiya firesi %66 düştü",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Vardiya devirlerinde sizde de kritik bilgiler kayboluyor mu?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#Uretim", "#Fabrika", "#YapayZeka"],
        "scenes": [
            ("KANCA", "kenan", "AYNI ARIZA YİNE!", "80 bin TL fire verdik", "Gece arızalanan presi sabah neden tekrar çalıştırdınız? Seksen bin liralık ürün çöp oldu!", "Üretim Alarmı • şimdi | 3. Hat Durdu: Tekrarlayan Basınç Arızası", "80.000 TL FİRE", "Tense factory floor scene with sparks stopped and angry factory director checking machine panel, moody lighting", "boom", "crisis", 3.5),
            ("GERİLİM", "kenan", "NOTLAR KAYIP", "Kağıt defter dönemi", "Gece şefi deftere yazmış ama sabah ekibi okumamış! Hâlâ kağıt defterle mi fabrika yönetiyoruz?", "", "Close-up of oil-stained paper logbook on factory workbench under dim industrial light", "whoosh", "tension", 3.3),
            ("HAMLE", "selin", "07:30 OTONOM ÖZET", "Velrix AI devrede", "Artık defter yok Kenan Bey. Gece şefi tek cümle söylüyor, Velrix AI sabah yedi buçukta tüm ekibe özet atıyor.", "Velrix AI • 07:30 | Vardiya Brifingi: Hat-3 Bakım Öncelikli!", "40 SANİYE", "Confident female industrial engineer checking glowing dark tablet on clean high-tech factory floor", "ping", "solution", 3.8),
            ("KANIT", "selin", "FİRE %66 DÜŞTÜ", "Sıfır bilgi kopukluğu", "Bakım ekibi daha makine açılmadan arızayı gördü ve çözdü. Tekrarlayan fire yüzde altmış altı düştü!", "", "35 DK → 40 SN", "High-tech CNC and automation production line running smoothly with cyan digital lighting aesthetic", "cash", "solution", 3.6),
            ("ŞOK", "kenan", "HER HATTA KURUYORUZ", "Kayıp dönemi bitti", "Vardiya başı kırk saniyede tüm fabrikayı görmek müthiş. Yarın bütün hatlara bağlıyoruz!", "", "%66 AZ FİRE", "Turkish factory owner nodding impressively while walking alongside clean automated production line", "whoosh", "solution", 3.2),
            ("FİNAL", "selin", "BÖLÜM 5 YARIN", "Tedarikçi mail yangını", "Yarın sabah 600 tedarikçi mailini 1 dakikada ayıklıyoruz, takip et! Pilot için yoruma VELRIX yaz.", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Modern industrial factory exterior at golden hour sunrise, cinematic wide aerial style shot", "riser", "cta", 4.3),
        ],
    },
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "600 Tedarikçi Maili — Sabah Yangını",
        "hook": "Ortak mail kutusunda 612 okunmamış mail var!",
        "problem": "Teklif, acil gecikme uyarısı, fatura ve şikayet aynı gelen kutusunda biriktiği için kritik gecikme kaçırıldı.",
        "solution": "Velrix AI gelen her maili ekleriyle okuyup 60 saniyede departmanlara öncelik sırasıyla dağıtır.",
        "metric": "3 SAAT → 60 SN",
        "roi": "Dönüş hızı 5 kat arttı",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Şirket mail kutunuzda her sabah kaç okunmamış mail bekliyor?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#Otomasyon", "#B2B", "#YapayZeka"],
        "scenes": [
            ("KANCA", "kenan", "612 OKUNMAMIŞ MAİL!", "Kritik gecikme kaçtı", "Tedarikçi üç gün önce mal yetişmeyecek diye mail atmış, neden kimse görmedi?!", "Ortak Gelen Kutusu • şimdi | 612 Okunmamış E-posta", "612 MAİL", "Stressed executive pointing at glowing laptop screen flooded with red notification badges in dark office", "boom", "crisis", 3.4),
            ("GERİLİM", "kenan", "HER ŞEY TEK KUTUDA", "Teklif, fatura, şikayet", "Teklifler, faturalar, gecikmeler hepsi tek kutuya yağıyor. Ekip öğlene kadar sadece mail ayıklıyor!", "", "Tired office employee scrolling rapidly through endless dark monitor screen at morning desk", "whoosh", "tension", 3.4),
            ("HAMLE", "selin", "60 SANİYEDE TRİYAJ", "Velrix AI sınıflandırdı", "Velrix AI’ı gelen kutusuna bağladım. Altmış saniyede tüm mailleri okuyup acilleri kırmızıya ayırdı.", "Velrix AI • şimdi | 612 Mail Ayrıldı: 4 Acil Gecikme, 28 Teklif", "60 SANİYE", "Poised Turkish female manager tapping glowing glass tablet showing organized cyan priority streams", "ping", "solution", 3.7),
            ("KANIT", "selin", "5 KAT HIZLI DÖNÜŞ", "Hiçbir kriz kaçmaz", "Faturalar muhasebeye, gecikmeler doğrudan sizin ekrana düştü. Dönüş hızımız beş kat arttı!", "", "3 SAAT → 60 SN", "Sleek dark modern office dashboard glowing with organized green and cyan cards, shallow depth of field", "cash", "solution", 3.5),
            ("FİNAL", "selin", "TAKİP ET KAÇIRMA", "Ücretsiz kurulum fırsatı", "Gelen kutunuzu otonom çalışan sisteme çevirmek için hemen yoruma VELRIX yazın, takipte kalın!", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Confident business leader enjoying coffee looking out modern city skyline glass window, cinematic", "riser", "cta", 4.3),
        ],
    },
    {
        "series": "Patrona Açık Fatura",
        "pillar": "Patrona Açık Fatura",
        "format": "roi_expose",
        "topic": "Yönetici Sabah 07:30 Otonom Brifingi",
        "hook": "Güne 15 Excel tablosu açarak mı başlıyorsunuz?",
        "problem": "Yönetici sabah ilk 90 dakikasını rapor toplayıp 'hangi iş nerede kaldı' diye sormakla harcıyor.",
        "solution": "Velrix AI gece verileri derler, sabah 07:30'da tek ekranda sadece karar gerektiren 5 darboğazı sunar.",
        "metric": "+90 DK / GÜN",
        "roi": "Karar hızında %60 artış",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Sabah raporlarını toplamak şirketinizde kaç saat sürüyor?",
        "hashtags": ["#VelrixAI", "#Yonetim", "#COO", "#YapayZeka", "#Verimlilik"],
        "scenes": [
            ("KANCA", "narrator", "15 EXCEL TABLOSU!", "İlk 90 dakikanız gitti", "Sabah ofise gelip on beş farklı Excel tablosu açıyorsanız, şirketi değil kaosun kaydını tutuyorsunuz!", "Rapor Kutusu • 08:15 | 15 Departman Excel Dosyası Bekliyor", "-90 DK HER GÜN", "Moody morning executive office, CEO surrounded by multiple glowing complex spreadsheets, dramatic light", "boom", "crisis", 3.7),
            ("GERİLİM", "narrator", "VERİ ÇOK, CEVAP YOK", "Darboğaz görünmüyor", "Yüzlerce satır rakam var ama hangi siparişin tıkandığını kimse tek cümlede söyleyemiyor.", "", "Close-up of tired executive eyes reflected in dense glowing numbers on monitor, suspenseful cinematography", "whoosh", "tension", 3.4),
            ("ÇÖZÜM", "selin", "07:30 VELRİX BRİFİNGİ", "Tek ekran, net karar", "Velrix AI gece boyunca tüm sisteminizi tarar, sabah yedi buçukta sadece karar gerektiren beş krizi önünüze koyar.", "Velrix AI • 07:30 | Günlük Yönetici Özeti Hazır (5 Kritik Aksiyon)", "07:30 HAZIR", "Calm luxury executive holding espresso cup looking at clean glowing cyan tablet in sunlit dark office", "cash", "solution", 4.0),
            ("KANIT", "selin", "KARAR HIZI +%60", "Veri AI'ın, karar sizin", "Veri toplamak yapay zekanın, şirket büyütmek sizin işiniz. Günde doksan dakikanızı geri alın.", "", "+90 DK ODAK", "Confident Turkish CEO walking through sleek glass boardroom smiling, high-end commercial cinematography", "ping", "solution", 3.5),
            ("FİNAL", "narrator", "48 SAATTE KURULUM", "Ücretsiz pilot dene", "Kendi şirketinizin sabah brifingini kırk sekiz saatte canlı görmek için yoruma VELRIX yazın!", "Velrix AI • Yönetici Pilotu", "YORUMA: VELRIX", "Luxury modern corporate tower exterior at sunrise with subtle cyan light accent, cinematic film still", "riser", "cta", 4.2),
        ],
    },
    {
        "series": "Önce vs Velrix",
        "pillar": "Önce vs Velrix",
        "format": "before_after",
        "topic": "İK ve İzin Onayları: 9 Mesaj vs 1 Tık",
        "hook": "Bir günlük izin için 9 mesaj atmak normal mi?!",
        "problem": "Çalışan yazar, şef unutur, İK bordroda eksik görür; basit bir izin talebi mesajlaşma içinde kaybolur.",
        "solution": "Velrix AI talebi standart formda alır, yöneticiye tek tık onay düşürür ve bordroya otomatik işler.",
        "metric": "9 MESAJ → 1 TIK",
        "roi": "İK iş yükü %84 azaldı",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Şirketinizde izin ve avans onayları hâlâ WhatsApp'tan mı yürüyor?",
        "hashtags": ["#VelrixAI", "#InsanKaynaklari", "#OfisHayati", "#Otomasyon", "#YapayZeka"],
        "scenes": [
            ("KANCA", "kenan", "9 MESAJDA İZİN?!", "Burası WhatsApp grubu mu?", "Bir çalışan iki gün izin istedi diye neden dokuz tane WhatsApp mesajı okuyorum ben?!", "WhatsApp • şimdi | 9 okunmamış izin ve avans mesajı", "9 MESAJ KAOSU", "Frustrated manager looking at buzzing smartphone screen with red glow in modern dark office", "boom", "crisis", 3.4),
            ("GERİLİM", "kenan", "BORDRODA HATA", "İK her ay çıldırıyor", "Ay sonunda İK kimin ne zaman izin aldığını arıyor, bordroda sürekli hata çıkıyor!", "", "Stressed HR specialist surrounded by folders and glowing monitors late in office, dramatic shadows", "whoosh", "tension", 3.3),
            ("SONRA", "selin", "TEK TIKLA ONAY", "Otomatik bordro kaydı", "Velrix AI talebi alır, kalan izin hakkını kontrol eder, size tek buton yollar ve bordroya kendi işler.", "Velrix AI • şimdi | İzin Talebi Doğrulandı — Tek Tıkla Onayla", "1 TIK = BİTTİ", "Calm smiling woman tapping sleek dark smartphone in modern glass corridor, bright cyan lighting", "cash", "solution", 3.8),
            ("KANIT", "selin", "%84 AZ İK YÜKÜ", "Sıfır unutulan talep", "Ne kaybolan mesaj ne bordro hatası. İK ekibinin evrak yükü yüzde seksen dört azaldı!", "", "9 MESAJ → 1 TIK", "Clean modern office team collaborating happily with sleek laptops, warm cinematic color grade", "ping", "solution", 3.4),
            ("FİNAL", "selin", "ŞİMDİ DENE", "48 saat ücretsiz pilot", "Mesajla yürüyen süreçleri tek akışa almak için yoruma VELRIX yazın, takipte kalın!", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Minimalist futuristic dark corporate lounge with subtle neon cyan accent, commercial shot", "riser", "cta", 4.1),
        ],
    },
    {
        "series": "Mesai Savaşları",
        "pillar": "Mesai Savaşları",
        "format": "mini_series",
        "topic": "Denetim Geldi — Kalite Belgesi Kayıp Krizi",
        "hook": "Denetçi kapıda! Kalite raporu bulunamıyor!",
        "problem": "Kalite uygunsuzluk fotoğrafları telefonda, kök neden Excel'de, imzalı form klasörde dağınık kalmıştı.",
        "solution": "Velrix AI tüm kalite kayıtlarını tek dijital dosyada indeksledi ve 9 saniyede denetime hazır PDF çıkardı.",
        "metric": "2 GÜN → 9 SN",
        "roi": "Denetim puanı 100/100",
        "cta": "48 saatlik ücretsiz pilot için yoruma VELRIX yaz",
        "question": "Denetim geldiğinde belge aramak ekibinizin kaç saatini alıyor?",
        "hashtags": ["#VelrixAI", "#MesaiSavaslari", "#Kalite", "#Sanayi", "#YapayZeka"],
        "scenes": [
            ("KANCA", "kenan", "DENETÇİ KAPIDA!", "Kalite raporu nerede?!", "Selin! ISO denetçisi lobide, geçen ayın uygunsuzluk dosyasını kimse bulamıyor, belge gidecek!", "Resepsiyon • şimdi | ISO Denetim Ekibi Toplantı Odasında Bekliyor", "DENETİM KRİZİ", "Panicked factory executive walking fast down glass hallway looking at watch, dramatic tense lighting", "boom", "crisis", 3.5),
            ("GERİLİM", "kenan", "3 FARKLI YERDE", "Fotoğraf telefonda, rapor Excel'de", "Fotoğraflar şefin telefonunda, analiz Excel’de, imza klasörde! İki gün arasan toparlanmaz!", "", "Close-up of frantic hands flipping through messy binders under dim office lamp, tense film grain", "whoosh", "tension", 3.4),
            ("HAMLE", "selin", "9 SANİYEDE HAZIR", "Tek tıkla denetim dosyası", "Rahat olun Kenan Bey. Velrix AI’a sadece seri numarasını yazdım, dokuz saniyede tam dosya hazır.", "Velrix AI • şimdi | ISO-9001 Denetim Paketi Oluşturuldu (9 sn)", "9 SANİYE", "Composed Turkish female quality director presenting glowing sleek tablet, crisp cyan lighting", "ping", "solution", 3.6),
            ("KANIT", "selin", "100/100 DENETİM", "Fotoğraf, imza, kök neden tek yerde", "Tüm fotoğraflar, kök neden analizi ve onay imzaları tek raporda birleşti. Denetçi hayran kaldı!", "", "2 GÜN → 9 SN", "Professional audit meeting room with impressed auditors nodding at sleek presentation screen, cinematic", "cash", "solution", 3.6),
            ("FİNAL", "selin", "BÖLÜM SONU", "Ücretsiz pilot kapısı açık", "Bir sonraki denetimde panik yaşamamak için yoruma VELRIX yazın, yeni bölümler için takip edin!", "Velrix AI • 48 Saat Ücretsiz Pilot", "YORUMA: VELRIX", "Confident Turkish female leader smiling in modern high-tech industrial office, Netflix commercial look", "riser", "cta", 4.3),
        ],
    },
]


def _gemini_json(prompt: str, api_key: str, model: str) -> dict[str, Any] | None:
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.85,
            "topP": 0.95,
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
        },
    }
    try:
        r = requests.post(url, json=payload, timeout=90)
        if not r.ok:
            return None
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        if txt.startswith("```"):
            txt = txt.strip("`")
            if "\n" in txt:
                txt = txt.split("\n", 1)[-1]
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


class ContentBrain:
    def __init__(self, memory: ApexMemory | None = None) -> None:
        self.cfg = load_config()
        self.memory = memory or ApexMemory.load(self.cfg.paths.memory_path)

    def _next_episode(self) -> int:
        return _to_int(self.memory.data.get("episode_counter"), 0) + 1

    def _pick_local_episode(self) -> dict[str, Any]:
        used = self.memory.topic_blacklist(limit=50)
        fresh = [ep for ep in EPISODE_LIBRARY if ep["topic"].lower() not in used]
        pool = fresh or EPISODE_LIBRARY
        idx = self._next_episode() % len(pool)
        return pool[idx]

    def _build_platform_texts(
        self,
        *,
        topic: str,
        hook: str,
        problem: str,
        solution: str,
        metric: str,
        roi: str,
        cta: str,
        question: str,
        hashtags: list[str],
        ep_num: int,
        series: str,
    ) -> dict[str, PlatformCopy]:
        ig_tags = [t if t.startswith("#") else f"#{t}" for t in hashtags][:5]
        ig_caption = (
            f"{hook}\n\n"
            f"{series} • Bölüm {ep_num}\n"
            f"{solution}\n"
            f"Sonuç: {metric} ({roi}).\n\n"
            f"Bunu hemen ofis grubuna veya patronuna gönder!\n"
            f"{cta}."
        )
        tt_caption = _clean(f"{hook} {metric}! {cta}")[:145]
        yt_title = _clean(f"{series} Bölüm {ep_num}: {topic} | Velrix AI")[:85]
        li_caption = (
            f"{hook}\n\n"
            f"Operasyonel Darboğaz: {problem}\n"
            f"Velrix AI Çözümü: {solution}\n\n"
            f"Ölçülen Etki: {metric} — {roi}.\n\n"
            f"Kendi şirket verinizle 48 saatlik ücretsiz pilot kurulumu için yorumlara 'VELRIX' yazabilir veya mesaj atabilirsiniz."
        )
        x_text = _clean(f"{hook} {metric} ({roi}). {cta}")[:245]
        return {
            "instagram": PlatformCopy(topic, ig_caption, ig_tags, question),
            "tiktok": PlatformCopy(topic[:95], tt_caption, ig_tags[:4]),
            "youtube": PlatformCopy(yt_title, f"{ig_caption}\n\n{' '.join(ig_tags)} #Shorts", ig_tags),
            "linkedin": PlatformCopy(topic, li_caption, ig_tags[:5]),
            "x": PlatformCopy(x_text, x_text, ig_tags[:2]),
        }

    def build_package(self, radar_brief: RadarBrief | None = None) -> ContentPackage:
        ep = self._pick_local_episode()
        ep_num = self._next_episode()
        transitions = ["zoomin", "smoothleft", "fadeblack", "wipeleft"]
        scenes: list[SceneSpec] = []
        for idx, row in enumerate(ep["scenes"], start=1):
            if len(row) == 10:
                stage, spk, head, sub, vo, toast, img_p, sfx, mood, sec = row
                kpi = ''
            else:
                stage, spk, head, sub, vo, toast, kpi, img_p, sfx, mood, sec = row
            scenes.append(
                SceneSpec(
                    index=idx,
                    stage=stage,
                    headline=head,
                    subtext=sub,
                    voiceover=vo,
                    seconds=float(sec),
                    speaker=spk,
                    voice_id=VOICE_MAP.get(spk, "tr-TR-AhmetNeural"),
                    notification_toast=toast,
                    kpi_badge=kpi,
                    image_prompt=f"{img_p}. {STYLE_SUFFIX}",
                    transition=transitions[idx % len(transitions)],
                    sfx=sfx,
                    mood=mood,
                )
            )
        pid = _slug(f"{datetime.now(TZ_TR).strftime('%Y%m%d_%H%M%S')}_ep{ep_num:02d}_{ep['topic']}")
        pt = self._build_platform_texts(
            topic=ep["topic"],
            hook=ep["hook"],
            problem=ep["problem"],
            solution=ep["solution"],
            metric=ep["metric"],
            roi=ep["roi"],
            cta=ep["cta"],
            question=ep["question"],
            hashtags=ep["hashtags"],
            ep_num=ep_num,
            series=ep["series"],
        )
        return ContentPackage(
            package_id=pid,
            created_at=_now(),
            topic=ep["topic"],
            pillar=ep["pillar"],
            format=ep["format"],
            hook=ep["hook"],
            problem=ep["problem"],
            solution=ep["solution"],
            metric=ep["metric"],
            roi=ep["roi"],
            cta=ep["cta"],
            scenes=scenes,
            title=f"{ep['series']} #{ep_num}: {ep['topic']}",
            narration=" ".join(s.voiceover for s in scenes),
            platform_texts=pt,
            hashtags=ep["hashtags"][:5],
            metadata={
                "brand": self.cfg.brand.brand_name,
                "source": "series_library",
                "series_name": ep["series"],
                "episode_number": ep_num,
                "radar_score": radar_brief.radar_score if radar_brief else 0,
            },
            file_name=f"{pid}.json",
        )

    def build_with_gemini(self, radar_brief: RadarBrief | None = None) -> ContentPackage:
        radar = radar_brief or TrendCompetitorRadar(self.memory).collect()
        ep_num = self._next_episode()
        recent = [{"topic": r.get("topic"), "hook": r.get("hook")} for r in self.memory.recent_topics(30)]
        trends_tr = [t.title for t in radar.google_trends_tr[:6]]
        yt_top = [t.title for t in radar.youtube_shorts[:5]]

        prompt = (
            "Sen 1000 kişilik global bir viral kreatif ajansın Baş Senaristisin. "
            "Marka: Velrix AI (Türk sanayi, lojistik ve kurumsal şirketler için belge, fatura, sözleşme, irsaliye ve onay otomasyonu).\n"
            f"Şimdi 'Mesai Savaşları — Bölüm {ep_num}' (veya Patrona Açık Fatura) için 22-27 saniyelik, "
            "izleyiciyi ilk 0.4 saniyede durduracak ve DM'den ofis grubuna attıracak ULTRA KESKİN bir Türkçe AI mini-dizi bölümü yaz.\n\n"
            "KARAKTERLER:\n"
            "- kenan (Patron Kenan Bey — sinirli, panikleyen gerçekçi Türk patron)\n"
            "- selin (Operasyon Lideri Selin — sakin, zeki, Velrix AI ile krizi saniyelerde çözen)\n"
            "- narrator (Keskin dış ses)\n\n"
            f"GÜNCEL TREND & RADAR VERİSİ:\n"
            f"- Türkiye Gündemi: {json.dumps(trends_tr, ensure_ascii=False)}\n"
            f"- Patlayan Shorts Başlıkları: {json.dumps(yt_top, ensure_ascii=False)}\n"
            f"- Kazanan Kancalar: {json.dumps(radar.winning_hooks, ensure_ascii=False)}\n"
            f"- ASLA TEKRAR ETME (Son 30 Bölüm): {json.dumps(recent, ensure_ascii=False)}\n\n"
            "Yalnızca geçerli JSON döndür. Anahtarlar:\n"
            "series_name, topic, pillar, format, hook, problem, solution, metric, roi, cta, question, hashtags (EN FAZLA 5 ADET), scenes (6 adet).\n"
            "Her scene öğesi şu alanları içerecek:\n"
            "index (1..6), stage (KANCA/GERİLİM/HAMLE/KANIT/ŞOK/FİNAL), speaker ('kenan'|'selin'|'narrator'), "
            "headline (en fazla 4 kelime BÜYÜK HARF Türkçe vurgu), subtext (en fazla 5 kelime), "
            "voiceover (doğal, akıcı, esprili 1-2 Türkçe cümle; asla 'Gündemle bağ kur' gibi meta komut yazma), "
            "notification_toast (opsiyonel gerçekçi sahte WhatsApp/Velrix bildirimi, örn: 'Kenan Bey • şimdi | 147 Fatura Nerede?!'), "
            "kpi_badge (opsiyonel kısa metrik, örn: '4 SAAT → 8 SN'), "
            "image_prompt (İNGİLİZCE 9:16 Netflix kurumsal gerilim film karesi tarifi, strictly no text), "
            "sfx ('boom'|'whoosh'|'ping'|'cash'|'riser'), mood ('crisis'|'tension'|'solution'|'cta'), seconds (3.0..4.5).\n"
            "Son sahnede hem takipçi çekecek cliffhanger hem '48 saat ücretsiz pilot için yoruma VELRIX yaz' CTA'sı olsun."
        )

        transitions = ["zoomin", "smoothleft", "fadeblack", "wipeleft"]
        for _ in range(3):
            parsed = _gemini_json(prompt, self.cfg.brain.gemini_api_key, self.cfg.brain.gemini_model)
            if not parsed:
                continue
            try:
                raw_scenes = parsed.get("scenes") or []
                if not (5 <= len(raw_scenes) <= 8):
                    raise ValueError("scene_count_out_of_range")
                scenes: list[SceneSpec] = []
                for idx, sc in enumerate(raw_scenes, start=1):
                    spk = str(sc.get("speaker") or "narrator").lower()
                    if spk not in VOICE_MAP:
                        spk = "narrator"
                    sfx = str(sc.get("sfx") or "whoosh").lower()
                    if sfx not in {"boom", "whoosh", "ping", "cash", "riser"}:
                        sfx = "whoosh"
                    mood = str(sc.get("mood") or "tension").lower()
                    if mood not in {"crisis", "tension", "solution", "cta"}:
                        mood = "tension"
                    vo = _clean(sc.get("voiceover", ""))
                    if len(vo) < 12:
                        raise ValueError(f"voiceover_too_short:{idx}")
                    scenes.append(
                        SceneSpec(
                            index=idx,
                            stage=_clean(sc.get("stage", "SAHNE")).upper()[:18],
                            headline=_clean(sc.get("headline", ""))[:36],
                            subtext=_clean(sc.get("subtext", ""))[:54],
                            voiceover=vo,
                            seconds=max(2.4, min(5.0, float(sc.get("seconds", 3.5)))),
                            speaker=spk,
                            voice_id=VOICE_MAP[spk],
                            notification_toast=_clean(sc.get("notification_toast", ""))[:88],
                            kpi_badge=_clean(sc.get("kpi_badge", ""))[:26],
                            image_prompt=f"{_clean(sc.get('image_prompt', 'Modern dark corporate office scene'))}. {STYLE_SUFFIX}",
                            transition=transitions[idx % len(transitions)],
                            sfx=sfx,
                            mood=mood,
                        )
                    )
                topic = _clean(parsed["topic"])
                series = _clean(parsed.get("series_name") or "Mesai Savaşları")
                hook = _clean(parsed["hook"])
                problem = _clean(parsed["problem"])
                solution = _clean(parsed["solution"])
                metric = _clean(parsed["metric"])
                roi = _clean(parsed["roi"])
                cta = _clean(parsed.get("cta") or "48 saatlik ücretsiz pilot için yoruma VELRIX yaz")
                question = _clean(parsed.get("question") or "Sizde bu süreç kaç saat sürüyor?")
                tags = [_clean(t) for t in (parsed.get("hashtags") or ["#VelrixAI", "#MesaiSavaslari", "#YapayZeka", "#Otomasyon", "#B2B"]) if _clean(t)][:5]
                pid = _slug(f"{datetime.now(TZ_TR).strftime('%Y%m%d_%H%M%S')}_ep{ep_num:02d}_{topic}")
                pt = self._build_platform_texts(
                    topic=topic, hook=hook, problem=problem, solution=solution,
                    metric=metric, roi=roi, cta=cta, question=question,
                    hashtags=tags, ep_num=ep_num, series=series,
                )
                return ContentPackage(
                    package_id=pid,
                    created_at=_now(),
                    topic=topic,
                    pillar=_clean(parsed.get("pillar") or series),
                    format=_clean(parsed.get("format") or "mini_series"),
                    hook=hook,
                    problem=problem,
                    solution=solution,
                    metric=metric,
                    roi=roi,
                    cta=cta,
                    scenes=scenes,
                    title=f"{series} #{ep_num}: {topic}",
                    narration=" ".join(s.voiceover for s in scenes),
                    platform_texts=pt,
                    hashtags=tags,
                    metadata={
                        "brand": self.cfg.brand.brand_name,
                        "source": "gemini_radar",
                        "series_name": series,
                        "episode_number": ep_num,
                        "radar_score": radar.radar_score,
                    },
                    file_name=f"{pid}.json",
                )
            except Exception as exc:
                prompt += f"\nÖnceki şema hatasını düzelt: {exc}"
        return self.build_package(radar_brief=radar)