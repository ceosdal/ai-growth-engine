from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from core.trend_radar import fetch_live_trends_tr

TR_TZ = timezone(timedelta(hours=3))
BRIEF_PATH = Path("content_inbox/TODAY_BRIEF.md")

# 15 farkli senaryo: her gun tarih bazli 3 yeni fikir secer (5 gun boyunca tekrar etmez).
# Ilk 3'u (cuma_excel_kaosu, whatsapp_onay_grubu, vardiya_devir_kaybi) zaten uretildigi icin
# havuzun sonuna alindi; boylece bugun ve yarin dogrudan yepyeni fikirler cikar.
VIDEO_TEMPLATES = [
    {
        "slug": "son_revize_final_v7",
        "title": "final_final_SON_v7_gercekten_son.xlsx",
        "why": "Kurumsal ofislerde ve uretim ekiplerinde en cok etkileşim alan dosya kaosu mizahi.",
        "timeline": (
            "0-2 sn: Ekranda ust uste 12 tane 'final_v7.xlsx' dosyasi.\n"
            "2-8 sn: Muhendis hangisinin dogru oldugunu ararken terler.\n"
            "8-14 sn: Tek merkezi dokuman ve anlik AI arama ekrani."
        ),
        "prompt": (
            "Vertical 9:16 comedic corporate short (12s), overwhelmed analyst staring at dozens of chaotic "
            "Excel file icons named final_v7, rapid zoom cut to sleek unified AI search dashboard, crisp 4K."
        ),
    },
    {
        "slug": "imza_icin_uc_kat_kosan_stajyer",
        "title": "Tek Bir Islak Imza Icin 3 Kat Kosan Ekip",
        "why": "Manuel onay zincirlerinin ne kadar zaman yedigini tek bakista gosterir.",
        "timeline": (
            "0-2 sn: Elinde dosya klasoruyle koridorda kosan calisan.\n"
            "2-8 sn: 'Mudur toplantida' kapisi, ust uste 3 farkli kapi.\n"
            "8-14 sn: Telefondan tek tikla dijital onay ve yesil tik."
        ),
        "prompt": (
            "Vertical 9:16 fast-paced comedic Reel (12s), employee sprinting down modern office hallways "
            "with paper folder for a signature, closed meeting room doors, cut to one-tap mobile approval, 4K."
        ),
    },
    {
        "slug": "pdf_fatura_ellen_giris",
        "title": "40 Sayfalik PDF Faturayi Elle Excel'e Girmek",
        "why": "Muhasebe ve satin alma ekiplerinin en buyuk kabusu; kaydetme orani yuksek.",
        "timeline": (
            "0-2 sn: Saat 09:00, onunde dev PDF yigini ve bos Excel.\n"
            "2-8 sn: Hizlandirilmis sahne, saat 17:30 hala satir kopyaliyor.\n"
            "8-14 sn: PDF surukle-birak, 3 saniyede otomatik tablo."
        ),
        "prompt": (
            "Vertical 9:16 timelapse comedy short (12s), accountant manually typing from huge PDF stacks into "
            "spreadsheet as sun sets outside window, cut to instant drag-and-drop AI extraction, commercial 4K."
        ),
    },
    {
        "slug": "stok_var_sanilan_urun",
        "title": "Excel'de 'Stokta Var', Depoda 'Yok' Krizi",
        "why": "Fabrika, depo ve e-ticaret operasyonlarinda her hafta yasanan gercek kriz.",
        "timeline": (
            "0-2 sn: Satis temsilcisi musteriye 'hemen gonderiyoruz' der.\n"
            "2-8 sn: Depo sorumlusu bos rafa bakip kameraya doner.\n"
            "8-14 sn: Canli stok senkronizasyonu ve uyari bildirimi."
        ),
        "prompt": (
            "Vertical 9:16 deadpan comedic Reel (12s), confident sales rep confirming order on phone, smash cut "
            "to warehouse manager staring at completely empty shelf, transition to live inventory dashboard, 4K."
        ),
    },
    {
        "slug": "mail_ekini_unuttum",
        "title": "Iyi Calismalar (Eki Unutan Adam)",
        "why": "Turkiye is dunyasinda herkesin basina gelen, yorum ve etiketleme garantili icerik.",
        "timeline": (
            "0-2 sn: 'Gonder' tusuna gururla basan calisan.\n"
            "2-8 sn: 'Eki eklemeyi unuttunuz' farkindaligi ve panik.\n"
            "8-14 sn: Otomatik kontrol ve hatasiz dokuman akisi."
        ),
        "prompt": (
            "Vertical 9:16 relatable office humor Reel (12s), proud smile hitting send on laptop, sudden horrified "
            "realization realizing attachment is missing, cut to calm automated workflow notification, 4K."
        ),
    },
    {
        "slug": "pazartesi_sabah_rapor_krizi",
        "title": "Pazartesi 08:55: 'Haftalik Rapor Hazir mi?'",
        "why": "Yonetici ve ekip arasindaki haftalik rapor stresini kisa ve net yakalar.",
        "timeline": (
            "0-2 sn: Kahveden ilk yudum alinirken gelen mesaj.\n"
            "2-8 sn: 5 farkli sekmeden veri toplayan stresli eller.\n"
            "8-14 sn: Hazir tek sayfalik otomatik ozet raporu."
        ),
        "prompt": (
            "Vertical 9:16 cinematic comedic short (12s), peaceful Monday morning coffee interrupted by urgent "
            "report message, frantic typing across multiple tabs, cut to clean automated summary card, 4K."
        ),
    },
    {
        "slug": "uc_saatlik_toplanti_ozeti",
        "title": "3 Saatlik Toplanti = 1 Satirlik Karar",
        "why": "Plaza ve kurumsal hayat mizahinda her zaman yuksek paylasim getirir.",
        "timeline": (
            "0-2 sn: Toplanti baslangici, enerjik ekip.\n"
            "2-8 sn: 3 saat sonra yorgun yuzler, 'kim ne yapacaktı?' sessizligi.\n"
            "8-14 sn: Otomatik toplanti ozeti ve gorev dagilimi."
        ),
        "prompt": (
            "Vertical 9:16 corporate satire Reel (12s), energetic meeting room timelapse fading into exhausted "
            "silence after 3 hours, cut to crisp AI action-items checklist appearing on screen, 4K."
        ),
    },
    {
        "slug": "satin_alma_teklif_karsilastirma",
        "title": "5 Tedarikci Teklifini Tek Tek Karsilastirmak",
        "why": "Sanayi ve uretim sirketlerinin dogrudan satin alma acisina dokunur.",
        "timeline": (
            "0-2 sn: Masada 5 farkli PDF/Excel teklif dosyasi.\n"
            "2-8 sn: Hesap makinesiyle fiyat karsilastiran yonetici.\n"
            "8-14 sn: Tek tabloda otomatik fiyat/termin karsilastirmasi."
        ),
        "prompt": (
            "Vertical 9:16 commercial industrial short (12s), procurement manager juggling 5 different supplier "
            "quotes with a calculator, clean wipe to unified side-by-side AI comparison table, 4K."
        ),
    },
    {
        "slug": "eski_calisanin_sifresi",
        "title": "O Dosya Sadece Eski Calisanin Bilgisayarindaymis",
        "why": "Kurumsal hafiza kaybini esprili sekilde anlatir; B2B karar vericileri yakalar.",
        "timeline": (
            "0-2 sn: Ekip kritik sozlesmeyi ariyor.\n"
            "2-8 sn: 'Ahmet ayrilirken silmis olabilir mi?' bakismasi.\n"
            "8-14 sn: Merkezi kurumsal arsivde 2 saniyede bulunan dosya."
        ),
        "prompt": (
            "Vertical 9:16 workplace comedy Reel (12s), team frantically searching for a critical contract, "
            "realizing it lived on a former employee's laptop, cut to centralized AI document vault, 4K."
        ),
    },
    {
        "slug": "vardiya_raporu_fotograf_kaosu",
        "title": "Bulanik Beyaz Tahta Fotografiyla Raporlama",
        "why": "Uretim sahalarinda cok tanidik olan gercek bir aliskanligi ti'ye alir.",
        "timeline": (
            "0-2 sn: El yazisi dolu beyaz tahtanin egik fotografi.\n"
            "2-8 sn: Mudur ekrani yakinlastirip rakami okumaya calisir.\n"
            "8-14 sn: Temiz dijital uretim panosu ve anlik bildirim."
        ),
        "prompt": (
            "Vertical 9:16 industrial humor short (12s), manager squinting and zooming into a blurry tilted "
            "whiteboard photo on phone, cut to crystal-clear real-time factory dashboard, 4K."
        ),
    },
    {
        "slug": "onay_bekleyen_is_emri",
        "title": "Onayda Bekledigi Icin 3 Gun Duran Is Emri",
        "why": "Darbogaz ve verimlilik kaybini somut bir ornekle gosterir.",
        "timeline": (
            "0-2 sn: Sahada hazir bekleyen ekip.\n"
            "2-8 sn: 'Mail okunmamis' yuzunden gecen gunler.\n"
            "8-14 sn: Otomatik hatirlatma ve aninda onay akisi."
        ),
        "prompt": (
            "Vertical 9:16 sharp commercial Reel (12s), factory team standing ready while a single unread email "
            "holds up everything, dynamic transition to automated approval alert and green light, 4K."
        ),
    },
    {
        "slug": "kopyala_yapistir_hatasi",
        "title": "Tek Bir Kopyala-Yapistir Hatasinin Maliyeti",
        "why": "Sifir/virgul kaymasinin yarattigi korkuyu eglenceli ama vurucu anlatir.",
        "timeline": (
            "0-2 sn: 100.000 yerine 1.000.000 yazilan teklif.\n"
            "2-8 sn: Musteriden gelen 'Ciddi misiniz?' yaniti.\n"
            "8-14 sn: Otomatik veri dogrulama ve sifir hata."
        ),
        "prompt": (
            "Vertical 9:16 suspense-comedy short (12s), extreme close-up of an extra zero slipping into a "
            "spreadsheet quote, shocked reaction, cut to automated AI validation check mark, 4K."
        ),
    },
    {
        "slug": "cuma_excel_kaosu",
        "title": "Cuma 17:58'de Excel Isteyen Patron",
        "why": "Turkiye kesfetinde en cok paylasilan mesai/ofis mizahi.",
        "timeline": (
            "0-2 sn: Duvar saati 17:58, muhendis cikisa hazir.\n"
            "2-9 sn: Telefon titrer, patron dev Excel/kagit yiginiyla gelir.\n"
            "9-14 sn: Tek satir cozum mesaji."
        ),
        "prompt": (
            "Vertical 9:16 comedic cinematic short video (12s), modern office, "
            "clock at 17:58, engineer putting on jacket, sudden phone buzz, boss with messy paper stack, 4K."
        ),
    },
    {
        "slug": "whatsapp_onay_grubu",
        "title": "100 Milyonluk Fabrika vs. WhatsApp Onay Grubu",
        "why": "Fabrika ve KOBI yoneticilerinin kanayan yarasi.",
        "timeline": (
            "0-2 sn: Modern fabrika cekimi.\n"
            "2-8 sn: 47 okunmamis mesaj ve onay kaosu.\n"
            "8-14 sn: Tek tikli onay akisi."
        ),
        "prompt": (
            "Vertical 9:16 high-contrast comedic Reel (12s), sleek factory cut to overwhelmed manager "
            "checking chaotic messaging app notifications, crisp commercial lighting, 4K."
        ),
    },
    {
        "slug": "vardiya_devir_kaybi",
        "title": "Vardiya Devrinde Kaybolan Bilgi",
        "why": "Operasyon ekiplerinde kopyala-yapistir ve kayip not ironisi.",
        "timeline": (
            "0-2 sn: Vardiya degisimi.\n"
            "2-9 sn: Eksik not yuzunden duran hat.\n"
            "9-14 sn: Merkezi kayit ve hizli devir."
        ),
        "prompt": (
            "Vertical 9:16 editorial industrial short (12s), shift handover confusion on shop floor, "
            "clean transition to organized dashboard, 4K."
        ),
    },
]


