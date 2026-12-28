from __future__ import annotations

import asyncio
import contextlib
import math
import struct
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class WordTiming:
    word: str
    start: float
    end: float
    scene_index: int = 1


@dataclass(slots=True)
class SceneAudioResult:
    scene_index: int
    audio_path: Path
    duration: float
    start_at: float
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


def _ffprobe_dur(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True, capture_output=True, check=False,
    )
    try:
        return max(0.0, float((proc.stdout or "0").strip()))
    except Exception:
        return 0.0


def _write_wav(path: Path, samples: list[float], sr: int = 44100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray()
    for s in samples:
        v = max(-1.0, min(1.0, s))
        buf.extend(struct.pack("<h", int(v * 32767.0)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))
    return path


def _gen_corporate_music_bed(duration: float, out_wav: Path, sr: int = 44100) -> Path:
    """104 BPM modern koyu kurumsal-tech ritmik muzik yatagi (%100 telifsiz)."""
    total = max(sr, int(duration * sr))
    bpm = 104.0
    beat_sec = 60.0 / bpm
    # Am - F - C - G modern kurumsal akor yuruyusu (dusuk oktav sicak pad + bas)
    chords = [
        (110.00, 164.81, 220.00, 261.63),
        (87.31, 130.81, 174.61, 220.00),
        (130.81, 164.81, 196.00, 261.63),
        (98.00, 146.83, 196.00, 246.94),
    ]
    samples: list[float] = [0.0] * total
    fade_in = int(0.8 * sr)
    fade_out = int(1.4 * sr)

    for i in range(total):
        t = i / sr
        beat_pos = t / beat_sec
        bar_idx = int(beat_pos // 4) % len(chords)
        in_beat = beat_pos - math.floor(beat_pos)
        root, fifth, octv, top = chords[bar_idx]

        # Yumusak sicak pad + hafif pulse
        pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * (t / (beat_sec * 2.0))) ** 2
        pad = (
            0.22 * math.sin(2.0 * math.pi * root * t)
            + 0.14 * math.sin(2.0 * math.pi * fifth * t)
            + 0.10 * math.sin(2.0 * math.pi * octv * t)
            + 0.06 * math.sin(2.0 * math.pi * top * t)
        ) * pulse

        # Derin ama temiz kurumsal kick (her 1. ve 3. vurusta)
        beat_in_bar = int(beat_pos) % 4
        kick = 0.0
        if beat_in_bar in (0, 2) and in_beat < 0.22:
            kt = in_beat * beat_sec
            kfreq = 92.0 * math.exp(-kt * 16.0) + 42.0
            kick = 0.32 * math.sin(2.0 * math.pi * kfreq * kt) * math.exp(-kt * 14.0)

        # Ince modern arpej dokunusu
        arp_step = int(beat_pos * 2) % 4
        arp_freq = (root * 2, fifth * 2, octv * 2, top * 2)[arp_step]
        arp_env = math.exp(-((beat_pos * 2 - math.floor(beat_pos * 2)) * 5.5))
        arp = 0.045 * math.sin(2.0 * math.pi * arp_freq * t) * arp_env

        env = 1.0
        if i < fade_in:
            env = i / max(1, fade_in)
        elif i > total - fade_out:
            env = max(0.0, (total - i) / max(1, fade_out))

        samples[i] = (pad + kick + arp) * env * 0.72

    return _write_wav(out_wav, samples, sr)


def _gen_sfx(name: str, out_wav: Path, sr: int = 44100) -> Path:
    dur = 0.38 if name != "boom" else 0.55
    total = int(dur * sr)
    samples: list[float] = []
    for i in range(total):
        t = i / sr
        p = t / dur
        if name == "boom":
            f = 105.0 * math.exp(-p * 2.5) + 38.0
            s = math.sin(2.0 * math.pi * f * t) * ((1.0 - p) ** 1.8) * 0.85
        elif name == "ping":
            s = (math.sin(2.0 * math.pi * 880.0 * t) * 0.5 + math.sin(2.0 * math.pi * 1318.5 * t) * 0.35) * ((1.0 - p) ** 2.6)
        else:  # whoosh
            f = 220.0 + 1800.0 * p
            s = math.sin(2.0 * math.pi * f * t) * math.sin(math.pi * p) * 0.38
        samples.append(s)
    return _write_wav(out_wav, samples, sr)


async def _synth_tts(text: str, voice: str, out_mp3: Path) -> bool:
    try:
        import edge_tts
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+4%", pitch="-3Hz")
        await comm.save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 1000
    except Exception:
        return False


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    cs = int(round(sec * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def _esc_ass(t: str) -> str:
    return t.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", " ").strip()


def _write_ass(scene_results: list[SceneAudioResult], out_ass: Path) -> Path:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Velrix,Noto Sans,56,&H00FFFFFF,&H00EED322,&H00000000,&H70000000,1,0,0,0,100,100,0,0,1,4,2,2,72,148,385,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for sr in scene_results:
        words = sr.words
        for i in range(0, len(words), 3):
            grp = words[i : i + 3]
            if not grp:
                continue
            st, en = grp[0].start, grp[-1].end
            for active_i, aw in enumerate(grp):
                parts = []
                for j, w in enumerate(grp):
                    esc = _esc_ass(w.word)
                    parts.append(f"{{\\c&H00EED322&}}{esc}{{\\c&H00FFFFFF&}}" if j == active_i else esc)
                lines.append(f"Dialogue: 0,{_fmt_ass_time(aw.start)},{_fmt_ass_time(aw.end)},Velrix,,0,0,0,,{' '.join(parts)}")
    out_ass.write_text("\n".join(lines), encoding="utf-8")
    return out_ass


def produce_master_audio(scenes: list[Any], work_dir: Path) -> MasterAudioBundle:
    work_dir.mkdir(parents=True, exist_ok=True)
    voice_id = "tr-TR-AhmetNeural"
    scene_results: list[SceneAudioResult] = []
    sfx_events: list[tuple[float, Path]] = []

    whoosh_wav = _gen_sfx("whoosh", work_dir / "sfx_whoosh.wav")
    boom_wav = _gen_sfx("boom", work_dir / "sfx_boom.wav")
    ping_wav = _gen_sfx("ping", work_dir / "sfx_ping.wav")

    cursor = 0.0
    gap_sec = 0.14  # Sahne arasi temiz nefes boslugu (kesin senkron)

    for idx, sc in enumerate(scenes, start=1):
        text = str(getattr(sc, "voiceover", "") or getattr(sc, "spoken_text", "") or getattr(sc, "headline", "")).strip()
        raw_mp3 = work_dir / f"raw_vo_{idx:02d}.mp3"
        clean_wav = work_dir / f"vo_{idx:02d}.wav"

        tts_text = text
        for _src, _dst in [
            ("Velrix AI", "Velriks Ey Ay"),
            ("VELRIX AI", "Velriks Ey Ay"),
            ("Velrix", "Velriks"),
            ("VELRIX", "Velriks"),
            ("ROI", "Ar O Ay"),
            ("ERP", "E Re Pe"),
            ("CRM", "Si Ar Em"),
            ("KPI", "Key Pi Ay"),
            ("PDF", "Pe De Fe"),
            ("CEO", "Si ? O"),
            ("CFO", "Si Ef O"),
            ("B2B", "Bi Tu Bi"),
            ("AI", "Ey Ay"),
        ]:
            tts_text = tts_text.replace(_src, _dst)
        ok = False
        try:
            ok = asyncio.run(_synth_tts(tts_text, voice_id, raw_mp3))
        except Exception:
            ok = False

        if ok:
            # Sadece bas/son olu bosluk kirpilir — cumle ortasi ASLA kesilmez
            _run([
                "ffmpeg", "-y", "-i", str(raw_mp3),
                "-af", (
                    "silenceremove=start_periods=1:start_duration=0.03:start_threshold=-46dB,"
                    "areverse,silenceremove=start_periods=1:start_duration=0.03:start_threshold=-46dB,areverse,"
                    f"apad=pad_dur={(gap_sec + (0.45 if idx == len(scenes) else 0.0)):.2f},aresample=48000,aformat=channel_layouts=stereo"
                ),
                str(clean_wav),
            ])
        else:
            fallback_dur = max(2.2, float(getattr(sc, "seconds", 3.0)))
            _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{fallback_dur:.2f}", str(clean_wav)])

        # Birebir gercek sureyi olc -> goruntu tam bu sureye kilitlenecek
        actual_dur = max(1.8, _ffprobe_dur(clean_wav))

        tokens = [w for w in text.split() if w.strip()]
        spoken_span = max(0.8, actual_dur - gap_sec)
        step = spoken_span / max(1, len(tokens))
        words = [
            WordTiming(word=w, start=cursor + i * step, end=cursor + (i + 1) * step, scene_index=idx)
            for i, w in enumerate(tokens)
        ]

        scene_results.append(SceneAudioResult(scene_index=idx, audio_path=clean_wav, duration=actual_dur, start_at=cursor, words=words))
        mood = str(getattr(sc, "mood", "solution"))
        if idx == 1:
            sfx_events.append((0.02, boom_wav))
        elif mood in ("solution", "cta"):
            sfx_events.append((max(0.0, cursor - 0.04), ping_wav))
        else:
            sfx_events.append((max(0.0, cursor - 0.04), whoosh_wav))

        cursor += actual_dur

    # Tum sahne seslerini kaymasiz uca uca birlestir
    vo_list = work_dir / "vo_concat.txt"
    vo_list.write_text("\n".join(f"file '{sr.audio_path.name}'" for sr in scene_results), encoding="utf-8")
    vo_all = work_dir / "vo_all.wav"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vo_list.name, "-c", "copy", vo_all.name], cwd=work_dir)

    total_dur = max(cursor, _ffprobe_dur(vo_all))
    bed_wav = _gen_corporate_music_bed(total_dur + 0.5, work_dir / "music_bed.wav")

    # Ses + 104 BPM Kurumsal Muzik + Sahne SFX miks
    inputs = ["-i", vo_all.name, "-i", bed_wav.name]
    fparts = [
        "[0:a]volume=1.08[vo]",
        "[1:a]volume=0.22[bed]",
    ]
    mix_tags = ["[vo]", "[bed]"]
    for s_idx, (at_sec, sfx_path) in enumerate(sfx_events, start=2):
        inputs.extend(["-i", sfx_path.name])
        ms = int(round(at_sec * 1000))
        fparts.append(f"[{s_idx}:a]adelay={ms}|{ms},volume=0.38[sfx{s_idx}]")
        mix_tags.append(f"[sfx{s_idx}]")

    fparts.append(f"{''.join(mix_tags)}amix=inputs={len(mix_tags)}:duration=first:normalize=0[m]")
    fparts.append("[m]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[out]")

    master_m4a = work_dir / "master_audio.m4a"
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(fparts),
        "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
        master_m4a.name,
    ], cwd=work_dir)

    ass_path = _write_ass(scene_results, work_dir / "subtitles.ass")
    return MasterAudioBundle(master_audio=master_m4a, ass_path=ass_path, scene_results=scene_results, total_duration=total_dur)