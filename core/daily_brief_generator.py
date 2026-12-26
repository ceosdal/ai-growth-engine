from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from core.trend_radar import fetch_live_trends_tr

TR_TZ = timezone(timedelta(hours=3))
BRIEF_PATH = Path("content_inbox/TODAY_BRIEF.md")

VIDEO_TEMPLATES = [
    {
        "slug": "cuma_excel_kaosu",
        "title": "Cuma 17:58'de Excel Isteyen Patron",
        "why": "Turkiye kesfetinde en cok paylasilan (DM atilan) mesai/ofis mizahi. Musteri olmasa bile herkes arkadasina gonderir.",
        "timeline": (
            "0-2 sn (Kanca): Duvar saati 17:58. Genc muhendis ceketini giyip gulumseyerek cikmak uzere.\n"
            "2-9 sn (Mizah/Kaos): Telefon cildirmis gibi titrer. Patron elinde dev kagit/Excel yiginiyla gulumseyerek odaya girer.\n"
            "9-14 sn (Cözüm): Ekran kararir, tek satir net yazi: 'Manuel Excel'e veda. Velrix AI 10 saniyede raporlar.'"
        ),
        "prompt": (
            "Create a vertical 9:16 ultra-realistic, comedic cinematic short video (12 seconds). "
            "Scene 1 (0-3s): Bright modern Turkish tech/industrial office. Close-up of a wall clock hitting 17:58 on Friday. "
            "A relieved young engineer packs his laptop and smiles while putting on his jacket. "
            "Scene 2 (3-9s): Sudden dramatic comedic zoom. His phone buzzes violently on the desk. His boss steps into frame holding a comically huge, messy stack of printed spreadsheet papers with an awkward apologetic smile. The engineer's smile instantly drops into a priceless deadpan shocked reaction. "
            "Scene 3 (9-12s): Smooth crisp whip-pan to a sleek dark glowing AI dashboard completing the report cleanly. "
            "Lighting: crisp commercial cinema lighting, fast viral Reels pacing, expressive acting, 4K, no garbled text."
        ),
    },
    {
        "slug": "whatsapp_onay_grubu",
        "title": "100 Milyonluk Fabrika vs. WhatsApp Onay Grubu",
        "why": "Hedef musterilerin (fabrika/KOBI yoneticileri) kanayan yarasi. Ironik Duolingo tonuyla hem guldurur hem 'bizde de boyle' dedirtir.",
        "timeline": (
            "0-2 sn (Kanca): Ultra modern, robotik bir fabrika goruntusu.\n"
            "2-8 sn (Mizah/Kaos): Ani kesme (jump-cut) ile yonetici 47 okunmamis sesli mesaj ve 'usta buna onay var mi?' yazan WhatsApp kaosuna bakar.\n"
            "8-14 sn (Cozum): Temiz, tek tikli onay ekrani: 'Velrix AI — Onaylar artik tek merkezde.'"
        ),
        "prompt": (
            "Create a vertical 9:16 high-contrast comedic viral Reel (12 seconds). "
            "0-3s: Epic slow-motion cinematic shot of a sleek, gleaming futuristic industrial factory with precision machines. "
            "3-9s: Hard comedic record-scratch cut to an overwhelmed operations manager in a bright office staring in disbelief at his smartphone as dozens of chaotic green chat bubbles and voice-note icons pop up rapidly around his head. Dramatic quick zoom onto his exhausted face. "
            "9-12s: Clean minimalist transition to a calm dark-slate floating interface glowing emerald green with a single checkmark. "
            "Style: sharp modern SaaS ad humor, vibrant colors, crisp 4K, expressive timing."
        ),
    },
    {
        "slug": "pazartesi_toplanti_sendromu",
        "title": "Mail Olabilecek 2 Saatlik Toplanti",
        "why": "Pazartesi sendromu ve kurumsal hayat mizahi Turkiye'de her zaman en yuksek kaydetme/yorum alan format.",
        "timeline": (
            "0-2 sn (Kanca): Toplanti odasinda 6 kisi projektore bos gozlerle bakiyor.\n"
            "2-9 sn (Mizah/Kaos): Ekranda dev, icinden cikilmaz spagetti gibi bir is akis semasi. Biri yavasca sogumus kahvesinden yudum alip kameraya bakar.\n"
            "9-14 sn (Cozum): Hizli gecis: Tek ekranda otomatiklesen surec ve bosalan toplanti odasi."
        ),
        "prompt": (
            "Create a vertical 9:16 relatable office comedy video (12 seconds, The Office mockumentary style). "
            "Monday 09:00 AM modern glass conference room. Six employees sit around a table looking completely drained while a projector behind them shows an absurdly tangled red spaghetti flowchart. "
            "Slow comedic pan to one sharp young employee who stares directly into the camera like Jim from The Office and slowly sips cold coffee. "
            "End with a snappy 2-second transition showing an empty clean office and a sleek glowing laptop screen displaying a calm green straight workflow line. Crisp 4K, natural office daylight."
        ),
    },
    {
        "slug": "bes_dakikalik_is_yalani",
        "title": "'5 Dakikada Hallederim' Yalani (3 Saat Sonra)",
        "why": "Gunluk is hayatinda herkesin yasadigi evrensel bir an; yorumlarda 'ayni ben' etkilesimi patlatir.",
        "timeline": (
            "0-3 sn (Kanca): Saat 14:00. Calisan ozguvenle mouse'a tiklar.\n"
            "3-9 sn (Mizah/Kaos): Hizli timelapse ile saat 17:30 olur. Masada 4 bos kahve bardagi, etrafta sari post-it yiginlari.\n"
            "9-13 sn (Cozum): Velrix AI ile tek tikta biten is ve gulumseyen kapanis."
        ),
        "prompt": (
            "Create a vertical 9:16 funny timelapse comedy Reel (12 seconds). "
            "Starts at 2:00 PM with a confident, smiling office specialist clicking their mouse lightly. "
            "Rapid energetic clock-spin timelapse transitions to 5:30 PM: sunlight shifts to dusk, four empty coffee cups and chaotic yellow sticky notes cover the desk, hair slightly messy, staring blankly at a glowing monitor. "
            "Fast snappy end beat: workspace magically clears instantly into a sleek minimalist desk with a single glowing cyan tablet. Commercial film quality, 4K."
        ),
    },
]

