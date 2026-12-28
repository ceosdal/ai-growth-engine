from __future__ import annotations

import asyncio
import math
import os
import random
import struct
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .content_brain import SceneSpec


@dataclass(slots=True)
class WordTiming:
    word: str
    start: float
    end: float
    speaker: str = "narrator"


@dataclass(slots=True)
class SceneAudioResult:
    scene_index: int
    clip_path: Path
    start_at: float
    duration: float
    sfx: str
    words: list[WordTiming] = field(default_factory=list)


@dataclass(slots=True)
class MasterAudioBundle:
    master_audio: Path
    ass_path: Path
    scene_results: list[SceneAudioResult]
    total_duration: float


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Audio FFmpeg hatasi: {err[-1000:]}")


def _ffprobe_duration(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True, capture_output=True, check=False,
    )
    try:
        return float((proc.stdout or "0").strip())
    except Exception:
        return 0.0


def _norm_time(val: Any) -> float:
    try:
        v = float(val)
    except Exception:
        return 0.0
    if v > 1_000_000:
        return v / 10_000_000.0
    if v > 10_000:
        return v / 1_000_000.0
    if v > 1_000:
        return v / 1_000.0
    return v


def _write_wav(path: Path, samples: list[float], sample_rate: int = 44100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray()
    for s in samples:
        v = int(max(-1.0, min(1.0, s)) * 32767.0)
        buf.extend(struct.pack("<h", v))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))
    return path


def generate_sfx_wav(name: str, out_path: Path) -> Path:
    sr = 44100
    rng = random.Random(42)
    samples: list[float] = []

    if name == "boom":
        dur = 0.50
        n = int(sr * dur)
        phase = 0.0
        for i in range(n):
            t = i / sr
            freq = 110.0 * math.exp(-3.2 * t) + 34.0
            phase += 2.0 * math.pi * freq / sr
            env = math.exp(-5.0 * t) * min(1.0, t / 0.008)
            raw = math.sin(phase) + 0.35 * math.sin(2.0 * phase)
            samples.append(math.tanh(raw * 1.4) * env * 0.85)
    elif name == "whoosh":
        dur = 0.26
        n = int(sr * dur)
        prev = 0.0
        for i in range(n):
            t = i / sr
            p = t / dur
            env = math.sin(math.pi * p) ** 1.4
            alpha = 0.06 + 0.38 * env
            noise = rng.uniform(-1.0, 1.0)
            prev = prev + alpha * (noise - prev)
            sweep = math.sin(2.0 * math.pi * (180.0 + 750.0 * p) * t) * 0.18
            samples.append((prev * 0.85 + sweep) * env * 0.55)
    elif name == "ping":
        dur = 0.30
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            env = math.exp(-11.0 * t) * min(1.0, t / 0.004)
            s = 0.55 * math.sin(2.0 * math.pi * 1046.5 * t) + 0.45 * math.sin(2.0 * math.pi * 1567.98 * t)
            samples.append(s * env * 0.72)
    elif name == "cash":
        dur = 0.45
        n = int(sr * dur)
        notes = [(0.0, 587.33), (0.07, 880.0), (0.14, 1174.66)]
        for i in range(n):
            t = i / sr
            val = 0.0
            for onset, f in notes:
                if t >= onset:
                    dt = t - onset
                    val += math.sin(2.0 * math.pi * f * dt) * math.exp(-7.5 * dt) * 0.35
            samples.append(val * 0.85)
    else:  # riser
        dur = 0.55
        n = int(sr * dur)
        phase = 0.0
        for i in range(n):
            t = i / sr
            p = t / dur
            freq = 140.0 + 920.0 * (p ** 2)
            phase += 2.0 * math.pi * freq / sr
            env = (p ** 1.3) * (1.0 - max(0.0, (p - 0.88) / 0.12))
            samples.append((0.7 * math.sin(phase) + 0.3 * math.sin(2.0 * phase)) * env * 0.40)

    return _write_wav(out_path, samples, sr)


def generate_dark_bed_wav(duration: float, out_path: Path) -> Path:
    sr = 22050
    total = max(sr, int(sr * (duration + 1.5)))
    samples: list[float] = []
    # Moody dark-tech minor drone + subtle 110 BPM pulse
    chord = (55.0, 110.0, 130.81, 164.81)  # A1, A2, C3, E3
    for i in range(total):
        t = i / sr
        pulse = 0.55 + 0.45 * (math.sin(2.0 * math.pi * 1.833 * t) ** 4)
        pad = (
            0.40 * math.sin(2.0 * math.pi * chord[0] * t)
            + 0.25 * math.sin(2.0 * math.pi * chord[1] * t)
            + 0.18 * math.sin(2.0 * math.pi * chord[2] * t)
            + 0.12 * math.sin(2.0 * math.pi * chord[3] * t)
        )
        fade_in = min(1.0, t / 0.4)
        fade_out = min(1.0, max(0.0, (duration + 0.8 - t) / 0.8))
        samples.append(pad * pulse * fade_in * fade_out * 0.22)
    return _write_wav(out_path, samples, sr)


