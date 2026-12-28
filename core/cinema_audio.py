from __future__ import annotations

import asyncio
import math
import os
import random
import shutil
import subprocess
import wave
from array import array
from pathlib import Path
from typing import Any

SR = 44100


def _write_stereo_wav(path: Path, left: list[float], right: list[float] | None = None) -> Path:
    if right is None:
        right = left
    n = min(len(left), len(right))
    pcm = array("h")
    for i in range(n):
        lv = max(-1.0, min(1.0, left[i]))
        rv = max(-1.0, min(1.0, right[i]))
        pcm.append(int(lv * 32767.0))
        pcm.append(int(rv * 32767.0))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return path


def _ffprobe_duration(path: Path, default: float = 10.0) -> float:
    if not shutil.which("ffprobe") or not path.exists():
        return default
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        val = float((res.stdout or "").strip())
        return val if val > 0.2 else default
    except Exception:
        return default


def _fallback_word_timings(text: str, duration: float) -> list[dict[str, Any]]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    weights = [max(2.0, float(len(w))) for w in words]
    total_w = sum(weights) or 1.0
    usable = max(1.0, duration - 0.15)
    t = 0.08
    out: list[dict[str, Any]] = []
    for w, wt in zip(words, weights):
        seg = usable * (wt / total_w)
        out.append({"word": w, "start": round(t, 3), "end": round(t + seg, 3)})
        t += seg
    return out


async def _edge_tts_stream(text: str, voice: str, rate: str, out_mp3: Path) -> list[dict[str, Any]]:
    import edge_tts

    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)

    audio_chunks = bytearray()
    words: list[dict[str, Any]] = []
    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_chunks.extend(chunk["data"])
        elif ctype == "WordBoundary":
            st = float(chunk.get("offset", 0)) / 10_000_000.0
            dur = float(chunk.get("duration", 0)) / 10_000_000.0
            txt = str(chunk.get("text") or "").strip()
            if txt:
                words.append({"word": txt, "start": round(st, 3), "end": round(st + max(0.08, dur), 3)})

    out_mp3.write_bytes(bytes(audio_chunks))
    return words


