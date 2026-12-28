from __future__ import annotations

import base64
import json
import os
import random
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any
import requests
from PIL import Image, ImageDraw

from core.cinema_audio import SR, _ffprobe_duration, mix_commercial_audio, synthesize_voice_with_timings
from core.qa_gate import evaluate_video
from core.velrix_brand_renderer import (
    ensure_velrix_emblem,
    hex_to_rgb,
    load_brand,
    load_font,
    render_outro_card,
    wrap_text,
)
from core.viral_intelligence import OUT_FILE as RADAR_FILE, run_viral_radar

WEIGHTS_FILE = Path("data/analytics_weights.json")


def _load_agency_intel() -> dict[str, Any]:
    radar = json.loads(RADAR_FILE.read_text(encoding="utf-8")) if RADAR_FILE.exists() else run_viral_radar()
    weights = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8")) if WEIGHTS_FILE.exists() else {}
    queue = radar.get("recommended_queue") or []
    live_top = radar.get("top_live_signals") or []
    return {
        "primary_topic": (queue[0] if queue else {}).get("title") or "Fabrikada WhatsApp onay krizi",
        "live_trends": [x.get("title", "") for x in live_top[:4] if x.get("title")],
        "winning_profiles": weights.get("profile_weights") or {},
    }


def _generate_viral_cinema_script(intel: dict[str, Any]) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        model = os.getenv("GEMINI_SCRIPT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        prompt = f"""
Sen 500 kisilik bir viral kreatif ajansin bas yonetmenisin.
Amacin: TikTok, Instagram Reels ve YouTube Shorts kesfetini patlatacak, 14-16 saniyelik HIZLI KESMELI (8 sahneli) sinematik mini dizi/gerilim reklam filmi yazmak.
Sikici kurumsal dil KESINLIKLE YASAK. Ilk 10 saniye izleyici bunun reklam oldugunu anlamasin; gercek bir kriz/gerilim yasansin, Velrix AI sadece son 2 sahnede kurtarici olarak girsin.

Canli Gundem & Trend Sinyalleri: {intel.get('live_trends')}
Ana Konu: {intel.get('primary_topic')}

Kurallar:
- Tam 8 hizli sahne (her biri ~1.6 saniye).
- Her sahne icin:
  * pixabay_query: Gercek 4K insan/ofis/fabrika/teknoloji videosu bulacak 2-3 kelimelik INGILIZCE sorgu
  * mood: "crisis" (sarsintili/kirmizi alarm), "tension" (gergin), "reveal" (Velrix mor isik) veya "triumph" (rahatlama)
  * caption: Maksimum 3 kelimelik vurucu Turkce sinema altyazisi
  * hud_badge: Ekranda belirecek kisa gercekci bildirim/durum rozeti (ornek: "WHATSAPP • 63 YENİ MESAJ", "ZARAR: -18.400 TL/DK", "VELRIX AI • 8 SN")
- voiceover_tr: Gergin, hizli, nefesli, sinematik Turkce dis ses (30-38 kelime).

Sadece JSON don:
{{
  "title": "Merak patlatan kisa baslik (max 60 karakter)",
  "hook": "Ilk 1.5 sn kanca",
  "cover_headline": "MAX 3 KELIME",
  "cover_subheadline": "Kisa vurucu alt baslik",
  "cta_text": "Demo icin yoruma 'VELRIX' yaz",
  "first_comment": "Yorum patlatan soru + VELRIX cagrisi",
  "voiceover_tr": "...",
  "shots": [
    {{"pixabay_query": "...", "mood": "crisis", "caption": "...", "hud_badge": "..."}}
  ]
}}
"""
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
                },
                timeout=35,
            )
            if resp.status_code == 200:
                parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                if parsed.get("shots") and len(parsed["shots"]) >= 6:
                    print("[ViralBrain] Gemini 8-sahneli dinamik senaryo OK")
                    return parsed
            else:
                print(f"[ViralBrain] Gemini {resp.status_code}, yuksek tempolu sinema senaryosuna geciliyor.")
        except Exception as exc:
            print(f"[ViralBrain] Gemini fallback: {exc}")

    # Yuksek tempolu 8-sahneli deterministik sinema senaryo havuzu
    scenarios = [
        {
            "title": "Gece 11'de Duran Hat ve Kaybolan Onay",
            "hook": "Saat gece on bir. Fabrika hatti durdu.",
            "cover_headline": "HAT DURDU!",
            "cover_subheadline": "WhatsApp'ta kaybolan acil onay krizi 8 saniyede nasıl biter?",
            "cta_text": "Demo için yoruma 'VELRIX' yaz",
            "first_comment": "Sizin şirkette de acil onaylar WhatsApp gruplarında kayboluyor mu? Demo için 'VELRIX' yazın!",
            "voiceover_tr": (
                "Saat gece on bir. Üretim hattı aniden durdu. Acil parça onayı altmış üç WhatsApp mesajının altında kayboldu. "
                "Her dakika binlerce lira yanıyor. Telefonlar susmuyor. Ta ki Velrix AI devreye girene kadar. "
                "Sekiz saniyede onaylandı. Hat yeniden çalıştı."
            ),
            "shots": [
                {"pixabay_query": "stressed man office night", "mood": "crisis", "caption": "SAAT GECE 11.", "hud_badge": "⚠ ACİL DURUM • HAT-3"},
                {"pixabay_query": "factory machine industrial dark", "mood": "crisis", "caption": "ÜRETİM DURDU.", "hud_badge": "DURUŞ MALİYETİ: -14.200 TL/DK"},
                {"pixabay_query": "smartphone notifications dark hand", "mood": "crisis", "caption": "63 MESAJ.", "hud_badge": "WHATSAPP • 63 OKUNMAMIŞ"},
                {"pixabay_query": "worried businessman phone call", "mood": "tension", "caption": "ONAY KAYBOLDU.", "hud_badge": "YÖNETİCİ ONAYI BEKLENİYOR"},
                {"pixabay_query": "clock ticking dark macro", "mood": "tension", "caption": "HER SANİYE ZARAR.", "hud_badge": "GECİKME: 47 DAKİKA"},
                {"pixabay_query": "futuristic purple laser technology", "mood": "reveal", "caption": "VELRIX AI DEVREDE.", "hud_badge": "✦ VELRIX AI TARAMA BAŞLADI"},
                {"pixabay_query": "digital data screen purple", "mood": "reveal", "caption": "8 SANİYEDE ONAY.", "hud_badge": "✓ YETKİ ZİNCİRİ ONAYLANDI"},
                {"pixabay_query": "confident executive smiling office", "mood": "triumph", "caption": "KAOS BİTTİ.", "hud_badge": "● HAT-3 AKTİF • %84 HIZ"},
            ],
        },
        {
            "title": "14 Tedarikçi PDF'i: 4 Saatlik Excel İşkencesi",
            "hook": "Toplantıya on dakika var. On dört teklif hâlâ Excel'de.",
            "cover_headline": "4 SAAT → 8 SN",
            "cover_subheadline": "14 tedarikçi PDF teklifini tek tıkta kıyaslayan yapay zeka.",
            "cta_text": "Demo için yoruma 'VELRIX' yaz",
            "first_comment": "Satın alma ekibiniz teklif kıyaslamak için haftada kaç saat harcıyor? Test için 'VELRIX' yazın!",
            "voiceover_tr": (
                "Toplantıya on dakika kaldı. Masada on dört farklı tedarikçi PDF'i var. "
                "Excel formülleri patladı, KDV ve vade farkları birbirine girdi. Ekip panikte. "
                "Sonra Velrix AI devreye girdi. Tüm teklifleri sekiz saniyede kıyasladı. En kârlı karar tek tıkta hazır."
            ),
            "shots": [
                {"pixabay_query": "stressed woman laptop night", "mood": "crisis", "caption": "TOPLANTIYA 10 DK.", "hud_badge": "⚠ 14 PDF BEKLİYOR"},
                {"pixabay_query": "papers documents desk mess", "mood": "crisis", "caption": "14 FARKLI PDF.", "hud_badge": "EXCEL HATA: #REF!"},
                {"pixabay_query": "typing fast keyboard stressed", "mood": "tension", "caption": "FORMÜLLER PATLADI.", "hud_badge": "GEÇEN SÜRE: 03:42:18"},
                {"pixabay_query": "business meeting tense faces", "mood": "tension", "caption": "PATRON BEKLİYOR.", "hud_badge": "YÖNETİM KURULU • ŞİMDİ"},
                {"pixabay_query": "neon purple abstract technology", "mood": "reveal", "caption": "VELRIX AI DEVREDE.", "hud_badge": "✦ 14 PDF OTOMATİK OKUNDU"},
                {"pixabay_query": "analytics dashboard dark screen", "mood": "reveal", "caption": "8 SANİYEDE KIYAS.", "hud_badge": "✓ %18,4 MALİYET AVANTAJI"},
                {"pixabay_query": "robotic arm modern factory", "mood": "triumph", "caption": "SIFIR HATA.", "hud_badge": "● TEDARİKÇİ ONAYLANDI"},
                {"pixabay_query": "happy business team office", "mood": "triumph", "caption": "KARAR HAZIR.", "hud_badge": "VELRIX AI ENTERPRISE"},
            ],
        },
    ]
    return random.choice(scenarios)


def _gemini_expressive_tts(text: str, out_wav: Path) -> tuple[Path | None, float]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and text.strip():
        tts_model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
        voice_name = os.getenv("GEMINI_TTS_VOICE", "Charon").strip() or "Charon"
        prompt = (
            "Asagidaki Turkce metni yuksek tempolu bir Netflix gerilim fragmani gibi; "
            "basta hizli, nefesli ve gergin, son iki cumlede ise tok, kendinden emin ve guclu bir ses tonuyla oku:\n\n"
            f"{text}"
        )
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{tts_model}:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}
                        },
                    },
                },
                timeout=45,
            )
            if resp.status_code == 200:
                parts = resp.json()["candidates"][0]["content"]["parts"]
                inline = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
                if inline and inline.get("data"):
                    pcm_bytes = base64.b64decode(inline["data"])
                    raw_wav = out_wav.with_suffix(".gtts.wav")
                    with wave.open(str(raw_wav), "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(24000)
                        wf.writeframes(pcm_bytes)
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", str(raw_wav),
                            "-af", "highpass=f=80,compand=attacks=0.01:decays=0.2:points=-80/-80|-22/-16|-6/-3|0/-1",
                            "-ar", str(SR), "-ac", "2", str(out_wav),
                        ],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
                    )
                    raw_wav.unlink(missing_ok=True)
                    dur = _ffprobe_duration(out_wav, default=12.0)
                    print(f"[NetflixAudio] Gemini Expressive TTS OK ({voice_name}, {dur:.2f}s)")
                    return out_wav, dur
        except Exception:
            pass

    vo, dur, _ = synthesize_voice_with_timings(text, out_wav)
    return vo, dur


def _fetch_pixabay_clip(query: str, out_mp4: Path, used_ids: set[int]) -> Path | None:
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not key:
        raise RuntimeError("PIXABAY_API_KEY tanimli degil!")

    for q in (query, "office night dark", "technology neon purple", "modern business"):
        try:
            resp = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": key, "q": q, "per_page": 12, "safesearch": "true"},
                timeout=25,
            )
            if resp.status_code != 200:
                continue
            hits = [h for h in (resp.json().get("hits") or []) if h.get("id") not in used_ids]
            if not hits:
                continue
            random.shuffle(hits)
            for hit in hits[:4]:
                vids = hit.get("videos") or {}
                cand = vids.get("medium") or vids.get("large") or vids.get("small")
                url = (cand or {}).get("url")
                if not url:
                    continue
                dl = requests.get(url, timeout=60)
                if dl.status_code == 200 and len(dl.content) > 80_000:
                    out_mp4.write_bytes(dl.content)
                    used_ids.add(int(hit["id"]))
                    return out_mp4
        except Exception:
            continue
    return None


def _render_shot_overlay(caption: str, hud_badge: str, mood: str, out_png: Path) -> Path:
    """4K goruntunun ustune canli viral HUD bildirimi + sinematik altyazi katmani cizer."""
    pal = load_brand()["visual_identity"]["palette"]
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 1) Ust Canli Viral HUD Rozeti (WhatsApp / Kriz / Velrix AI)
    if hud_badge.strip():
        is_crisis = mood in {"crisis", "tension"}
        border_col = (248, 113, 113, 235) if is_crisis else hex_to_rgb(pal["purple_glow"]) + (245,)
        bg_col = (38, 10, 18, 215) if is_crisis else (20, 8, 42, 222)
        txt_col = (254, 202, 202, 255) if is_crisis else (233, 213, 255, 255)
        f_hud = load_font(34, bold=True)
        bb = d.textbbox((0, 0), hud_badge.upper(), font=f_hud)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw = min(w - 140, tw + 76)
        px = (w - pw) // 2
        py = 230
        d.rounded_rectangle([px, py, px + pw, py + 76], radius=24, fill=bg_col, outline=border_col, width=3)
        d.text(((w - tw) // 2, py + 19), hud_badge.upper(), fill=txt_col, font=f_hud)

    # 2) Alt Sinematik Power-Word Altyazi (TikTok/Reels guvenli alani)
    if caption.strip():
        f_cap = load_font(78, bold=True)
        lines = wrap_text(d, caption.upper(), f_cap, w - 150)[:2]
        y = int(h * 0.67) - (len(lines) * 46)
        glow_col = (239, 68, 68, 220) if mood == "crisis" else hex_to_rgb(pal["purple_glow"]) + (230,)
        for line in lines:
            bb = d.textbbox((0, 0), line, font=f_cap)
            lw = bb[2] - bb[0]
            x = (w - lw) // 2
            d.text((x + 5, y + 7), line, fill=(0, 0, 0, 240), font=f_cap)
            d.text((x, y + 3), line, fill=glow_col, font=f_cap)
            d.text((x, y), line, fill=(255, 255, 255, 255), font=f_cap)
            y += 92

    img.save(out_png, "PNG")
    return out_png


def render_netflix_commercial(out_mp4: Path, script_override: dict[str, Any] | None = None) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")
    intel = _load_agency_intel()
    script = script_override or _generate_viral_cinema_script(intel)
    shots = (script.get("shots") or [])[:8]

    with tempfile.TemporaryDirectory(prefix="velrix_viral_v2_") as td:
        tmp = Path(td)
        vo_wav, vo_dur = _gemini_expressive_tts(script.get("voiceover_tr", ""), tmp / "vo.wav")
        body_dur = max(11.2, min(16.8, vo_dur + 0.45))
        shot_dur = round(body_dur / len(shots), 2)
        outro_dur = 2.3
        total_dur = body_dur + outro_dur

        used_ids: set[int] = set()
        norm_clips: list[Path] = []
        overlays: list[tuple[float, float, str, str, str]] = []
        sfx_events: list[tuple[float, str]] = [(0.04, "boom")]

        for idx, sh in enumerate(shots):
            mood = str(sh.get("mood") or "tension").lower()
            print(f"[ViralV2] Sahne {idx+1}/{len(shots)} ({mood}): {sh.get('pixabay_query')}")
            raw_clip = _fetch_pixabay_clip(sh.get("pixabay_query", "office night"), tmp / f"raw_{idx}.mp4", used_ids)
            if not raw_clip:
                raise RuntimeError(f"Pixabay video indirilemedi: {sh.get('pixabay_query')}")
            clip_len = _ffprobe_duration(raw_clip, default=4.0)
            start_at = max(0.0, min(clip_len - shot_dur - 0.15, 0.5))
            nc = tmp / f"shot_{idx}.mp4"

            # Krizde elde kamera sarsintisi + sert kontrast; Velrix'te metalik koyu mor isik
            if mood == "crisis":
                motion = "scale=1160:2062:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2+sin(t*24)*10':'(ih-oh)/2+cos(t*19)*8'"
                grade = "eq=contrast=1.20:saturation=0.85:brightness=-0.06,colorbalance=rs=0.07:bs=0.03:rm=0.05"
            elif mood == "reveal":
                motion = "scale=1140:2026:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2':'(ih-oh)/2'"
                grade = "eq=contrast=1.18:saturation=1.12:brightness=-0.02,colorbalance=bs=0.14:rs=0.07:bm=0.11:rm=0.05"
            else:
                motion = "scale=1120:1992:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2+sin(t*6)*4':'(ih-oh)/2'"
                grade = "eq=contrast=1.14:saturation=0.95:brightness=-0.04,colorbalance=bs=0.09:rs=0.04:bm=0.06:rm=0.03"

            vf = f"{motion},fps=30,{grade},noise=alls=5:allf=t+u,vignette=PI/4,fade=t=in:st=0:d=0.08,format=yuv420p"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", f"{start_at:.2f}", "-i", str(raw_clip),
                    "-t", f"{shot_dur:.2f}", "-vf", vf,
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(nc),
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            norm_clips.append(nc)
            t0 = idx * shot_dur
            overlays.append((t0 + 0.06, t0 + shot_dur - 0.06, str(sh.get("caption") or ""), str(sh.get("hud_badge") or ""), mood))
            if mood == "crisis" and idx in {1, 2}:
                sfx_events.append((t0 + 0.05, "ping"))
            elif mood == "reveal" and idx == len(shots) - 3:
                sfx_events.append((t0, "whoosh"))
                sfx_events.append((t0 + 0.18, "boom"))
            elif mood == "triumph" and idx == len(shots) - 1:
                sfx_events.append((t0 + 0.05, "chime"))
            elif idx > 0 and idx % 2 == 0:
                sfx_events.append((t0, "boom"))

        outro_png = render_outro_card(script.get("cta_text") or "Demo için yoruma 'VELRIX' yaz", tmp / "outro.png")
        outro_mp4 = tmp / "outro.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "30", "-loop", "1", "-t", f"{outro_dur:.2f}", "-i", str(outro_png),
                "-vf", "fade=t=in:st=0:d=0.2,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(outro_mp4),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        norm_clips.append(outro_mp4)
        sfx_events.append((body_dur - 0.08, "boom"))

        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        mixed_wav = mix_commercial_audio(vo_wav, total_dur, sfx_events, tmp / "mixed.wav", tmp)

        wm_png = tmp / "wm.png"
        Image.open(ensure_velrix_emblem()).convert("RGBA").resize((104, 104), Image.Resampling.LANCZOS).save(wm_png, "PNG")
        inputs = ["-i", str(stitched), "-i", str(wm_png), "-i", str(mixed_wav)]
        filters = ["[0:v][1:v]overlay=W-w-44:68[v0]"]
        cur_v = "v0"
        inp_i = 3
        for c_idx, (t0, t1, cap, hud, mood) in enumerate(overlays):
            op = _render_shot_overlay(cap, hud, mood, tmp / f"ov_{c_idx}.png")
            inputs.extend(["-i", str(op)])
            nxt = f"v{c_idx + 1}"
            filters.append(f"[{cur_v}][{inp_i}:v]overlay=0:0:enable='between(t,{t0:.2f},{t1:.2f})'[{nxt}]")
            cur_v = nxt
            inp_i += 1

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", *inputs,
                "-filter_complex", ";".join(filters),
                "-map", f"[{cur_v}]", "-map", "2:a",
                "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

    qa = evaluate_video(out_mp4, script)
    return {"video": str(out_mp4), "script": script, "qa": qa}


if __name__ == "__main__":
    out = Path("output/studio_preview/Velrix_Viral_Cinema_V2.mp4")
    res = render_netflix_commercial(out)
    qa = res["qa"]
    tech = qa.get("tech") or {}
    print(f"[ViralCinemaV2] OK | {tech.get('duration')}s | {tech.get('size_kb')}KB | QA={qa.get('score')}/10 ({'PASS' if qa.get('passed') else 'FAIL'})")
    print(f"  Video: {out.resolve()}")