POST_TEMPLATES = [
    {
        "slug": "manuel_vs_velrix",
        "title": "Manuel Kaos vs. Velrix AI Akisi (Karsilastirma Karti)",
        "why": "LinkedIn ve Instagram'da en cok kaydedilen (Save) gorsel format 'Once / Sonra' karsilastirmasidir.",
        "prompt": (
            "Design a sleek, agency-grade 4:5 vertical editorial infographic graphic for a modern AI automation brand. "
            "Background: deep dark slate navy (#0B1120) with subtle atmospheric cyan and emerald glow. "
            "Split top-to-bottom minimal visual comparison: top half shows chaotic tangled glowing red arrows and messy paper/folder icons representing manual stress; "
            "bottom half shows one razor-sharp glowing emerald straight line connecting sleek minimal icons representing effortless AI automation. "
            "Ultra-clean composition, Apple/Stripe aesthetic, crisp shadows, high contrast, generous negative space for Turkish headline text overlay, no garbled letters."
        ),
    },
    {
        "slug": "fabrika_whatsapp_ironi",
        "title": "100 Milyonluk Yatirim, 0 TL'lik Onay Sistemi",
        "why": "Hem patronun egosuna dokunup dusundurtur hem calisana 'iste bizim sirket' dedirtip paylastirir.",
        "prompt": (
            "Create a bold modern minimalist editorial illustration, 4:5 vertical aspect ratio. "
            "Dark charcoal background with warm amber and electric cyan rim lighting. "
            "Left side: a gleaming futuristic glass-and-steel automated factory silhouette. "
            "Right side: a comically overflowing smartphone screen bursting with chaotic green chat notification bubbles and spinning loading rings. "
            "Sharp graphic design balance, sleek B2B tech magazine cover quality, high contrast, ultra crisp."
        ),
    },
    {
        "slug": "sabah_0900_gercegi",
        "title": "Sabah 09:00: Ilk Acilan Sey Kahve Degil",
        "why": "Sabah ilk slotta (09:30) ise baslayan herkesin telefonunda karsisina cikip aninda begeni ve yorum alir.",
        "prompt": (
            "Create a sleek minimalist editorial graphic, 4:5 vertical format. "
            "Rich dark obsidian background with cinematic amber and cool blue studio lighting. "
            "Centerpiece: a crisp steaming black espresso cup on the left side beside a sleek modern smartphone glowing with a dramatic oversized red notification badge icon floating above it. "
            "Moody, witty Silicon Valley brand campaign look, photorealistic lighting, clean negative space at top for Turkish caption."
        ),
    },
]


