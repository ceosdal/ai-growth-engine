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
from PIL import Image, ImageDraw, ImageFilter

from core.cinema_audio import SR, _ffprobe_duration
from core.qa_gate import evaluate_video
from core.velrix_brand_renderer import (
    ensure_velrix_emblem,
    load_font,
    render_outro_card,
    wrap_text,
)
from core.viral_intelligence import OUT_FILE as RADAR_FILE, run_viral_radar

VAULT_DIR = Path("flow_vault")
MUSIC_DIR = VAULT_DIR / "music"
STATE_FILE = Path("data/flow_vault_state.json")
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
STAGES = ["01_kriz", "02_kaos", "03_velrix", "04_final"]


def _has_audio_stream(path: Path) -> bool:
    if not shutil.which("ffprobe"):
        return False
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    return "audio" in (res.stdout or "").lower()


def _load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"episode": 0, "recent_combos": []}


def _save_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _pick_vault_clips(recent_combos: list[str]) -> list[tuple[str, Path]]:
    pools: dict[str, list[Path]] = {}
    for st in STAGES:
        folder = VAULT_DIR / st
        clips = sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS]) if folder.exists() else []
        if not clips:
            raise RuntimeError(f"flow_vault/{st} klasoru bos! En az 1 .mp4 ekleyin.")
        pools[st] = clips

    for _ in range(16):
        picked = [(st, random.choice(pools[st])) for st in STAGES]
        sig = "|".join(p.name for _, p in picked)
        if sig not in recent_combos[-16:]:
            return picked
    return [(st, random.choice(pools[st])) for st in STAGES]


def _pick_real_music() -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    tracks = sorted([p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS])
    return random.choice(tracks) if tracks else None


def _generate_script(ep_num: int) -> dict[str, Any]:
    radar = json.loads(RADAR_FILE.read_text(encoding="utf-8")) if RADAR_FILE.exists() else run_viral_radar()
    trends = [x.get("title", "") for x in (radar.get("top_live_signals") or [])[:4] if x.get("title")]

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        model = os.getenv("GEMINI_SCRIPT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        prompt = f"""
Turkiye Instagram Reels ve TikTok kesfetini patlatacak, ultra dogal ve komik 12 saniyelik 'MESAI SAVASLARI' dizisi bolumu yaz.
Bolum: {ep_num} | Gundem ilhami: {trends}
Kurallar:
- Reklam dili KESINLIKLE YASAK. Samimi, gercekci Turk ofis/fabrika dili kullan.
- 4 kisa sahne, her sahnede 6-9 kelimelik vurucu tek replik:
  1) PATRON: Mesai bitimine 5 kala imkansiz acil is
  2) CAN: Calisanin panik / yorgun ic sesi
  3) CAN: Gizlice Velrix AI'a atip 8 saniyede cozmesi
  4) PATRON: Soka girip erken cikis vermesi

