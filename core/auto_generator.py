from __future__ import annotations
import asyncio, json, os, random, re, subprocess
from datetime import datetime
from pathlib import Path
from typing import Any
import requests

from .config import TZ_TR

TOPIC_POOL = [
    "Üretim hattında manuel Excel takibini bitiren 3 yapay zeka adımı",
    "KOBİ'lerde teklif hazırlama süresini 2 saatten 4 dakikaya indirme",
    "Fabrikalarda plansız duruş maliyetini önceden görmenin yolu",
    "Stok ve hammadde siparişlerini otomatikleştiren akıllı uyarı sistemi",
    "ERP ve e-Fatura verilerinden anlık kârlılık analizi nasıl yapılır",
    "Vardiya ve üretim raporlarını tek tıkla Telegram/WhatsApp'a alma",
    "Müşteri şikayetlerini kalite iyileştirmeye çeviren AI analizi",
    "Tekrarlayan ofis ve satın alma işlerini 7/24 devralan ajanlar",
    "Enerji ve fire kaybını üretim verisinden yakalama rehberi",
    "Siparişten sevkiyata kadar darboğazları otomatik tespit etme",
]

CTA_FOOTER = (
    "\n\n---\n"
    "Üretim ve operasyon süreçlerinizde manuel iş yükünü azaltmak için:\n"
    "Ücretsiz 15 dk analiz: https://velrix-ai.tech\n"
    "Veya DM'den 'ANALİZ' yazın.\n\n"
    "#yapayzeka #otomasyon #üretim #sanayi #verimlilik #velrixai"
)

def _slugify(text: str) -> str:
    s = text.lower()
    tr_map = str.maketrans("çğıöşü", "cgiosu")
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:48] or "velrix_icerik"

def _ask_gemini(used_titles: set[str]) -> dict[str, str] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"
    used_list = list(used_titles)[-25:]
    prompt = (
        "Sen Velrix AI için endüstriyel/üretim otomasyonu odaklı içerik stratejistisin. "
        "Daha önce kullanılmış şu konularla AYNI veya ÇOK BENZER olmayan YEPYENİ bir konu üret: "
        f"{json.dumps(used_list, ensure_ascii=False)}.\n"
        "Sadece geçerli JSON döndür, başka hiçbir metin ekleme:\n"
        '{"title": "kısa merak uyandıran başlık", '
        '"script": "15-20 saniyelik Türkçe seslendirme metni (sade, vurucu, satış/analiz odaklı)", '
        '"caption": "keşfet odaklı 3-4 satırlık kanca + değer açıklaması (link ve hashtag ekleme)", '
        '"pexels_query": "industrial factory automation technology"}'
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    try:
        r = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=45,
        )
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        data = json.loads(text)
        if data.get("title") and data.get("script") and data.get("caption"):
            return data
    except Exception:
        pass
    return None

def _pick_content(used_titles: set[str]) -> dict[str, str]:
    ai_res = _ask_gemini(used_titles)
    if ai_res:
        sig = _slugify(ai_res["title"])
        if sig not in used_titles:
            return ai_res
    available = [t for t in TOPIC_POOL if _slugify(t) not in used_titles]
    title = random.choice(available) if available else f"{random.choice(TOPIC_POOL)} ({datetime.now(TZ_TR).strftime('%d.%m')})"
    return {
        "title": title,
        "script": (
            f"{title}. Çoğu işletme hâlâ aynı verilere saatler harcıyor. "
            "Velrix AI ile bu süreci dakikalar içinde otomatikleştirip ekibini asıl büyümeye odaklayabilirsin. "
            "Ücretsiz 15 dakikalık analiz için profildeki velrix-ai.tech bağlantısına tıkla."
        ),
        "caption": (
            f"{title}\n\n"
            "Manuel takip hem zaman hem de ciddi kâr kaybı yaratır. "
            "Doğru kurgulanmış bir yapay zeka akışıyla raporlama, teklif ve kontrol süreçleri 7/24 hatasız yürür."
        ),
        "pexels_query": "smart factory automation",
    }

def _download_stock_video(query: str, out_path: Path) -> bool:
    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    if pexels_key:
        try:
            r = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": pexels_key},
                params={"query": query, "orientation": "portrait", "per_page": 6},
                timeout=30,
            )
            r.raise_for_status()
            videos = r.json().get("videos", [])
            if videos:
                v = random.choice(videos)
                files = sorted(v.get("video_files", []), key=lambda x: x.get("width", 0), reverse=True)
                mp4 = next((f["link"] for f in files if f.get("file_type") == "video/mp4"), None)
                if mp4:
                    vr = requests.get(mp4, timeout=90)
                    vr.raise_for_status()
                    out_path.write_bytes(vr.content)
                    return True
        except Exception:
            pass
    return False

async def _tts(text: str, mp3_path: Path) -> None:
    import edge_tts
    voice = os.getenv("TTS_VOICE", "tr-TR-AhmetNeural")
    comm = edge_tts.Communicate(text, voice)
    await comm.save(str(mp3_path))

def generate_daily_reel(used_titles: set[str]) -> tuple[Path, dict[str, Any], str] | None:
    now = datetime.now(TZ_TR)
    day_dir = Path("velrix-remotion") / "out" / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)

    meta = _pick_content(used_titles)
    slug = f"{_slugify(meta['title'])}_{now.strftime('%H%M')}"
    audio_path = day_dir / f"{slug}.mp3"
    bg_path = day_dir / f"{slug}_bg.mp4"
    final_mp4 = day_dir / f"{slug}.mp4"

    try:
        asyncio.run(_tts(meta["script"], audio_path))
    except Exception:
        return None

    has_bg = _download_stock_video(meta.get("pexels_query", "factory automation"), bg_path)
    try:
        if has_bg:
            cmd = [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bg_path),
                "-i", str(audio_path),
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.12:contrast=1.08",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-pix_fmt", "yuv420p",
                str(final_mp4),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0b1020:s=1080x1920:r=30",
                "-i", str(audio_path),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-pix_fmt", "yuv420p",
                str(final_mp4),
            ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        return None
    finally:
        if bg_path.exists():
            bg_path.unlink(missing_ok=True)
        if audio_path.exists():
            audio_path.unlink(missing_ok=True)

    caption = f"{meta['caption'].strip()}{CTA_FOOTER}"
    item = {
        "time": now.strftime("%H:%M"),
        "type": "video",
        "file": str(final_mp4).replace("\\", "/"),
        "caption": caption,
        "title": meta["title"],
    }
    return final_mp4, item, _slugify(meta["title"])