async def _edge_tts_scene(text: str, voice: str, out_mp3: Path, rate: str) -> tuple[bool, list[dict[str, Any]]]:
    try:
        import edge_tts
    except Exception:
        return False, []
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, volume="+0%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, volume="+0%")

    audio_bytes = bytearray()
    words: list[dict[str, Any]] = []
    try:
        async for chunk in comm.stream():
            if not isinstance(chunk, dict):
                continue
            ctype = str(chunk.get("type") or "").lower()
            if ctype == "audio" and isinstance(chunk.get("data"), (bytes, bytearray)):
                audio_bytes.extend(chunk["data"])
            elif ctype in {"wordboundary", "word_boundary"}:
                w = str(chunk.get("text") or "").strip()
                if not w:
                    continue
                off = _norm_time(chunk.get("offset") or 0.0)
                dur = max(0.09, _norm_time(chunk.get("duration") or 0.18))
                words.append({"word": w, "start": off, "end": off + dur})
    except Exception:
        audio_bytes.clear()

    if audio_bytes:
        out_mp3.write_bytes(bytes(audio_bytes))
        return out_mp3.exists() and out_mp3.stat().st_size > 0, words

    try:
        await edge_tts.Communicate(text=text, voice=voice, rate=rate).save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 0, []
    except Exception:
        return False, []


