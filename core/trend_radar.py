from __future__ import annotations

import xml.etree.ElementTree as ET
from urllib.request import Request, urlopen

TREND_FEEDS = [
    ("Google Trends TR", "https://trends.google.com/trending/rss?geo=TR"),
    ("Teknoloji/Is Dunyasi", "https://news.google.com/rss/search?q=yapay+zeka+OR+sanayi+OR+fabrika+OR+kobi&hl=tr&gl=TR&ceid=TR:tr"),
]


def fetch_live_trends_tr(limit: int = 8) -> list[str]:
    """Turkiye'deki guncel trendleri ve is/teknoloji basliklarini 7/24 ucretsiz tarar."""
    found: list[str] = []
    for _, url in TREND_FEEDS:
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=8) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:5]:
                title_el = item.find("title")
                if title_el is not None and title_el.text:
                    clean = title_el.text.split(" - ")[0].strip()
                    if clean and clean not in found:
                        found.append(clean)
        except Exception:
            continue
    return found[:limit] or [
        "Ofiste Cuma 17:58 Excel krizi",
        "WhatsApp gruplarinda kaybolan onaylar",
        "Pazartesi 09:00 bitmeyen toplantilar",
        "Yapay zeka ile operasyon hizlandirma",
    ]
