from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import requests
from PIL import Image, ImageDraw, ImageFilter

from core.qa_gate import evaluate_video
from core.velrix_brand_renderer import (
    _make_metallic_bg,
    assemble_branded_video,
    ensure_velrix_emblem,
    hex_to_rgb,
    load_brand,
    load_font,
    render_branded_cover,
    wrap_text,
)
from core.viral_intelligence import OUT_FILE as RADAR_FILE, run_viral_radar

TR_TZ = timezone(timedelta(hours=3))
WEIGHTS_FILE = Path("data/analytics_weights.json")
STUDIO_LOG_FILE = Path("data/studio_production_log.json")
BGM_DIR = Path("assets/audio")
INBOX_DIR = Path("content_inbox")


def _slugify(text: str, max_len: int = 42) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text.translate(tr_map)).strip("_")
    return (cleaned[:max_len] or "Velrix_AI_Spot").strip("_")


def _load_json(path: Path, default: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _today_veo_count() -> int:
    log = _load_json(STUDIO_LOG_FILE, {"daily_veo": {}})
    today = datetime.now(TR_TZ).strftime("%Y-%m-%d")
    return int((log.get("daily_veo") or {}).get(today, 0))


def _inc_today_veo_count() -> None:
    log = _load_json(STUDIO_LOG_FILE, {"daily_veo": {}, "history": []})
    today = datetime.now(TR_TZ).strftime("%Y-%m-%d")
    daily = log.get("daily_veo") or {}
    daily[today] = int(daily.get(today, 0)) + 1
    log["daily_veo"] = daily
    _save_json(STUDIO_LOG_FILE, log)


def pick_topic_and_profile(force_profile: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    brand = load_brand()
    profiles = brand.get("duration_profiles") or []
    weights_data = _load_json(WEIGHTS_FILE, {})
    profile_weights = weights_data.get("profile_weights") or {}

    if not RADAR_FILE.exists():
        radar = run_viral_radar()
    else:
        radar = _load_json(RADAR_FILE, {})
        if not radar.get("recommended_queue"):
            radar = run_viral_radar()

    prod_log = _load_json(STUDIO_LOG_FILE, {"recent_titles": []})
    recent_titles = set(prod_log.get("recent_titles") or [])
    candidates = [c for c in (radar.get("recommended_queue") or []) if c.get("title") not in recent_titles]
    if not candidates:
        candidates = radar.get("evergreen_pool") or radar.get("recommended_queue") or []

    # Analitik agirliklariyla en guclu profili/konuyu sec
    if force_profile:
        prof = next((p for p in profiles if p["id"] == force_profile), profiles[0])
    else:
        weighted_choices = []
        for p in profiles:
            w = float(profile_weights.get(p["id"], p.get("weight", 0.25)))
            weighted_choices.append((p, max(0.05, w)))
        total_w = sum(w for _, w in weighted_choices)
        r = random.uniform(0, total_w)
        upto = 0.0
        prof = weighted_choices[0][0]
        for p, w in weighted_choices:
            upto += w
            if upto >= r:
                prof = p
                break

    topic = next((c for c in candidates if c.get("profile_id") == prof["id"]), None) or candidates[0]
    return topic, prof


def generate_commercial_script(topic: dict[str, Any], profile: dict[str, Any], fix_hint: str = "") -> dict[str, Any]:
    brand = load_brand()
    lo_s, hi_s = profile.get("target_seconds", [14, 20])
    target_total = random.randint(int(lo_s), int(hi_s))
    n_scenes = int(profile.get("scene_count", 3))
    # Outro 2.2 sn surer; kalan sure sahnelere degisken sekilde dagitilir
    body_budget = max(8.5, target_total - 2.2)
    scene_durs = [round(body_budget / n_scenes, 1) for _ in range(n_scenes)]
    # İlk sahne (kanca) daha vurucu, cozum sahnesi biraz daha genis
    if n_scenes >= 3:
        scene_durs[0] = round(max(2.6, scene_durs[0] - 0.8), 1)
        scene_durs[-1] = round(scene_durs[-1] + 0.8, 1)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        model = os.getenv("GEMINI_SCRIPT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        prompt = f"""
Sen Türkiye'nin en iyi viral B2B kreatif direktörüsün (Duolingo mizah zekâsı + Apple/Enterprise reklam kalitesi).
Marka: Velrix AI — Sanayi, fabrika ve kurumsal şirketler için belge işleme, kurum içi yapay zeka arama ve onay akışı otomasyonu.
Renk Kimliği: Metalik koyu mor (#3B0764 / #6D28D9) + derin obsidyen (#080412).
Seçilen Gündem/Konu: {topic.get('title')}
Velrix Açısı: {topic.get('velrix_angle')}
Format Profili: {profile.get('label')} ({n_scenes} sahne, sahne süreleri: {scene_durs} sn, toplam ~{target_total} sn)
{('Önceki QA düzeltme notu: ' + fix_hint) if fix_hint else ''}

Kurallar:
1) İlk 1.8 saniyede izleyeni durduran, "oha tam bizim şirket!" dedirten vurucu Türkçe kanca yaz. Asla "Merhaba" ile başlama.
2) Her sahne için 2-5 kelimelik yüksek kontrastlı ekran metni (on_screen_caption), görsel sahne İngilizce Veo/Imagen prompt'u (visual_prompt - METİN/LOGO İÇERMEZ), ve sahne metrik/kart başlığı (ui_card_title + ui_card_metric) üret.
3) Tüm videonun akıcı, doğal, enerjik Türkçe seslendirme metnini (voiceover_tr) tam {int(body_budget * 2.5)} kelime civarında yaz ki süreye tam otursun.
4) Her sosyal medya platformu için ayrı yüksek etkileşimli açıklama (captions: tiktok, instagram, youtube, linkedin, facebook) ve ilk yorum tetikleyicisi (first_comment) üret.
5) Kapak görseli için maksimum 3 kelimelik merak patlatan başlık (cover_headline) ve 1 cümle alt başlık (cover_subheadline) üret.

