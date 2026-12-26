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


def build_daily_brief() -> Path:
    now = datetime.now(TR_TZ)
    trends = fetch_live_trends_tr(limit=6)
    BRIEF_PATH.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# Velrix AI - Gunluk Uretim Brief'i ({now.strftime('%Y-%m-%d %H:%M TR')})",
        "",
        "## Canli Trend Sinyalleri (TR)",
        *[f"- {t}" for t in trends],
        "",
        "## Onerilen Video Senaryolari (9:16)",
    ]
    for idx, item in enumerate(VIDEO_TEMPLATES, start=1):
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
