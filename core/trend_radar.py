from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

TR_TZ = timezone(timedelta(hours=3))
INBOX_DIR = Path("content_inbox")
TREND_FILE = INBOX_DIR / "TREND_RADAR_DATA.json"
BRIEF_FILE = INBOX_DIR / "TODAY_BRIEF.md"

USER_AGENT = "Mozilla/5.0 (compatible; VelrixTrendRadar/1.0)"

SCENARIO_POOL = [
    {
        "title": "Excel'de 47 Sekme Kâbusu",
        "hook": "47 sekme açıkken 'son hali hangisiydi?' diye soran yönetici…",
        "scene": "0-3sn: Ekranda çılgın sekme kaosu. 3-8sn: Velrix AI tek tıkla özetliyor. 8-12sn: Rahatlamış ofis tepkisi.",
        "cta": "EXCEL",
        "tags": "#kesfet #yapayzeka #excel #ofishayati #velrixai",
    },
    {
        "title": "E-posta Ekinde Kaybolan Fatura",
        "hook": "3 hafta önceki mailde kalan o tek PDF faturasını ararken ömür bitti.",
        "scene": "0-3sn: Hızlı mail arama ekranı. 3-8sn: Otomatik belge çekme ve sınıflandırma. 8-12sn: Tek satır özet.",
        "cta": "FATURA",
        "tags": "#otomasyon #muhasebe #isdunyasi #yapayzeka #velrixai",
    },
    {
        "title": "WhatsApp'tan Gelen Sipariş Krizi",
        "hook": "Müşteri siparişi sesli mesajla atıyor, ekip hâlâ deftere not alıyor.",
        "scene": "0-3sn: 2 dakikalık ses kaydı ikonu. 3-8sn: Ses kaydından otomatik teklif/sipariş tablosu. 8-12sn: Onaylandı.",
        "cta": "SİPARİŞ",
        "tags": "#kobi #sanayi #otomasyon #kesfet #velrixai",
    },
    {
        "title": "Tedarikçi Teklif Karşılaştırma",
        "hook": "5 farklı tedarikçi teklifini hâlâ tek tek kopyala-yapıştır mı yapıyorsun?",
        "scene": "0-3sn: 5 farklı PDF. 3-8sn: Otomatik fiyat/vade karşılaştırma tablosu. 8-12sn: En avantajlı teklif vurgusu.",
        "cta": "TEKLİF",
        "tags": "#satinalma #fabrika #yapayzeka #verimlilik #velrixai",
    },
    {
        "title": "1 Saatlik Toplantı, Sıfır Aksiyon",
        "hook": "1 saatlik toplantı bitti… Kim neyi yapacak yine belli değil.",
        "scene": "0-3sn: Boş bakan ekip. 3-8sn: Toplantı kaydından 3 maddelik görev listesi. 8-12sn: Otomatik hatırlatma.",
        "cta": "ÖZET",
        "tags": "#kurumsalhayat #yonetim #yapayzeka #kesfet #velrixai",
    },
    {
        "title": "Eski Çalışanın Bilgisayarı",
        "hook": "Eski çalışanın bilgisayarında kalan o tek kritik şifre ve dosya…",
        "scene": "0-3sn: Kilitli masaüstü. 3-8sn: Merkezi hafıza/arama ekranı. 8-12sn: 2 saniyede bulunan rapor.",
        "cta": "DEVİR",
        "tags": "#ik #kurumsalhafiza #otomasyon #velrixai",
    },
]


def _fetch_text(url: str, timeout: int = 8) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_google_trends_tr(limit: int = 6) -> list[str]:
    try:
        xml_text = _fetch_text("https://trends.google.com/trending/rss?geo=TR")
        root = ET.fromstring(xml_text)
        items = [el.text.strip() for el in root.findall("./channel/item/title") if el.text]
        return items[:limit]
    except Exception:
        return []


def fetch_hacker_news(limit: int = 6) -> list[str]:
    try:
        ids = json.loads(_fetch_text("https://hacker-news.firebaseio.com/v0/topstories.json"))[:15]
        titles: list[str] = []
        for item_id in ids:
            if len(titles) >= limit:
                break
            data = json.loads(_fetch_text(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json", timeout=5))
            title = (data or {}).get("title", "").strip()
            if title:
                titles.append(title)
        return titles
    except Exception:
        return []


def fetch_reddit_rss(sub: str, limit: int = 4) -> list[str]:
    try:
        xml_text = _fetch_text(f"https://www.reddit.com/r/{sub}/hot/.rss?limit={limit}")
        root = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        titles = [el.text.strip() for el in root.findall("atom:entry/atom:title", ns) if el.text]
        return titles[:limit]
    except Exception:
        return []


def run_radar() -> None:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TR_TZ)

    gt_tr = fetch_google_trends_tr(6)
    hn_top = fetch_hacker_news(5)
    rd_ai = fetch_reddit_rss("artificial", 4)
    rd_auto = fetch_reddit_rss("automation", 4)

    payload = {
        "updated_at": now.isoformat(),
        "google_trends_tr": gt_tr,
        "hacker_news_top": hn_top,
        "reddit_artificial": rd_ai,
        "reddit_automation": rd_auto,
    }
    TREND_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Gunun indeksine gore 3 farkli cekime hazir senaryo sec
    day_idx = now.timetuple().tm_yday
    picks = [SCENARIO_POOL[(day_idx + i) % len(SCENARIO_POOL)] for i in range(3)]

    lines = [
        f"<!-- LAST_RADAR_SYNC: {now.strftime('%Y-%m-%d %H:%M TR')} -->",
        f"# Gunluk Trend & Video Brief ({now.strftime('%d.%m.%Y')})",
        "",
        "## Bugun Cekime Hazir 3 Kesfet Videosu",
    ]
    for i, s in enumerate(picks, 1):
        lines.extend([
            f"### {i}. {s['title']}",
            f"- **Ilk 3sn Kanca:** {s['hook']}",
            f"- **Sahne Akisi:** {s['scene']}",
            f"- **Yorum/DM CTA:** Yorumlara `{s['cta']}` yaz.",
            f"- **Onerilen Etiketler:** `{s['tags']}`",
            "",
        ])

    lines.extend(["## Canli Dis Dunya Trendleri", ""])
    if gt_tr:
        lines.append("**Google Trends (TR):** " + " | ".join(gt_tr))
    if hn_top:
        lines.append("**Hacker News (Global Tech):** " + " | ".join(hn_top[:4]))
    if rd_ai:
        lines.append("**Reddit r/artificial:** " + " | ".join(rd_ai[:3]))
    if rd_auto:
        lines.append("**Reddit r/automation:** " + " | ".join(rd_auto[:3]))
    if not any([gt_tr, hn_top, rd_ai, rd_auto]):
        lines.append("- Canli RSS/API erisimi gecici olarak yanit vermedi; senaryo havuzu aktif.")

    BRIEF_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[TrendRadar] OK {now.strftime('%H:%M TR')} | GT={len(gt_tr)} HN={len(hn_top)} RD_AI={len(rd_ai)} RD_AUTO={len(rd_auto)}")


if __name__ == "__main__":
    run_radar()