def _fmt_ass_ts(sec: float) -> str:
    cs_tot = max(0, int(round(sec * 100)))
    cs = cs_tot % 100
    s_tot = cs_tot // 100
    s = s_tot % 60
    m = (s_tot // 60) % 60
    h = s_tot // 3600
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _clean_ass_word(word: str) -> str:
    w = str(word or "").replace("\\", "").replace("{", "").replace("}", "").strip()
    return w.upper()


def build_capcut_ass(words: list[WordTiming], out_path: Path) -> Path:
    font_name = "Segoe UI" if os.name == "nt" else "Noto Sans"
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: CapCut,{font_name},64,&H00FFFFFF&,&H00FFFFFF&,&H00050814&,&H90000000&,1,0,0,0,100,100,1,0,1,6,2,2,72,148,405,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    bs = chr(92)  # Python 3.11 f-string guvenligi icin ters egik cizgi degiskeni

    # 3 kelimelik gruplar, her kelimenin konusulma aninda aktif kelime sari/cyan patlar
    for i in range(0, len(words), 3):
        grp = words[i : i + 3]
        if not grp:
            continue
        for active_idx, active_w in enumerate(grp):
            st = active_w.start
            en = grp[active_idx + 1].start if active_idx + 1 < len(grp) else max(active_w.end, st + 0.14)
            if en <= st + 0.03:
                en = st + 0.08
            hi_col = "&H0015CCFA&" if active_w.speaker != "selin" else "&H00EED322&"
            parts: list[str] = []
            for j, item in enumerate(grp):
                wtxt = _clean_ass_word(item.word)
                if not wtxt:
                    continue
                if j == active_idx:
                    tag = (
                        "{"
                        + f"{bs}c{hi_col}{bs}fscx100{bs}fscy100"
                        + f"{bs}t(0,65,{bs}fscx114{bs}fscy114)"
                        + f"{bs}t(65,140,{bs}fscx100{bs}fscy100)"
                        + "}"
                    )
                    reset = "{" + f"{bs}r" + "}"
                    parts.append(f"{tag}{wtxt}{reset}")
                else:
                    parts.append(wtxt)
            if parts:
                lines.append(f"Dialogue: 0,{_fmt_ass_ts(st)},{_fmt_ass_ts(en)},CapCut,,0,0,0,,{' '.join(parts)}")

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def produce_master_audio(scenes: list[SceneSpec], tmp_dir: Path) -> MasterAudioBundle:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    gap_sec = 0.08
    cursor = 0.0
    scene_results: list[SceneAudioResult] = []
    all_words: list[WordTiming] = []

    for sc in scenes:
        raw_mp3 = tmp_dir / f"vo_raw_{sc.index:02d}.mp3"
        clean_wav = tmp_dir / f"vo_clean_{sc.index:02d}.wav"
        rate = "+11%" if sc.speaker == "kenan" else "+9%"
        try:
            ok, raw_words = asyncio.run(_edge_tts_scene(sc.voiceover, sc.voice_id, raw_mp3, rate))
        except Exception:
            ok, raw_words = False, []

        if ok:
            raw_dur = max(0.4, _ffprobe_duration(raw_mp3))
            _run([
                "ffmpeg", "-y", "-i", str(raw_mp3),
                "-af", "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-48dB,areverse,silenceremove=start_periods=1:start_duration=0.04:start_threshold=-48dB,areverse,aresample=48000,aformat=channel_layouts=stereo",
                str(clean_wav),
            ])
            trimmed_dur = _ffprobe_duration(clean_wav)
            if trimmed_dur < 0.8:
                _run(["ffmpeg", "-y", "-i", str(raw_mp3), "-ar", "48000", "-ac", "2", str(clean_wav)])
                trimmed_dur = raw_dur
        else:
            trimmed_dur = max(2.2, sc.seconds)
            raw_dur = trimmed_dur
            raw_words = []
            _run([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                "-t", f"{trimmed_dur:.2f}", str(clean_wav),
            ])

        scene_dur = max(1.8, round(trimmed_dur + 0.12, 2))
        ratio = trimmed_dur / max(0.1, raw_dur)

        sc_words: list[WordTiming] = []
        if raw_words:
            for rw in raw_words:
                ws = cursor + max(0.0, float(rw["start"]) * ratio)
                we = cursor + max(ws - cursor + 0.08, float(rw["end"]) * ratio)
                sc_words.append(WordTiming(str(rw["word"]), ws, min(cursor + scene_dur, we), sc.speaker))
        else:
            tokens = [t for t in sc.voiceover.split() if t]
            step = trimmed_dur / max(1, len(tokens))
            for idx_t, tok in enumerate(tokens):
                sc_words.append(WordTiming(tok, cursor + idx_t * step, cursor + (idx_t + 1) * step, sc.speaker))

        all_words.extend(sc_words)
        scene_results.append(
            SceneAudioResult(
                scene_index=sc.index,
                clip_path=clean_wav,
                start_at=round(cursor, 3),
                duration=scene_dur,
                sfx=sc.sfx,
                words=sc_words,
            )
        )
        cursor += scene_dur + gap_sec

    total_dur = max(18.0, round(cursor + 0.25, 2))
    bed_wav = generate_dark_bed_wav(total_dur, tmp_dir / "bed.wav")

    # Kullanilan tum benzersiz SFX'leri uret
    sfx_files: dict[str, Path] = {}
    for sr_item in scene_results:
        if sr_item.sfx not in sfx_files:
            sfx_files[sr_item.sfx] = generate_sfx_wav(sr_item.sfx, tmp_dir / f"sfx_{sr_item.sfx}.wav")

    # FFmpeg filter_complex: [0]=bed, [1..N]=voices, [N+1..M]=sfx events
    inputs: list[str] = ["-i", str(bed_wav)]
    filters: list[str] = ["[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.22[bed]"]
    mix_labels: list[str] = ["[bed]"]
    in_idx = 1

    for sr_item in scene_results:
        inputs.extend(["-i", str(sr_item.clip_path)])
        d_ms = int(round(sr_item.start_at * 1000))
        lbl = f"vo{sr_item.scene_index}"
        filters.append(f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={d_ms}|{d_ms},volume=1.15[{lbl}]")
        mix_labels.append(f"[{lbl}]")
        in_idx += 1

    for sr_item in scene_results:
        sfx_p = sfx_files.get(sr_item.sfx)
        if not sfx_p:
            continue
        inputs.extend(["-i", str(sfx_p)])
        d_ms = max(0, int(round(sr_item.start_at * 1000)))
        lbl = f"fx{sr_item.scene_index}"
        vol = "0.52" if sr_item.sfx == "boom" else "0.34"
        filters.append(f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={d_ms}|{d_ms},volume={vol}[{lbl}]")
        mix_labels.append(f"[{lbl}]")
        in_idx += 1

    mix_in = "".join(mix_labels)
    filters.append(f"{mix_in}amix=inputs={len(mix_labels)}:duration=longest:normalize=0[rawmix]")
    filters.append("[rawmix]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]")

    master_m4a = tmp_dir / "master_audio.m4a"
    _run([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[aout]",
        "-t", f"{total_dur:.2f}",
        "-c:a", "aac", "-b:a", "192k",
        str(master_m4a),
    ])

    ass_path = build_capcut_ass(all_words, tmp_dir / "capcut_subs.ass")
    return MasterAudioBundle(
        master_audio=master_m4a,
        ass_path=ass_path,
        scene_results=scene_results,
        total_duration=total_dur,
    )