def _pick_daily_templates(now: datetime, count: int = 3) -> list[dict[str, str]]:
    """Tarihe gore her gun farkli 3 senaryo secer (5 gunde bir tam tur atar)."""
    day_index = now.toordinal()
    total = len(VIDEO_TEMPLATES)
    start = (day_index * count) % total
    return [VIDEO_TEMPLATES[(start + i) % total] for i in range(count)]


def build_daily_brief() -> Path:
    now = datetime.now(TR_TZ)
    trends = fetch_live_trends_tr(limit=6)
    selected = _pick_daily_templates(now, count=3)
    BRIEF_PATH.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# Velrix AI - Gunluk Uretim Brief'i ({now.strftime('%Y-%m-%d %H:%M TR')})",
        "",
        "## Canli Trend Sinyalleri (TR)",
        *[f"- {t}" for t in trends],
        "",
        "## Onerilen Video Senaryolari (9:16)",
    ]
    for idx, item in enumerate(selected, start=1):
        lines.extend([
            f"### {idx}. {item['title']} (`{item['slug']}`)",
            f"- **Neden isler:** {item['why']}",
            f"- **Akis:** {item['timeline'].replace(chr(10), ' | ')}",
            f"- **Prompt:** \"{item['prompt']}\"",
            "",
        ])

    BRIEF_PATH.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return BRIEF_PATH


if __name__ == "__main__":
    out = build_daily_brief()
    print("BRIEF_OK:", out)
