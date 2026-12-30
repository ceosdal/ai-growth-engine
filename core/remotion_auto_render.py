from __future__ import annotations
import asyncio, json, os, random, re, subprocess
from datetime import datetime
from pathlib import Path
from typing import Any
import requests

from .config import TZ_TR

REMOTION_DIR = Path("velrix-remotion")
PUBLIC_DIR = REMOTION_DIR / "public"

CTA_FOOTER = (
    "\n\n---\n"
    "Üretim ve operasyon süreçlerinizde manuel iş yükünü azaltmak için:\n"
    "Ücretsiz 15 dk analiz: https://velrix-ai.tech\n"
    "Veya DM'den 'ANALİZ' yazın.\n\n"
    "#yapayzeka #otomasyon #üretim #sanayi #verimlilik #velrixai"
)

SCENES = ["doc_parser", "rag_search", "approval_flow", "chat_demo"]
THEMES = ["emerald", "purple", "blue", "amber"]
ICONS = ["sparkles", "zap", "rocket", "trending", "clock", "shield", "bot", "file", "search"]

def _slugify(text: str) -> str:
    s = text.lower().translate(str.maketrans("çğıöşü", "cgiosu"))
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:48] or "velrix_remotion"

def _audio_duration(mp3_path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(mp3_path),
            ],
            text=True,
        ).strip()
        return max(11.0, min(28.0, float(out) + 1.5))
    except Exception:
        return 16.0

async def _tts(text: str, mp3_path: Path) -> None:
    import edge_tts
    voice = os.getenv("TTS_VOICE", "tr-TR-AhmetNeural")
    await edge_tts.Communicate(text, voice).save(str(mp3_path))

def _generate_props_with_gemini(used_titles: set[str], scene: str, theme: str, icon: str) -> dict[str, Any] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"
    used_list = list(used_titles)[-30:]
    try:
        from .analytics_loop import load_insights_summary, refresh_performance_insights
        refresh_performance_insights(limit=15)
        insights_note = load_insights_summary()
    except Exception:
        insights_note = ""
    prompt = (
        "Sen Velrix AI için endüstriyel/üretim otomasyonu uzmanı ve kreatif direktörsün. "
        f"Şu sahne tipi için: '{scene}', tema: '{theme}', ikon: '{icon}' daha önce kullanılmış şu konularla "
        f"AYNI veya ÇOK BENZER olmayan YEPYENİ bir B2B müşteri kazanım videosu tasarla: {json.dumps(used_list, ensure_ascii=False)}.\n{insights_note}\n"
        "SADECE geçerli JSON döndür, başka hiçbir metin ekleme:\n"
        "{\n"
        '  "badge": "KISA ROZET (örn: ÜRETİM AI)",\n'
        '  "title1": "Güçlü kanca 1. satır (3-4 kelime)",\n'
        '  "title2": "Vurucu 2. satır (2-4 kelime)",\n'
        '  "subtitle": "Kısa değer önerisi (1 cümle)",\n'
        '  "mockupLabel": "CANLI AKIŞ",\n'
        '  "mockupTitle": "Kısa panel başlığı",\n'
        '  "docName": "ornek_dokuman.pdf",\n'
        '  "extracted": [{"key": "Alan 1", "value": "Değer 1"}, {"key": "Alan 2", "value": "Değer 2"}, {"key": "Alan 3", "value": "Değer 3"}],\n'
        '  "searchQuery": "Sorgu örneği",\n'
        '  "searchSources": ["ERP Verisi", "Kalite Raporu"],\n'
        '  "searchAnswer": "Kısa net AI cevabı",\n'
        '  "flowSteps": ["Veri Topla", "AI Analiz", "Otomatik Onay"],\n'
        '  "botName": "Velrix AI",\n'
        '  "botStatus": "7/24 Aktif",\n'
        '  "userMsg": "Kısa müşteri/yönetici sorusu",\n'
        '  "botReply": "Kısa somut aksiyon cevabı",\n'
        '  "ctaTitle1": "Manuel İşe Son",\n'
        '  "ctaTitle2": "Velrix AI ile Büyüyün",\n'
        '  "ctaSubtitle": "15 dk ücretsiz süreç analizi",\n'
        '  "ctaText": "velrix-ai.tech",\n'
        '  "script": "14-20 saniyelik sade, vurucu Türkçe seslendirme metni (velrix-ai.tech çağrısıyla bitsin)",\n'
        '  "caption": "Keşfet odaklı 3-4 satırlık kanca + somut fayda açıklaması (link/hashtag ekleme)"\n'
        "}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    try:
        r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=45)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        data = json.loads(text)
        if data.get("title1") and data.get("script") and data.get("caption"):
            return data
    except Exception:
        pass
    return None

