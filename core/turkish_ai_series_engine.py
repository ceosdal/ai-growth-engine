from __future__ import annotations

import asyncio
import json
import os
import random
import shutil
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any
import requests
from PIL import Image, ImageDraw

from core.cinema_audio import SR, _ffprobe_duration, mix_commercial_audio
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

SERIES_STATE_FILE = Path("data/series_state.json")


def _next_episode_number(increment: bool = False) -> int:
    state = {"episode": 0}
    if SERIES_STATE_FILE.exists():
        try:
            state = json.loads(SERIES_STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    ep = int(state.get("episode", 0)) + 1
    if increment:
        SERIES_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        SERIES_STATE_FILE.write_text(json.dumps({"episode": ep}, indent=2), encoding="utf-8")
    return ep


def _generate_episode_script(episode_num: int) -> dict[str, Any]:
    radar = json.loads(RADAR_FILE.read_text(encoding="utf-8")) if RADAR_FILE.exists() else run_viral_radar()
    live_trends = [x.get("title", "") for x in (radar.get("top_live_signals") or [])[:3] if x.get("title")]

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and api_key.startswith("AIza"):
        model = os.getenv("GEMINI_SCRIPT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        prompt = f"""
Sen Turkiye'de milyonlarca izlenen viral yapay zeka komedi/gerilim dizisi 'MESAI SAVASLARI'nin senaristisin.
Bolum No: {episode_num}
Gunun Turkiye Gundemi: {live_trends}

Kurallar:
- Ilk 0.5 saniyede PATRON bagirarak veya absurt bir istekle girsin. Reklam gibi BASLAMASIN!
- 2 karakter atissin: "PATRON" (sinirli, sabirsiz, klasik Turk patronu) ve "CAN" (uykusuz ama zeki muhendis/calisan).
- Tam 5 kisa, vurucu, komik replik (her replik 5-11 kelime).
- 4. replikte CAN gizlice Velrix AI'i acip 8 saniyede isi bitirsin, 5. replikte PATRON soka girsin.
- Her sahne icin cinematic 3D/Pixar-meets-Netflix tarzinda INGILIZCE gorsel promptu yaz (NO text, NO letters, vertical 9:16).

Sadece JSON don:
{{
  "series_name": "MESAİ SAVAŞLARI",
  "episode_num": {episode_num},
  "title": "Kisa komik bolum adi",
  "cta_text": "Bölüm {episode_num + 1} için takip et • Demo: 'VELRIX' yaz",
  "first_comment": "Sizin patron da mesai bitimine 5 dk kala iş veriyor mu? 😅 Demo için 'VELRIX' yaz!",
  "lines": [
    {{"speaker": "PATRON", "mood": "angry", "text": "...", "visual_prompt": "..."}}
  ]
}}
"""
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.92},
                },
                timeout=35,
            )
            if resp.status_code == 200:
                parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                if parsed.get("lines") and len(parsed["lines"]) >= 4:
                    print(f"[SeriesBrain] Gemini Bolum {episode_num} senaryosu OK")
                    return parsed
        except Exception as exc:
            print(f"[SeriesBrain] Gemini fallback: {exc}")

    # Milyonluk Turk ofis/fabrika kara mizah bolum havuzu
    episodes = [
        {
            "series_name": "MESAİ SAVAŞLARI",
            "episode_num": episode_num,
            "title": "Mesaiye 5 Kala 14 Teklif Krizi",
            "cta_text": f"Bölüm {episode_num + 1} için takip et • Demo: 'VELRIX' yaz",
            "first_comment": "Cuma 17:55'te gelen o acil iş... Sizin ofiste de böyle mi? 😅 Demo için 'VELRIX' yazın!",
            "lines": [
                {
                    "speaker": "PATRON",
                    "mood": "angry",
                    "text": "Can! On dört tedarikçi PDF'ini on dakikaya kıyasla, yoksa bu gece çıkış yok!",
                    "visual_prompt": "Cinematic Netflix drama shot, furious Turkish male boss in dark suit slamming wooden desk in moody night office, dramatic red rim lighting, intense facial expression, ultra realistic 4k film still, vertical 9:16, no text",
                },
                {
                    "speaker": "CAN",
                    "mood": "panic",
                    "text": "Abi saat akşam altı, dört saatlik Excel işi bu, çayım bile soğudu!",
                    "visual_prompt": "Cinematic comedy drama shot, exhausted young Turkish engineer at desk buried in towering paper folders holding a traditional Turkish tulip tea glass, sweating, dramatic dark office lighting, ultra realistic 4k film still, vertical 9:16, no text",
                },
                {
                    "speaker": "PATRON",
                    "mood": "angry",
                    "text": "Bahane değil çözüm istiyorum! En kârlı teklif masamda olacak!",
                    "visual_prompt": "Close up dramatic cinema shot of angry Turkish boss pointing finger intensely, dark moody office shadows, high contrast film grain, realistic 4k, vertical 9:16, no text",
                },
                {
                    "speaker": "CAN",
                    "mood": "velrix",
                    "text": "Tamam abi sakin ol... Velrix AI'a attım, sekiz saniyede en kârlısını çıkardı bile!",
                    "visual_prompt": "Cinematic futuristic shot, confident smiling young Turkish engineer illuminated by glowing metallic dark purple and violet holographic data interface in dark modern office, cool amethyst rim light, 4k movie still, vertical 9:16, no text",
                },
                {
                    "speaker": "PATRON",
                    "mood": "shock",
                    "text": "Sekiz saniye mi?! Çayını tazele koçum, erken çıkıyorsun!",
                    "visual_prompt": "Cinematic comedy shot, shocked Turkish boss staring wide-eyed at glowing purple laptop screen with jaw dropped in awe, dramatic purple glow on face, ultra realistic 4k film still, vertical 9:16, no text",
                },
            ],
        },
        {
            "series_name": "MESAİ SAVAŞLARI",
            "episode_num": episode_num,
            "title": "WhatsApp'ta Kaybolan Fabrika Onayı",
            "cta_text": f"Bölüm {episode_num + 1} için takip et • Demo: 'VELRIX' yaz",
            "first_comment": "Fabrika grubunda kaybolan onaylar yüzünden başınız yandı mı? 😅 Demo için 'VELRIX' yazın!",
            "lines": [
                {
                    "speaker": "PATRON",
                    "mood": "angry",
                    "text": "Üçüncü hat bir saattir duruyor! Onay mesajımı görmedin mi sen?!",
                    "visual_prompt": "Cinematic thriller shot inside dark modern industrial factory, furious Turkish factory director shouting into smartphone, flashing red warning lights in background, ultra realistic 4k film still, vertical 9:16, no text",
                },
                {
                    "speaker": "CAN",
                    "mood": "panic",
                    "text": "Abi WhatsApp grubuna altmış üç tane günaydın çiçeği atmışlar, onay arada kaybolmuş!",
                    "visual_prompt": "Cinematic comedy shot, stressed young Turkish factory engineer staring at smartphone in disbelief inside dim factory floor, sweat on forehead, ultra realistic 4k movie still, vertical 9:16, no text",
                },
                {
                    "speaker": "CAN",
                    "mood": "velrix",
                    "text": "Neyse ki Velrix AI'ı kurduk. Yetki zinciri sekiz saniyede onayladı, hat çalışıyor!",
                    "visual_prompt": "Sleek cinematic shot, calm smiling Turkish engineer tapping glowing metallic dark purple tablet as futuristic factory robotic arms restart smoothly behind him, purple rim lighting, 4k film still, vertical 9:16, no text",
                },
                {
                    "speaker": "PATRON",
                    "mood": "shock",
                    "text": "Vay be... WhatsApp grubunu hemen sessize alıyorum!",
                    "visual_prompt": "Cinematic comedy close up, stunned Turkish boss smiling in disbelief holding phone with glowing amethyst light reflection on face, 4k movie still, vertical 9:16, no text",
                },
            ],
        },
    ]
    return episodes[(episode_num - 1) % len(episodes)]


async def _tts_line_async(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def _synth_character_line(speaker: str, mood: str, text: str, out_wav: Path) -> tuple[Path, float]:
    """Iki farkli Turkce karakter sesi (Kalin sinirli Patron vs Dinamik genc Calisan) uretir."""
    if speaker.upper() == "PATRON":
        voice = "tr-TR-AhmetNeural"
        rate = "+13%" if mood == "angry" else "+8%"
        pitch = "-14Hz" if mood == "angry" else "-8Hz"
    else:
        voice = "tr-TR-EmelNeural" if os.getenv("VELRIX_CAN_FEMALE", "0") == "1" else "tr-TR-AhmetNeural"
        rate = "+16%" if mood == "panic" else "+11%"
        pitch = "+14Hz" if mood == "panic" else "+7Hz"

    raw_mp3 = out_wav.with_suffix(".mp3")
    asyncio.run(_tts_line_async(text, voice, rate, pitch, raw_mp3))

    # Bas ve son sessizlikleri kirp ki diyalog jilet gibi hizli aksin
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_mp3),
            "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-42dB,areverse,highpass=f=85,compand=attacks=0.01:decays=0.16:points=-80/-80|-22/-16|-6/-3|0/-1",
            "-ar", str(SR), "-ac", "2", str(out_wav),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    raw_mp3.unlink(missing_ok=True)
    dur = _ffprobe_duration(out_wav, default=2.6)
    return out_wav, dur


def _fetch_ai_character_image(prompt: str, out_jpg: Path, seed: int) -> Path:
    """Hizli AI gorsel (18 sn limit); yavassa aninda Pixabay sinematik gorseline duser."""
    encoded = urllib.parse.quote(prompt[:220], safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&nologo=true&seed={seed}&model=flux"
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=18)
        if resp.status_code == 200 and len(resp.content) > 20_000 and resp.headers.get("content-type", "").startswith("image"):
            out_jpg.write_bytes(resp.content)
            return out_jpg
    except Exception:
        pass

    px_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if px_key:
        q = "purple futuristic technology" if "purple" in prompt.lower() else ("angry businessman office" if "boss" in prompt.lower() else "stressed office worker night")
        try:
            r = requests.get("https://pixabay.com/api/", params={"key": px_key, "q": q, "image_type": "photo", "orientation": "vertical", "per_page": 10}, timeout=12)
            hits = (r.json().get("hits") or []) if r.status_code == 200 else []
            if hits:
                img_url = random.choice(hits[:6]).get("largeImageURL")
                if img_url:
                    dl = requests.get(img_url, timeout=15)
                    if dl.status_code == 200 and len(dl.content) > 15_000:
                        out_jpg.write_bytes(dl.content)
                        return out_jpg
        except Exception:
            pass

    im = Image.new("RGB", (768, 1344), (14, 7, 28))
    im.save(out_jpg, "JPEG", quality=92)
    return out_jpg


def _render_dialogue_overlay(series_name: str, ep_num: int, speaker: str, mood: str, text: str, out_png: Path) -> Path:
    pal = load_brand()["visual_identity"]["palette"]
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 1) Ust Netflix-tarzi Dizi Bolum Rozeti (Sol ust)
    f_ep = load_font(30, bold=True)
    ep_txt = f"{series_name}  •  BÖLÜM {ep_num}"
    eb = d.textbbox((0, 0), ep_txt, font=f_ep)
    ew = (eb[2] - eb[0]) + 52
    d.rounded_rectangle([44, 76, 44 + ew, 138], radius=20, fill=(14, 6, 28, 215), outline=hex_to_rgb(pal["purple_glow"]) + (220,), width=3)
    d.text((70, 91), ep_txt, fill=(245, 208, 254, 255), font=f_ep)

    # 2) Karakter Konusma Rozeti + Vurucu Turkce Altyazi (TikTok/Reels guvenli alani)
    is_boss = speaker.upper() == "PATRON"
    if mood == "velrix":
        badge_bg, badge_border = hex_to_rgb(pal["purple_metallic"]) + (245,), (233, 213, 255, 255)
        badge_txt = "⚡ CAN • VELRIX AI"
    elif is_boss:
        badge_bg, badge_border = (185, 28, 28, 240), (254, 202, 202, 255)
        badge_txt = "🔥 PATRON"
    else:
        badge_bg, badge_border = (30, 41, 59, 235), (148, 163, 184, 255)
        badge_txt = "😅 CAN (MÜHENDİS)"

    f_spk = load_font(34, bold=True)
    sb = d.textbbox((0, 0), badge_txt, font=f_spk)
    sw = (sb[2] - sb[0]) + 56
    sy = int(h * 0.61)
    d.rounded_rectangle([(w - sw) // 2, sy, (w + sw) // 2, sy + 64], radius=18, fill=badge_bg, outline=badge_border, width=3)
    d.text(((w - (sb[2] - sb[0])) // 2, sy + 14), badge_txt, fill=(255, 255, 255, 255), font=f_spk)

    f_sub = load_font(62, bold=True)
    lines = wrap_text(d, text, f_sub, w - 130)[:3]
    y = sy + 88
    for line in lines:
        bb = d.textbbox((0, 0), line, font=f_sub)
        lw = bb[2] - bb[0]
        x = (w - lw) // 2
        # Kalin siyah sinema konturu (her arka planda jilet gibi okunur)
        for ox, oy in ((-4, -4), (4, -4), (-4, 4), (4, 4), (0, 6)):
            d.text((x + ox, y + oy), line, fill=(0, 0, 0, 245), font=f_sub)
        txt_col = (245, 208, 254, 255) if mood == "velrix" else (255, 255, 255, 255)
        d.text((x, y), line, fill=txt_col, font=f_sub)
        y += 76

    img.save(out_png, "PNG")
    return out_png


def render_turkish_ai_episode(out_mp4: Path, increment_state: bool = False) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")

    ep_num = _next_episode_number(increment=increment_state)
    script = _generate_episode_script(ep_num)
    lines = script["lines"]

    with tempfile.TemporaryDirectory(prefix="velrix_series_") as td:
        tmp = Path(td)
        line_wavs: list[Path] = []
        line_durs: list[float] = []
        scene_clips: list[Path] = []
        overlays: list[tuple[float, float, Path]] = []
        sfx_events: list[tuple[float, str]] = [(0.02, "boom")]

        cursor = 0.0
        gap = 0.14
        seed_base = random.randint(1000, 99999)

        for idx, ln in enumerate(lines):
            spk = str(ln.get("speaker") or "CAN")
            mood = str(ln.get("mood") or "panic")
            txt = str(ln.get("text") or "")
            vprompt = str(ln.get("visual_prompt") or "cinematic dark office")

            print(f"[AISeries] Bolum {ep_num} | Sahne {idx+1}/{len(lines)} ({spk}): AI karakter + dublaj uretiliyor...")
            wav_p, dur = _synth_character_line(spk, mood, txt, tmp / f"vo_{idx}.wav")
            clip_dur = round(dur + gap, 2)
            line_wavs.append(wav_p)
            line_durs.append(clip_dur)

            img_p = _fetch_ai_character_image(vprompt, tmp / f"char_{idx}.jpg", seed_base + idx * 17)
            sc_mp4 = tmp / f"scene_{idx}.mp4"
            frames = max(18, int(round(clip_dur * 30)))

            # Karakter ruh haline gore dinamik kamera fizigi (zoom-punch / sarsinti / mor parilti)
            if mood == "angry":
                motion = f"scale=1240:2204:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2+sin(t*28)*12':'(ih-oh)/2+cos(t*22)*9'"
                grade = "eq=contrast=1.18:saturation=1.08,colorbalance=rs=0.06:rm=0.04"
            elif mood == "velrix":
                motion = f"scale=1200:2134:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2+sin(t*2.2)*26':'(ih-oh)/2-t*14'"
                grade = "eq=contrast=1.16:saturation=1.14,colorbalance=bs=0.14:rs=0.07:bm=0.10"
            else:
                motion = f"scale=1200:2134:force_original_aspect_ratio=increase,crop=1080:1920:'(iw-ow)/2+sin(t*3.0)*18':'(ih-oh)/2+cos(t*2.4)*14'"
                grade = "eq=contrast=1.12:saturation=1.02,colorbalance=bs=0.06:rs=0.03"

            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-t", f"{clip_dur:.2f}", "-i", str(img_p),
                    "-vf", f"{motion},fps=30,{grade},vignette=PI/4,format=yuv420p",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(sc_mp4),
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            scene_clips.append(sc_mp4)

            ov_p = _render_dialogue_overlay(script.get("series_name", "MESAİ SAVAŞLARI"), ep_num, spk, mood, txt, tmp / f"ov_{idx}.png")
            overlays.append((cursor + 0.03, cursor + clip_dur - 0.03, ov_p))

            if mood == "velrix":
                sfx_events.append((cursor, "whoosh"))
                sfx_events.append((cursor + 0.15, "chime"))
            elif mood == "angry" and idx > 0:
                sfx_events.append((cursor, "boom"))
            elif mood == "panic":
                sfx_events.append((cursor + 0.04, "ping"))

            cursor += clip_dur

        # Tum karakter repliklerini zamanli tek dublaj kanalinda birlestir
        body_dur = cursor
        outro_dur = 2.4
        total_dur = body_dur + outro_dur

        vo_inputs: list[str] = []
        vo_filters: list[str] = []
        vo_labels: list[str] = []
        t_off = 0.0
        for i, (wp, ld) in enumerate(zip(line_wavs, line_durs)):
            vo_inputs.extend(["-i", str(wp)])
            ms = int(round(t_off * 1000))
            vo_filters.append(f"[{i}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f}[v{i}]")
            vo_labels.append(f"[v{i}]")
            t_off += ld

        merged_vo = tmp / "merged_vo.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", *vo_inputs,
                "-filter_complex", ";".join(vo_filters) + f";{''.join(vo_labels)}amix=inputs={len(vo_labels)}:duration=first:normalize=0,atrim=0:{total_dur:.3f}[vo]",
                "-map", "[vo]", "-ar", str(SR), "-ac", "2", str(merged_vo),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        # Resmi tam logolu Outro karti
        outro_png = render_outro_card(script.get("cta_text") or "Bölüm 2 için takip et • 'VELRIX' yaz", tmp / "outro.png")
        outro_mp4 = tmp / "outro.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "30", "-loop", "1", "-t", f"{outro_dur:.2f}", "-i", str(outro_png),
                "-vf", "fade=t=in:st=0:d=0.2,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(outro_mp4),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        scene_clips.append(outro_mp4)
        sfx_events.append((body_dur - 0.08, "boom"))

        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in scene_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        mixed_wav = mix_commercial_audio(merged_vo, total_dur, sfx_events, tmp / "mixed.wav", tmp)

        # Resmi amblem + karakter altyazilari + final miks
        wm_png = tmp / "wm.png"
        Image.open(ensure_velrix_emblem()).convert("RGBA").resize((104, 104), Image.Resampling.LANCZOS).save(wm_png, "PNG")
        inputs = ["-i", str(stitched), "-i", str(wm_png), "-i", str(mixed_wav)]
        filters = ["[0:v][1:v]overlay=W-w-44:68[v0]"]
        cur_v = "v0"
        inp_i = 3
        for idx, (t0, t1, ov_p) in enumerate(overlays):
            inputs.extend(["-i", str(ov_p)])
            nxt = f"v{idx + 1}"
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
    return {"video": str(out_mp4), "episode": ep_num, "script": script, "qa": qa}


if __name__ == "__main__":
    out = Path("output/studio_preview/Velrix_Mesai_Savaslari_Bolum1.mp4")
    res = render_turkish_ai_episode(out, increment_state=False)
    qa = res["qa"]
    tech = qa.get("tech") or {}
    print(f"[AISeries] OK | Bolum {res['episode']} | {tech.get('duration')}s | {tech.get('size_kb')}KB | QA={qa.get('score')}/10")
    print(f"  Video: {out.resolve()}")