def synthesize_voice_with_timings(text: str, out_wav: Path) -> tuple[Path | None, float, list[dict[str, Any]]]:
    voice = os.getenv("VELRIX_TTS_VOICE", "tr-TR-AhmetNeural").strip() or "tr-TR-AhmetNeural"
    rate = os.getenv("VELRIX_TTS_RATE", "+10%").strip() or "+10%"
    tmp_mp3 = out_wav.with_suffix(".raw.mp3")
    words: list[dict[str, Any]] = []

    try:
        words = asyncio.run(_edge_tts_stream(text, voice, rate, tmp_mp3))
    except Exception as exc:
        print(f"[CinemaAudio] edge-tts uyari: {exc}")

    if not tmp_mp3.exists() or tmp_mp3.stat().st_size < 1500:
        est = max(9.5, len(text.split()) / 2.6)
        return None, est, _fallback_word_timings(text, est)

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(tmp_mp3),
            "-af", "highpass=f=85,compand=attacks=0.01:decays=0.18:points=-80/-80|-24/-18|-6/-4|0/-1",
            "-ar", str(SR), "-ac", "2", str(out_wav),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    tmp_mp3.unlink(missing_ok=True)
    dur = _ffprobe_duration(out_wav, default=11.0)
    if len(words) < max(3, len(text.split()) // 3):
        words = _fallback_word_timings(text, dur)
    return out_wav, dur, words


def generate_dark_tech_bgm(out_wav: Path, bpm: float = 118.0, bars: int = 4) -> Path:
    """118 BPM modern koyu-teknoloji reklam muzigi (kick + bass + hihat + amethyst pad) sentezler."""
    beat = 60.0 / bpm
    total_sec = beat * 4.0 * bars
    n = int(SR * total_sec)
    left = [0.0] * n
    right = [0.0] * n

    # Koyu minor akor dizisi: Am -> F -> Dm -> E
    bass_freqs = [55.0, 43.65, 36.71, 41.20]
    pad_chords = [
        (220.0, 261.63, 329.63),
        (174.61, 220.0, 261.63),
        (146.83, 174.61, 220.0),
        (164.81, 196.0, 246.94),
    ]
    rng = random.Random(42)
    two_pi = 2.0 * math.pi
    bar_len = beat * 4.0

    for i in range(n):
        t = i / SR
        bar_idx = min(bars - 1, int(t / bar_len))
        t_in_beat = t % beat
        t_in_half = t % (beat * 0.5)

        # 1) Derin sinema kick (her vurusta)
        kick = 0.0
        if t_in_beat < 0.22:
            env = math.exp(-t_in_beat * 18.0)
            f_k = 44.0 + 95.0 * math.exp(-t_in_beat * 28.0)
            kick = math.sin(two_pi * f_k * t_in_beat) * env * 0.42

        # 2) Ritmik 1/8 koyu tech bass (sidechain pompalama hissi)
        sidechain = min(1.0, t_in_beat / 0.11)
        bf = bass_freqs[bar_idx]
        bass_env = math.exp(-t_in_half * 6.5) * sidechain
        bass = (math.sin(two_pi * bf * t) + 0.35 * math.sin(two_pi * bf * 2.0 * t)) * bass_env * 0.24

        # 3) Ince kapali hi-hat (off-beat)
        hat = 0.0
        if t_in_half > beat * 0.25 and (t_in_half - beat * 0.25) < 0.032:
            he = math.exp(-(t_in_half - beat * 0.25) * 110.0)
            hat = (rng.uniform(-1.0, 1.0)) * he * 0.06

        # 4) Atmosferik metalik mor synth pad (stereo genislik)
        c1, c2, c3 = pad_chords[bar_idx]
        pad_l = (math.sin(two_pi * c1 * t) + 0.6 * math.sin(two_pi * c2 * t) + 0.4 * math.sin(two_pi * c3 * t)) * 0.045 * sidechain
        pad_r = (math.sin(two_pi * (c1 * 1.003) * t) + 0.6 * math.sin(two_pi * (c2 * 0.997) * t) + 0.4 * math.sin(two_pi * c3 * t)) * 0.045 * sidechain

        # Loop sinirinda citirti olmasin
        fade = 1.0
        if i < 400:
            fade = i / 400.0
        elif i > n - 400:
            fade = (n - i) / 400.0

        left[i] = math.tanh((kick + bass + hat + pad_l) * 1.15) * fade
        right[i] = math.tanh((kick + bass + hat + pad_r) * 1.15) * fade

    return _write_stereo_wav(out_wav, left, right)


def generate_sfx_pack(out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    two_pi = 2.0 * math.pi
    rng = random.Random(7)

    # 1) Sub-bass cinema boom
    n_boom = int(SR * 1.1)
    boom = []
    for i in range(n_boom):
        t = i / SR
        f = 38.0 + 88.0 * math.exp(-t * 9.0)
        env = math.exp(-t * 3.4) * min(1.0, t / 0.008)
        boom.append(math.tanh(math.sin(two_pi * f * t) * 1.8) * env * 0.65)
    p_boom = _write_stereo_wav(out_dir / "sfx_boom.wav", boom)

    # 2) WhatsApp / bildirim pop-ping
    n_ping = int(SR * 0.24)
    ping = []
    for i in range(n_ping):
        t = i / SR
        f = 880.0 if t < 0.075 else 1318.5
        t_local = t if t < 0.075 else (t - 0.075)
        env = math.exp(-t_local * 26.0) * min(1.0, t_local / 0.004)
        ping.append((math.sin(two_pi * f * t) + 0.25 * math.sin(two_pi * f * 2.0 * t)) * env * 0.42)
    p_ping = _write_stereo_wav(out_dir / "sfx_ping.wav", ping)

    # 3) Metalik lazer tarama whoosh
    n_whoosh = int(SR * 0.95)
    whoosh_l, whoosh_r = [], []
    lp = 0.0
    for i in range(n_whoosh):
        t = i / SR
        p = t / 0.95
        env = math.sin(math.pi * p) ** 1.4
        noise = rng.uniform(-1.0, 1.0)
        alpha = 0.03 + 0.35 * (p ** 1.5)
        lp = lp + alpha * (noise - lp)
        shimmer = math.sin(two_pi * (240.0 + 960.0 * p) * t) * 0.28
        val = (lp * 0.8 + shimmer) * env * 0.55
        whoosh_l.append(val)
        whoosh_r.append(val * (0.85 + 0.3 * p))
    p_whoosh = _write_stereo_wav(out_dir / "sfx_whoosh.wav", whoosh_l, whoosh_r)

    # 4) Velrix onay & cozum kristal akoru
    n_chime = int(SR * 0.9)
    chime = []
    for i in range(n_chime):
        t = i / SR
        env = math.exp(-t * 4.5) * min(1.0, t / 0.01)
        sig = (
            0.45 * math.sin(two_pi * 523.25 * t)
            + 0.35 * math.sin(two_pi * 659.25 * t)
            + 0.30 * math.sin(two_pi * 783.99 * t)
            + 0.25 * math.sin(two_pi * 1174.66 * t)
        )
        chime.append(sig * env * 0.40)
    p_chime = _write_stereo_wav(out_dir / "sfx_chime.wav", chime)

    return {"boom": p_boom, "ping": p_ping, "whoosh": p_whoosh, "chime": p_chime}


def mix_commercial_audio(
    vo_wav: Path | None,
    total_dur: float,
    sfx_events: list[tuple[float, str]],
    out_wav: Path,
    tmp_dir: Path,
    custom_bgm_dir: Path = Path("assets/audio"),
) -> Path:
    """Seslendirme + 118 BPM koyu-tech muzik + zamanli SFX efektlerini yayin kalitesinde miksler."""
    sfx_pack = generate_sfx_pack(tmp_dir / "sfx")

    # Kullanici ozel telifsiz MP3 yuklediyse onu, yoksa sentezlenen 118 BPM dark tech muzigini kullan
    bgm_path: Path | None = None
    if custom_bgm_dir.exists():
        tracks = [p for p in custom_bgm_dir.iterdir() if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a"}]
        if tracks:
            bgm_path = random.choice(tracks)
    if bgm_path is None:
        bgm_path = generate_dark_tech_bgm(tmp_dir / "bgm_dark_tech.wav")

    inputs: list[str] = ["-stream_loop", "-1", "-i", str(bgm_path)]
    filters: list[str] = [
        f"[0:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume=0.26,"
        f"afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.5, total_dur - 0.8):.3f}:d=0.8[bgm]"
    ]
    mix_labels = ["[bgm]"]
    idx = 1

    if vo_wav and vo_wav.exists():
        inputs.extend(["-i", str(vo_wav)])
        filters.append(f"[{idx}:a]adelay=120|120,apad=whole_dur={total_dur:.3f},volume=1.22[vo]")
        mix_labels.append("[vo]")
        idx += 1

    for t_sec, kind in sfx_events:
        sf = sfx_pack.get(kind)
        if not sf or t_sec < 0 or t_sec >= total_dur - 0.1:
            continue
        ms = max(0, int(round(t_sec * 1000)))
        vol = {"boom": 0.58, "ping": 0.45, "whoosh": 0.56, "chime": 0.48}.get(kind, 0.45)
        inputs.extend(["-i", str(sf)])
        lbl = f"s{idx}"
        filters.append(f"[{idx}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f},volume={vol}[{lbl}]")
        mix_labels.append(f"[{lbl}]")
        idx += 1

    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"alimiter=limit=0.95,atrim=0:{total_dur:.3f}[aout]"
    )

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(out_wav),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Audio mix hatasi: {res.stderr[-300:]}")
    return out_wav