def render_new_remotion_video(used_titles: set[str]) -> tuple[Path, dict[str, Any], str] | None:
    if not REMOTION_DIR.exists():
        return None

    scene = random.choice(SCENES)
    theme = random.choice(THEMES)
    icon = random.choice(ICONS)
    data = _generate_props_with_gemini(used_titles, scene, theme, icon)
    if not data:
        return None

    now = datetime.now(TZ_TR)
    full_title = f"{data.get('title1', '')} {data.get('title2', '')}".strip()
    sig = _slugify(full_title)
    if sig in used_titles:
        return None

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    voice_name = f"auto_voice_{now.strftime('%H%M%S')}.mp3"
    voice_path = PUBLIC_DIR / voice_name
    try:
        asyncio.run(_tts(data["script"], voice_path))
    except Exception:
        return None

    duration = _audio_duration(voice_path)
    props = {
        "sceneType": scene,
        "theme": theme,
        "icon": icon,
        "badge": data.get("badge", "VELRIX AI"),
        "title1": data.get("title1", ""),
        "title2": data.get("title2", ""),
        "subtitle": data.get("subtitle", ""),
        "mockupLabel": data.get("mockupLabel", "CANLI AKIŞ"),
        "mockupTitle": data.get("mockupTitle", "Otomasyon Paneli"),
        "docName": data.get("docName", "dokuman.pdf"),
        "extracted": data.get("extracted", []),
        "searchQuery": data.get("searchQuery", ""),
        "searchSources": data.get("searchSources", []),
        "searchAnswer": data.get("searchAnswer", ""),
        "flowSteps": data.get("flowSteps", []),
        "botName": data.get("botName", "Velrix AI"),
        "botStatus": data.get("botStatus", "7/24 Aktif"),
        "userMsg": data.get("userMsg", ""),
        "botReply": data.get("botReply", ""),
        "ctaTitle1": data.get("ctaTitle1", "Manuel İşe Son"),
        "ctaTitle2": data.get("ctaTitle2", "Velrix AI ile Büyüyün"),
        "ctaSubtitle": data.get("ctaSubtitle", "15 dk ücretsiz süreç analizi"),
        "ctaText": "velrix-ai.tech",
        "voiceFile": voice_name,
        "durationInSeconds": round(duration, 2),
    }

    day_dir = REMOTION_DIR / "out" / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = day_dir / f"auto_{sig}_{now.strftime('%H%M')}.mp4"
    props_file = REMOTION_DIR / "auto_props.json"
    props_file.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

    try:
        subprocess.run(
            [
                "npx", "remotion", "render", "VelrixPromo",
                str(out_mp4.relative_to(REMOTION_DIR)).replace("\\", "/"),
                f"--props={props_file.name}",
                "--codec=h264",
            ],
            cwd=str(REMOTION_DIR),
            check=True,
        )
    except Exception:
        return None
    finally:
        voice_path.unlink(missing_ok=True)
        props_file.unlink(missing_ok=True)

    caption = f"{data['caption'].strip()}{CTA_FOOTER}"
    item = {
        "time": now.strftime("%H:%M"),
        "type": "video",
        "file": str(out_mp4).replace("\\", "/"),
        "caption": caption,
        "title": full_title,
    }
    return out_mp4, item, sig