Sadece JSON don:
{{
  "title": "Kisa merak basligi",
  "cta_text": "Demo için 'VELRIX' yaz",
  "first_comment": "Sizin ofiste de böyle mi? 😅 Demo için 'VELRIX' yazın.",
  "acts": [
    {{"speaker": "PATRON", "tone": "sinirli, gergin ve aceleci", "text": "..."}},
    {{"speaker": "CAN", "tone": "yorgun, bıkkın ve hafif alaycı iç ses", "text": "..."}},
    {{"speaker": "CAN", "tone": "sakin, özgüvenli ve havalı", "text": "..."}},
    {{"speaker": "PATRON", "tone": "şaşkın ve etkilenmiş", "text": "..."}}
  ]
}}
"""
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
                },
                timeout=30,
            )
            if resp.status_code == 200:
                parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                if parsed.get("acts") and len(parsed["acts"]) == 4:
                    print(f"[GeminiScript] Bolum {ep_num} senaryosu OK")
                    return parsed
            else:
                print(f"[GeminiScript] HTTP {resp.status_code}: {resp.text[:160]}")
        except Exception as exc:
            print(f"[GeminiScript] Hata: {exc}")

    return {
        "title": "Cuma 17:55'te Gelen 14 Tedarikçi Teklifi",
        "cta_text": "Demo için 'VELRIX' yaz",
        "first_comment": "Cuma 17:55'te gelen o acil iş... Sizin ofiste de böyle mi? 😅 Demo için 'VELRIX' yazın.",
        "acts": [
            {"speaker": "PATRON", "tone": "sinirli, gergin ve aceleci", "text": "On dört tedarikçi PDF'ini on dakikaya kıyasla, yoksa çıkış yok!"},
            {"speaker": "CAN", "tone": "yorgun, bıkkın ve hafif alaycı iç ses", "text": "Dört saatlik Excel işi bu, çayım bile soğudu..."},
            {"speaker": "CAN", "tone": "sakin, özgüvenli ve havalı", "text": "Sakin ol, Velrix AI'a attım. Sekiz saniyede en kârlısı hazır."},
            {"speaker": "PATRON", "tone": "şaşkın ve etkilenmiş", "text": "Sekiz saniye mi? Çayını tazele koçum, erken çıkıyorsun!"},
        ],
    }


def _gemini_acting_tts(speaker: str, tone: str, text: str, out_wav: Path) -> tuple[Path | None, float]:
    """Gemini Flash TTS ile gercek insan oyunculuklu Turkce ses uretir."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, 0.0

    tts_model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
    voice_name = "Charon" if speaker.upper() == "PATRON" else "Puck"
    prompt = f"Asagidaki Turkce repligi dogal bir dizi oyuncusu gibi, {tone} bir tonda, akici ve gercekci oku:\n\n{text}"

    try:
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{tts_model}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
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
                raw_wav = out_wav.with_suffix(".raw.wav")
                with wave.open(str(raw_wav), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(pcm_bytes)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", str(raw_wav),
                        "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-40dB,areverse,highpass=f=75",
                        "-ar", str(SR), "-ac", "2", str(out_wav),
                    ],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
                )
                raw_wav.unlink(missing_ok=True)
                dur = _ffprobe_duration(out_wav, default=2.5)
                print(f"[GeminiTTS] OK ({speaker}/{voice_name}, {dur:.2f}s)")
                return out_wav, dur
        else:
            print(f"[GeminiTTS] HTTP {resp.status_code}: {resp.text[:180]}")
    except Exception as exc:
        print(f"[GeminiTTS] Hata: {exc}")
    return None, 0.0