Sadece geçerli JSON döndür:
{{
  "title": "Kısa SEO + merak başlığı (max 65 karakter)",
  "hook": "İlk 1.8 sn şok cümlesi",
  "cover_headline": "MAX 3 KELİME",
  "cover_subheadline": "Kısa vurucu alt cümle",
  "cta_text": "Demo için yoruma 'VELRIX' yaz",
  "voiceover_tr": "Doğal Türkçe seslendirme metni",
  "first_comment": "Yorum patlatan soru + Velrix AI çağrısı",
  "scenes": [
    {{
      "duration": 3.5,
      "stage": "HOOK | CHAOS | REVEAL | PROOF",
      "on_screen_caption": "2-5 kelimelik Türkçe ekran yazısı",
      "ui_card_title": "Kısa kart başlığı (Türkçe)",
      "ui_card_metric": "Vurucu değer (ör. 4 SAAT → 8 SN)",
      "visual_prompt": "English cinematic commercial prompt without text or logos"
    }}
  ],
  "carousel_slides": [
    {{"title": "Slayt 1 başlık", "body": "Slayt 1 net değer"}},
    {{"title": "Slayt 2 başlık", "body": "Slayt 2 net değer"}},
    {{"title": "Slayt 3 başlık", "body": "Slayt 3 net değer"}},
    {{"title": "Velrix AI ile Başla", "body": "Slayt 4 aksiyon"}}
  ],
  "captions": {{
    "tiktok": "...",
    "instagram": "...",
    "youtube": "...",
    "linkedin": "...",
    "facebook": "..."
  }},
  "hashtags": ["velrixai", "yapayzeka", "kurumsalotomasyon", "sanayi", "kesfet"]
}}
"""
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.75},
                },
                timeout=45,
            )
            if resp.status_code == 200:
                raw_txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_txt)
                if parsed.get("scenes") and len(parsed["scenes"]) >= 2:
                    for i, sc in enumerate(parsed["scenes"]):
                        sc["duration"] = scene_durs[min(i, len(scene_durs) - 1)]
                    parsed["profile_id"] = profile["id"]
                    parsed["hook_type"] = topic.get("hook_type", "speed_shock_transformation")
                    parsed["source_signal"] = topic.get("title", "")
                    return parsed
        except Exception as exc:
            print(f"[CreativeDirector] Gemini fallback ({exc})")

    # Yuksek donusumlu $0 deterministik yedek reklam senaryosu
    cover_head = topic.get("cover_headline") or "4 SAAT → 8 SN"
    title = topic.get("title") or "14 tedarikçi PDF teklifini 8 saniyede kıyaslamak"
    angle = topic.get("velrix_angle") or "Velrix AI ile belge, arama ve onay kaosu saniyeler içinde biter."
    scenes = [
        {
            "duration": scene_durs[0],
            "stage": "HOOK",
            "on_screen_caption": "HÂLÂ ELLE Mİ ARIYORSUNUZ?",
            "ui_card_title": "GÜNLÜK OFİS KAOSU",
            "ui_card_metric": "47 MESAJ • 14 PDF",
            "visual_prompt": "Dramatic dark modern industrial office desk overflowing with glowing chaotic data streams, stressed atmosphere, cinematic rim lighting",
        },
        {
            "duration": scene_durs[1],
            "stage": "REVEAL",
            "on_screen_caption": "VELRIX AI TEK TIKTA ÇÖZER",
            "ui_card_title": "METALİK MOR AI TARAMA",
            "ui_card_metric": "4 SAAT → 8 SANİYE",
            "visual_prompt": "Sleek obsidian glass holographic interface swept by a metallic dark purple energy beam organizing messy files into glowing structured cards",
        },
        {
            "duration": scene_durs[-1],
            "stage": "PROOF",
            "on_screen_caption": "SIFIR HATA • ANINDA ONAY",
            "ui_card_title": "VELRIX AI ENTERPRISE",
            "ui_card_metric": "%84 ZAMAN TASARRUFU",
            "visual_prompt": "Luxury futuristic executive control room with brushed metallic dark purple and titanium light reflections, calm perfection",
        },
    ]
    if n_scenes >= 4:
        scenes.insert(
            1,
            {
                "duration": scene_durs[2],
                "stage": "CHAOS",
                "on_screen_caption": "HER GÜN GİZLİ MALİYET",
                "ui_card_title": "YILLIK KAYIP ZAMAN",
                "ui_card_metric": "1.4 MİLYON TL / YIL",
                "visual_prompt": "Macro shot of a sleek dark chronograph ticking rapidly with amethyst metallic reflections in dark studio",
            },
        )

    voiceover_tr = (
        f"Şirketinizde hâlâ aynı dosya, teklif ve onay kaosunu mu yaşıyorsunuz? "
        f"{title}. Normalde ekibinizin saatlerini yakan bu süreç, Velrix AI ile sadece saniyeler sürüyor. "
        f"Belgeleri otomatik okur, kurum içi hafızada her bilgiyi anında bulur ve onay akışını hatasız yönetir. "
        f"Şirketinize özel canlı demo için yoruma Velrix yazın."
    )
    return {
        "title": title[:65],
        "hook": "Hâlâ saatlerce PDF ve Excel arasında mı kayboluyorsunuz?",
        "cover_headline": cover_head,
        "cover_subheadline": angle[:110],
        "cta_text": "Canlı demo için yoruma 'VELRIX' yaz",
        "voiceover_tr": voiceover_tr,
        "first_comment": "Sizin şirkette ekibin en çok vaktini hangi manuel iş yiyor? Yorumda yazın, otomasyon planını çıkaralım — Demo için 'VELRIX' yazmanız yeterli!",
        "scenes": scenes,
        "carousel_slides": [
            {"title": cover_head, "body": title},
            {"title": "Görünmez Maliyet", "body": "WhatsApp, e-posta ve dağınık Excel klasörleri her hafta saatlerce verimlilik ve karar hızı kaybettirir."},
            {"title": "Velrix AI Çözümü", "body": angle},
            {"title": "15 Dakikada Canlı Demo", "body": "Kendi belgelerinizle test etmek için yoruma 'VELRIX' yazın veya DM gönderin."},
        ],
        "captions": {
            "tiktok": f"{title} 🤯\n\nEkibinden buna gülecek kişiyi etiketle ya da gönder!\nVelrix AI ile belge, arama ve onay kaosu saniyelerde biter. Demo için yoruma 'VELRIX' yaz.",
            "instagram": f"{title}\n\n{angle}\n\nBu videoyu yöneticinize veya operasyon ekibinize gönderin. Kurumsal demo için yoruma 'VELRIX' yazın.",
            "youtube": f"{title} | Velrix AI Otomasyon\n\n{angle}\nCanlı demo talebi için yoruma VELRIX yazabilirsiniz.",
            "linkedin": f"{title}\n\nSanayi ve kurumsal yapılarda en pahalı gider görünmeyen zaman kaçağıdır.\n{angle}\n\nKendi süreçlerinizde test etmek için yorumda 'VELRIX' yazmanız yeterli.",
            "facebook": f"{title}\n\n{angle}\nSizce bir işletmede en çok zaman hangi evrak veya onay sürecinde kayboluyor? Yorumda konuşalım!",
        },
        "hashtags": ["velrixai", "yapayzeka", "kurumsalotomasyon", "dijitaldonusum", "sanayi", "kesfet"],
        "profile_id": profile["id"],
        "hook_type": topic.get("hook_type", "speed_shock_transformation"),
        "source_signal": topic.get("title", ""),
    }


def _synthesize_voiceover(text: str, out_mp3: Path) -> Path | None:
    if not text.strip():
        return None
    voice = os.getenv("VELRIX_TTS_VOICE", "tr-TR-AhmetNeural").strip() or "tr-TR-AhmetNeural"
    rate = os.getenv("VELRIX_TTS_RATE", "+9%").strip() or "+9%"
    try:
        res = subprocess.run(
            [sys.executable, "-m", "edge_tts", "--voice", voice, "--rate", rate, "--text", text, "--write-media", str(out_mp3)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=45,
        )
        if res.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 2000:
            return out_mp3
    except Exception as exc:
        print(f"[Audio] edge-tts atlandi: {exc}")
    return None


def _get_or_synth_bgm(duration: float, out_m4a: Path) -> Path | None:
    if BGM_DIR.exists():
        tracks = [p for p in BGM_DIR.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a"}]
        if tracks:
            return random.choice(tracks)
    if not shutil.which("ffmpeg"):
        return None
    # Telifsiz koyu-teknoloji metalik ambient bas pulse sentezi
    d = max(12.0, duration + 3.0)
    expr = (
        "0.11*sin(2*PI*55*t)*(0.65+0.35*sin(2*PI*0.35*t))"
        "+0.06*sin(2*PI*110*t)*(0.5+0.5*sin(2*PI*1.0*t))"
        "+0.035*sin(2*PI*164.81*t)*sin(2*PI*0.25*t)"
    )
    res = subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-t", f"{d:.1f}",
            "-i", f"aevalsrc={expr}:s=44100",
            "-ac", "2", "-af", f"lowpass=f=480,afade=t=in:st=0:d=0.6,afade=t=out:st={d-0.8:.1f}:d=0.8",
            "-c:a", "aac", "-b:a", "128k", str(out_m4a),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    return out_m4a if res.returncode == 0 and out_m4a.exists() else None


def _try_veo_clip(prompt: str, duration: float, out_mp4: Path, style_lock: str) -> Path | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or os.getenv("ENABLE_VEO", "0").strip() not in {"1", "true", "yes"}:
        return None
    brand = load_brand()
    max_veo = int((brand.get("guardrails") or {}).get("max_daily_veo_videos", 2))
    if _today_veo_count() >= max_veo:
        return None
    veo_model = os.getenv("VEO_MODEL", "veo-2.0-generate-001").strip()
    full_prompt = f"{prompt}. {style_lock}"
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{veo_model}:predictLongRunning?key={api_key}"
        resp = requests.post(
            url,
            json={
                "instances": [{"prompt": full_prompt}],
                "parameters": {"aspectRatio": "9:16", "durationSeconds": max(5, min(8, int(round(duration))))},
            },
            timeout=40,
        )
        if resp.status_code != 200:
            print(f"[Veo] API yanit {resp.status_code}, Imagen/Motion katmanina geciliyor.")
            return None
        op_name = resp.json().get("name")
        if not op_name:
            return None
        for _ in range(28):
            time.sleep(8)
            poll = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={api_key}", timeout=25)
            if poll.status_code != 200:
                continue
            pdata = poll.json()
            if pdata.get("done"):
                samples = (
                    ((pdata.get("response") or {}).get("generateVideoResponse") or {}).get("generatedSamples")
                    or []
                )
                if samples:
                    uri = ((samples[0].get("video") or {}).get("uri") or "")
                    if uri:
                        dl = requests.get(uri, headers={"x-goog-api-key": api_key}, timeout=90)
                        if dl.status_code == 200 and len(dl.content) > 50_000:
                            out_mp4.write_bytes(dl.content)
                            return out_mp4
                return None
    except Exception as exc:
        print(f"[Veo] Atlandi: {exc}")
    return None


def _try_imagen_image(prompt: str, out_png: Path, style_lock: str) -> Path | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or os.getenv("ENABLE_IMAGEN", "1").strip() in {"0", "false", "no"}:
        return None
    model = os.getenv("IMAGEN_MODEL", "imagen-3.0-generate-002").strip()
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:predict?key={api_key}"
        resp = requests.post(
            url,
            json={
                "instances": [{"prompt": f"{prompt}. {style_lock}"}],
                "parameters": {"sampleCount": 1, "aspectRatio": "9:16"},
            },
            timeout=45,
        )
        if resp.status_code == 200:
            preds = resp.json().get("predictions") or []
            b64 = preds[0].get("bytesBase64Encoded") if preds else None
            if b64:
                out_png.write_bytes(base64.b64decode(b64))
                return out_png
    except Exception:
        pass
    return None


def _render_procedural_scene_image(scene: dict[str, Any], idx: int, total_scenes: int, out_png: Path) -> Path:
    """Metalik koyu mor SaaS / endustriyel teknoloji cam arayuz sahnesi uretir ($0 yedek)."""
    brand = load_brand()
    pal = brand["visual_identity"]["palette"]
    w, h = 1080, 1920
    canvas = _make_metallic_bg(w, h, pal)

    # Sahne evresine gore isik ve cam arayuz katmani
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    stage = (scene.get("stage") or "REVEAL").upper()
    accent = hex_to_rgb(pal["purple_glow"]) if stage != "CHAOS" else (217, 70, 239)

    # Arka plan derinlik halkalari (metalik tarama efekti)
    cx, cy = w // 2, int(h * 0.36)
    for r in (420, 320, 220):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=accent + (48,), width=3)

    # Cam efektli orta teknoloji karti
    d.rounded_rectangle(
        [88, 340, w - 88, 1020],
        radius=44,
        fill=(18, 9, 36, 205),
        outline=accent + (210,),
        width=4,
    )
    # Ust durum cubugu
    f_stage = load_font(26, bold=True)
    d.rounded_rectangle([136, 392, 410, 444], radius=22, fill=hex_to_rgb(pal["purple_metallic"]) + (230,))
    d.text((164, 404), f"VELRIX AI • {idx}/{total_scenes}", fill=(255, 255, 255, 255), font=f_stage)

    # Kart basligi
    f_ct = load_font(42, bold=True)
    y = 498
    for line in wrap_text(d, (scene.get("ui_card_title") or "KURUMSAL OTOMASYON").upper(), f_ct, w - 272)[:2]:
        d.text((136, y), line, fill=hex_to_rgb(pal["purple_highlight"]) + (245,), font=f_ct)
        y += 54

    # Buyuk vurucu metrik / "Yuh!" verisi
    f_met = load_font(78, bold=True)
    metric = str(scene.get("ui_card_metric") or "4 SAAT → 8 SN")
    y += 34
    for line in wrap_text(d, metric, f_met, w - 272)[:2]:
        d.text((136, y), line, fill=(255, 255, 255, 255), font=f_met)
        y += 92

    # Metalik ilerleme / tarama cubugu
    bar_y = 890
    d.rounded_rectangle([136, bar_y, w - 136, bar_y + 22], radius=11, fill=(40, 22, 74, 220))
    fill_ratio = min(1.0, 0.28 + (idx / max(1, total_scenes)) * 0.72)
    d.rounded_rectangle([136, bar_y, 136 + int((w - 272) * fill_ratio), bar_y + 22], radius=11, fill=accent + (255,))

    # Alt dekoratif veri bloklari
    for i_b in range(3):
        bx = 136 + i_b * 276
        d.rounded_rectangle([bx, 938, bx + 248, 972], radius=12, fill=(59, 7, 100, 175))

    final = Image.alpha_composite(canvas, ov).convert("RGB")
    final.save(out_png, "PNG")
    return out_png


def _animate_image_to_clip(img_path: Path, duration: float, out_mp4: Path, zoom_in: bool = True) -> Path:
    frames = max(30, int(round(duration * 30)))
    z_expr = f"min(1.0+0.10*on/{frames},1.10)" if zoom_in else f"max(1.10-0.10*on/{frames},1.0)"
    vf = (
        f"scale=1240:2204:force_original_aspect_ratio=increase,crop=1240:2204,"
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,"
        f"fade=t=in:st=0:d=0.2,fade=t=out:st={max(0.2, duration - 0.2):.2f}:d=0.2,format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(img_path), "-vf", vf,
            "-t", f"{duration:.2f}", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            str(out_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return out_mp4


def _build_linkedin_pdf(script: dict[str, Any], out_pdf: Path) -> Path:
    slides_data = script.get("carousel_slides") or []
    if not slides_data:
        slides_data = [
            {"title": script.get("cover_headline", "VELRIX AI"), "body": script.get("cover_subheadline", "")},
            {"title": "Kurumsal Netlik", "body": script.get("cta_text", "")},
        ]
    imgs: list[Image.Image] = []
    with tempfile.TemporaryDirectory(prefix="velrix_pdf_") as td:
        for i, sl in enumerate(slides_data[:5], 1):
            p = Path(td) / f"slide_{i}.png"
            render_branded_cover(
                headline=str(sl.get("title") or f"Velrix AI #{i}"),
                subheadline=str(sl.get("body") or ""),
                tag=f"Velrix AI • {i}/{min(5, len(slides_data))}",
                out_path=p,
                aspect="1:1",
            )
            imgs.append(Image.open(p).convert("RGB"))
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(out_pdf, "PDF", resolution=150.0, save_all=True, append_images=imgs[1:])
    return out_pdf


def produce_one_package(
    out_dir: Path = INBOX_DIR,
    force_profile: str | None = None,
    record_production: bool = True,
) -> dict[str, Any]:
    brand = load_brand()
    veo_lock = brand["visual_identity"]["veo_style_lock"]
    imagen_lock = brand["visual_identity"]["imagen_style_lock"]
    topic, profile = pick_topic_and_profile(force_profile=force_profile)

    best_result: dict[str, Any] | None = None
    fix_hint = ""

    for attempt in range(1, 3):
        script = generate_commercial_script(topic, profile, fix_hint=fix_hint)
        scenes = script["scenes"]
        total_body_dur = sum(float(s.get("duration") or 4.0) for s in scenes)

        uid = hashlib.sha1(f"{script['title']}_{datetime.now(TR_TZ).isoformat()}".encode("utf-8")).hexdigest()[:8]
        stem = f"Velrix_{_slugify(script['title'])}_{uid}"
        out_dir.mkdir(parents=True, exist_ok=True)
        assets_dir = out_dir / "_assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = out_dir / f"{stem}.mp4"
        cover_916 = assets_dir / f"{stem}.cover_9x16.png"
        cover_11 = assets_dir / f"{stem}.cover_1x1.png"
        linkedin_pdf = assets_dir / f"{stem}.linkedin.pdf"
        meta_json = assets_dir / f"{stem}.meta.json"

        used_veo = False
        used_imagen = False
        first_scene_img: Path | None = None

        with tempfile.TemporaryDirectory(prefix="velrix_studio_") as td:
            tmp = Path(td)
            clips: list[Path] = []
            captions: list[tuple[float, float, str]] = []
            cursor = 0.0

            for idx, sc in enumerate(scenes, 1):
                dur = float(sc.get("duration") or 4.0)
                clip_path = tmp / f"scene_{idx}.mp4"

                veo_out = _try_veo_clip(sc.get("visual_prompt", ""), dur, clip_path, veo_lock)
                if veo_out:
                    used_veo = True
                    clips.append(veo_out)
                else:
                    img_path = tmp / f"scene_{idx}.png"
                    im_out = _try_imagen_image(sc.get("visual_prompt", ""), img_path, imagen_lock)
                    if im_out:
                        used_imagen = True
                    else:
                        im_out = _render_procedural_scene_image(sc, idx, len(scenes), img_path)
                    if first_scene_img is None:
                        first_scene_img = im_out
                    _animate_image_to_clip(im_out, dur, clip_path, zoom_in=(idx % 2 == 1))
                    clips.append(clip_path)

                cap_txt = str(sc.get("on_screen_caption") or "").strip()
                if cap_txt:
                    captions.append((cursor + 0.15, cursor + dur - 0.15, cap_txt))
                cursor += dur

            vo_mp3 = _synthesize_voiceover(script.get("voiceover_tr", ""), tmp / "vo.mp3")
            bgm_m4a = _get_or_synth_bgm(total_body_dur + 2.5, tmp / "bgm.m4a")

            assemble_branded_video(
                scene_clips=clips,
                caption_segments=captions,
                out_mp4=out_mp4,
                cta_text=script.get("cta_text") or "Demo için yoruma 'VELRIX' yaz",
                voiceover_path=vo_mp3,
                bgm_path=bgm_m4a,
            )

            render_branded_cover(
                headline=script.get("cover_headline") or "VELRIX AI",
                subheadline=script.get("cover_subheadline") or script["title"],
                tag=profile.get("label", "Velrix AI"),
                out_path=cover_916,
                aspect="9:16",
                bg_image_path=first_scene_img if used_imagen else None,
            )
            render_branded_cover(
                headline=script.get("cover_headline") or "VELRIX AI",
                subheadline=script.get("cover_subheadline") or script["title"],
                tag="Velrix AI • Kurumsal Otomasyon",
                out_path=cover_11,
                aspect="1:1",
                bg_image_path=first_scene_img if used_imagen else None,
            )
            _build_linkedin_pdf(script, linkedin_pdf)

        if used_veo:
            _inc_today_veo_count()

        qa = evaluate_video(out_mp4, script)
        engine_tier = "veo" if used_veo else ("imagen_motion" if used_imagen else "procedural_motion_cinema")
        meta = {
            "stem": stem,
            "created_at_tr": datetime.now(TR_TZ).isoformat(),
            "engine_tier": engine_tier,
            "profile_id": script.get("profile_id"),
            "hook_type": script.get("hook_type"),
            "source_signal": script.get("source_signal"),
            "title": script["title"],
            "hook": script["hook"],
            "cta_text": script.get("cta_text"),
            "first_comment": script.get("first_comment"),
            "captions": script.get("captions") or {},
            "hashtags": script.get("hashtags") or [],
            "assets": {
                "video": out_mp4.name,
                "cover_9x16": cover_916.name,
                "cover_1x1": cover_11.name,
                "linkedin_pdf": linkedin_pdf.name,
            },
            "qa": qa,
        }
        _save_json(meta_json, meta)
        best_result = meta

        if qa.get("passed"):
            break
        fix_hint = str(qa.get("fix_hint") or "; ".join(qa.get("issues") or []))
        print(f"[Studio QA] Deneme {attempt} puan={qa.get('score')} < {qa.get('min_required')}, revize ediliyor...")

    if record_production and best_result:
        log = _load_json(STUDIO_LOG_FILE, {"daily_veo": {}, "recent_titles": [], "history": []})
        recent = list(log.get("recent_titles") or [])
        recent.append(topic.get("title", ""))
        log["recent_titles"] = recent[-12:]
        hist = list(log.get("history") or [])
        hist.append({
            "stem": best_result["stem"],
            "created_at_tr": best_result["created_at_tr"],
            "engine_tier": best_result["engine_tier"],
            "duration": (best_result["qa"].get("tech") or {}).get("duration"),
            "qa_score": best_result["qa"].get("score"),
        })
        log["history"] = hist[-100:]
        _save_json(STUDIO_LOG_FILE, log)

    return best_result or {}


def purge_old_published(days: int = 7) -> int:
    """Git reposunun sismesini onlemek icin 7 gunden eski arsiv dosyalarini temizler (SHA256 kilidi korunur)."""
    pub_dir = INBOX_DIR / "published"
    if not pub_dir.exists():
        return 0
    cutoff = time.time() - (days * 86400)
    removed = 0
    for p in list(pub_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".png", ".jpg", ".jpeg", ".pdf", ".json"}:
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
                    removed += 1
            except Exception:
                pass
    return removed


def refill_queue_if_needed(min_queue: int = 5, max_new: int = 2) -> list[dict[str, Any]]:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    run_viral_radar()
    pending = [
        p for p in INBOX_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".png", ".jpg", ".jpeg"}
    ]
    need = max(0, min(max_new, min_queue - len(pending)))
    print(f"[StudioFactory] Kuyruk={len(pending)} | Hedef={min_queue} | Uretilecek={need}")
    produced: list[dict[str, Any]] = []
    for i in range(need):
        print(f"[StudioFactory] Paket {i + 1}/{need} uretiliyor...")
        produced.append(produce_one_package(out_dir=INBOX_DIR, record_production=True))
    purged = purge_old_published(days=7)
    if purged:
        print(f"[StudioFactory] 7 gunden eski {purged} arsiv dosyasi temizlendi.")
    return produced


if __name__ == "__main__":
    if "--refill" in sys.argv:
        min_q = int(os.getenv("MIN_INBOX_QUEUE", "5"))
        max_n = int(os.getenv("MAX_NEW_PER_RUN", "2"))
        refill_queue_if_needed(min_queue=min_q, max_new=max_n)
    else:
        is_preview = "--preview" in sys.argv
        target_dir = Path("output/studio_preview") if is_preview else INBOX_DIR
        res = produce_one_package(out_dir=target_dir, record_production=not is_preview)
        qa = res.get("qa") or {}
        tech = qa.get("tech") or {}
        print(
            f"[AutonomousStudio] OK | tier={res.get('engine_tier')} | "
            f"dur={tech.get('duration')}s | size={tech.get('size_kb')}KB | "
            f"qa={qa.get('score')}/10 ({'PASS' if qa.get('passed') else 'FAIL'})"
        )
        print(f"  Video:    {target_dir / (res.get('assets') or {}).get('video', '')}")
        print(f"  Story916: {target_dir / '_assets' / (res.get('assets') or {}).get('cover_9x16', '')}")
        print(f"  LinkedIn: {target_dir / '_assets' / (res.get('assets') or {}).get('linkedin_pdf', '')}")