def generate_daily_brief(target_date: datetime | None = None) -> Path:
    now = target_date or datetime.now(TR_TZ)
    day_idx = now.timetuple().tm_yday
    date_str = now.strftime("%Y-%m-%d")

    live_trends = fetch_live_trends_tr(limit=6)
    trends_md = "\n".join(f"- {t}" for t in live_trends)

    v_slots = [("12:30 TR", 0), ("17:45 TR", 1), ("20:30 TR", 2)]
    p_slots = [("09:30 TR", 0), ("15:00 TR", 1), ("21:45 TR", 2)]

    lines = [
        f"# Velrix AI - Gunluk 6'li Kreatif Brief ({date_str})",
        "",
        "Bu brief **Turkiye anlik trendleri** + **hedef musteri aci noktalari** + **Duolingo tarzi viral mizah** dengesiyle otomatik uretildi.",
        "Asagidaki dosyalari ChatGPT Plus / Gemini / Veo ile uretip `content_inbox/` klasorune kaydet; bot bunlari gun icinde insan gibi tek tek paylasir.",
        "",
        "## Bugun Turkiye'de Radar'da Olan Basliklar (7/24 RSS Tarama)",
        trends_md,
        "",
        "---",
        "",
        "## VIDEOLAR (3 Adet — 9:16 Dikey | Reels / Shorts / Facebook)",
        "",
    ]

    for i, (slot, offset) in enumerate(v_slots, start=1):
        v = VIDEO_TEMPLATES[(day_idx + offset) % len(VIDEO_TEMPLATES)]
        lines += [
            f"### Video {i} — `{slot}` | {v['title']}",
            f"- **Dosya adi:** `{date_str}_video_{v['slug']}.mp4`",
            f"- **Neden tutar?** {v['why']}",
            f"- **Saniye Saniye Akis:**",
            *[f"  - {ln}" for ln in v["timeline"].splitlines()],
            "- **ChatGPT / Gemini / Veo Hazir Prompt (Kopyala-Yapistir):**",
            f"  > {v['prompt']}",
            "",
        ]

    lines += [
        "---",
        "",
        "## GORSEL POSTLAR (3 Adet — 4:5 Dikey | Instagram & LinkedIn)",
        "",
    ]

    for i, (slot, offset) in enumerate(p_slots, start=1):
        p = POST_TEMPLATES[(day_idx + offset) % len(POST_TEMPLATES)]
        lines += [
            f"### Post {i} — `{slot}` | {p['title']}",
            f"- **Dosya adi:** `{date_str}_post_{p['slug']}.png`",
            f"- **Neden tutar?** {p['why']}",
            "- **ChatGPT / Gemini Hazir Gorsel Prompt (Kopyala-Yapistir):**",
            f"  > {p['prompt']}",
            "",
        ]

    BRIEF_PATH.parent.mkdir(parents=True, exist_ok=True)
    BRIEF_PATH.write_text("\n".join(lines), encoding="utf-8")
    return BRIEF_PATH


if __name__ == "__main__":
    p = generate_daily_brief()
    print(f"OK: {p} (3 video + 3 post + canli Turkiye trend radari) olusturuldu.")