def _render_minimal_subtitle(text: str, out_png: Path) -> Path:
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    font = load_font(54, bold=True)
    lines = wrap_text(d, text, font, w - 180)[:3]
    line_h = 68
    y0 = int(h * 0.72) - (len(lines) * line_h // 2)

    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    y = y0
    for line in lines:
        bb = d.textbbox((0, 0), line, font=font)
        x = (w - (bb[2] - bb[0])) // 2
        sd.text((x, y + 4), line, fill=(0, 0, 0, 230), font=font)
        y += line_h
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    img = Image.alpha_composite(img, shadow)
    d = ImageDraw.Draw(img)

    y = y0
    for line in lines:
        bb = d.textbbox((0, 0), line, font=font)
        x = (w - (bb[2] - bb[0])) // 2
        d.text((x, y + 2), line, fill=(0, 0, 0, 180), font=font)
        d.text((x, y), line, fill=(255, 255, 255, 252), font=font)
        y += line_h

    img.save(out_png, "PNG")
    return out_png


def render_flow_vault_episode(out_mp4: Path, increment_state: bool = False) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")

    state = _load_state()
    ep_num = int(state.get("episode", 0)) + 1
    picked = _pick_vault_clips(state.get("recent_combos") or [])
    script = _generate_script(ep_num)
    acts = script["acts"]

    with tempfile.TemporaryDirectory(prefix="velrix_gemini_tts_") as td:
        tmp = Path(td)
        norm_clips: list[Path] = []
        vo_tracks: list[tuple[Path, float]] = []
        overlays: list[tuple[float, float, Path]] = []

        cursor = 0.0
        for idx, ((stage, clip_path), act) in enumerate(zip(picked, acts)):
            vo_p, vo_dur = _gemini_acting_tts(act["speaker"], act["tone"], act["text"], tmp / f"vo_{idx}.wav")
            raw_dur = _ffprobe_duration(clip_path, default=4.0)
            name_low = clip_path.name.lower()
            trim_start = 1.35 if ("exhausted_engineer" in name_low or "6278db2f" in name_low) else 0.05
            avail = max(1.8, raw_dur - trim_start - 0.04)
            clip_dur = round(min(avail, max(2.2, vo_dur + 0.18)) if vo_p else min(avail, 2.7), 2)

            nc = tmp / f"act_{idx}.mp4"
            vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p"
            if _has_audio_stream(clip_path):
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-t", f"{clip_dur:.2f}", "-vf", vf,
                    "-af", f"aresample={SR},volume=0.55", "-ac", "2", "-ar", str(SR),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-f", "lavfi", "-t", f"{clip_dur:.2f}", "-i", f"anullsrc=r={SR}:cl=stereo",
                    "-t", f"{clip_dur:.2f}", "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            norm_clips.append(nc)

            if vo_p:
                vo_tracks.append((vo_p, cursor + 0.04))

            ov_p = _render_minimal_subtitle(str(act["text"]), tmp / f"ov_{idx}.png")
            overlays.append((cursor + 0.04, cursor + clip_dur - 0.04, ov_p))
            cursor += clip_dur

        outro_dur = 1.8
        outro_png = render_outro_card(script.get("cta_text") or "Demo için 'VELRIX' yaz", tmp / "outro.png")
        outro_mp4 = tmp / "outro.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "30", "-loop", "1", "-t", f"{outro_dur:.2f}", "-i", str(outro_png),
                "-f", "lavfi", "-t", f"{outro_dur:.2f}", "-i", f"anullsrc=r={SR}:cl=stereo",
                "-map", "0:v:0", "-map", "1:a:0",
                "-vf", "fade=t=in:st=0:d=0.2,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-c:a", "aac", "-b:a", "192k", str(outro_mp4),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        norm_clips.append(outro_mp4)
        total_dur = cursor + outro_dur

        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        # Final ses miksi: Flow gercek ortam sesi + Gemini gercek oyuncu sesi (+ varsa gercek .mp3)
        a_inputs: list[str] = ["-i", str(stitched)]
        a_filters: list[str] = [f"[0:a]atrim=0:{total_dur:.3f},volume=0.85[nat]"]
        mix_lbls = ["[nat]"]
        ai = 1

        for vp, off in vo_tracks:
            ms = max(0, int(round(off * 1000)))
            a_inputs.extend(["-i", str(vp)])
            a_filters.append(f"[{ai}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f},volume=1.35[vo{ai}]")
            mix_lbls.append(f"[vo{ai}]")
            ai += 1

        real_music = _pick_real_music()
        if real_music:
            a_inputs.extend(["-stream_loop", "-1", "-i", str(real_music)])
            a_filters.append(
                f"[{ai}:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume=0.22,"
                f"afade=t=in:st=0:d=0.25,afade=t=out:st={max(0.4, total_dur - 0.5):.3f}:d=0.5[mus]"
            )
            mix_lbls.append("[mus]")

        final_wav = tmp / "final_audio.wav"
        a_filters.append(
            f"{''.join(mix_lbls)}amix=inputs={len(mix_lbls)}:duration=first:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=9,atrim=0:{total_dur:.3f}[aout]"
        )
        subprocess.run(
            ["ffmpeg", "-y", *a_inputs, "-filter_complex", ";".join(a_filters), "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(final_wav)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        wm_png = tmp / "wm.png"
        Image.open(ensure_velrix_emblem()).convert("RGBA").resize((88, 88), Image.Resampling.LANCZOS).save(wm_png, "PNG")
        inputs = ["-i", str(stitched), "-i", str(wm_png), "-i", str(final_wav)]
        filters = ["[0:v][1:v]overlay=W-w-44:64[v0]"]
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
                "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

    if increment_state:
        state["episode"] = ep_num
        sig = "|".join(p.name for _, p in picked)
        state["recent_combos"] = (state.get("recent_combos") or [])[-30:] + [sig]
        _save_state(state)

    qa = evaluate_video(out_mp4, script)
    return {"video": str(out_mp4), "episode": ep_num, "clips": [p.name for _, p in picked], "script": script, "qa": qa}


if __name__ == "__main__":
    out = Path("output/studio_preview/Velrix_Gemini_Acting_Bolum1.mp4")
    res = render_flow_vault_episode(out, increment_state=False)
    qa = res["qa"]
    tech = qa.get("tech") or {}
    print(f"[FlowVaultGemini] OK | Bolum {res['episode']} | {tech.get('duration')}s | {tech.get('size_kb')}KB | QA={qa.get('score')}/10")
    print(f"  Klipler: {res['clips']}")
    print(f"  Video: {out.resolve()}")