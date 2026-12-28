from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import load_config
from .content_brain import ContentPackage, SceneSpec


def _rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = hex_color.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha


def _hex_to_bgr_ass(hex_color: str) -> str:
    v = hex_color.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return f"{v[4:6]}{v[2:4]}{v[0:2]}".upper()


def _resample() -> int:
    return getattr(Image, "Resampling", Image).LANCZOS


def _font_paths(bold: bool = False) -> list[str]:
    if os.name == "nt":
        return (
            [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"]
            if bold
            else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]
        )
    return (
        [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]
    )


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in _font_paths(bold=bold):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _measure(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, spacing: int = 10) -> tuple[int, int]:
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="left")
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> str:
    words = " ".join(str(text or "").split()).split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        if not w:
            continue
        cand = w if not cur else f"{cur} {w}"
        if _measure(draw, cand, font)[0] <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    max_h: int,
    start: int,
    min_size: int,
    bold: bool = False,
    spacing: int = 10,
) -> tuple[ImageFont.ImageFont, str]:
    size = start
    while size >= min_size:
        font = _load_font(size, bold=bold)
        wrapped = _wrap(draw, text, font, max_w)
        w, h = _measure(draw, wrapped, font, spacing=spacing)
        if w <= max_w and h <= max_h:
            return font, wrapped
        size -= max(2, (start - min_size) // 16 or 2)
    font = _load_font(min_size, bold=bold)
    return font, _wrap(draw, text, font, max_w)


def _bg_canvas(size: tuple[int, int], top_hex: str, bottom_hex: str, accent1: str, accent2: str, s: int) -> Image.Image:
    w, h = size
    base = Image.new("RGBA", size, _rgba(bottom_hex))
    grad = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    step = max(1, h // 24)
    for y in range(0, h, step):
        alpha = int(200 * (1 - y / max(1, h)))
        gd.rectangle((0, y, w, y + step), fill=_rgba(top_hex, alpha))
    grad = grad.filter(ImageFilter.GaussianBlur(50 * s))
    img = Image.alpha_composite(base, grad)

    for cx, cy, rad, col, alp in [
        (int(w * 0.82), int(h * 0.16), 260 * s, accent1, 95),
        (int(w * 0.18), int(h * 0.84), 220 * s, accent2, 75),
    ]:
        glow = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(glow)
        d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=_rgba(col, alp))
        img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(90 * s)))

    grid = Image.new("RGBA", size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(grid)
    gstep = 96 * s
    line_col = _rgba(accent1, 22)
    for x in range(0, w, gstep):
        dr.line((x, 0, x, h), fill=line_col, width=max(1, s))
    for y in range(0, h, gstep):
        dr.line((0, y, w, y), fill=line_col, width=max(1, s))
    return Image.alpha_composite(img, grid)


def _card(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], fill: tuple[int, int, int, int], outline: tuple[int, int, int, int], s: int) -> None:
    draw.rounded_rectangle(box, radius=28 * s, fill=fill, outline=outline, width=max(2, 2 * s))


def _badge(draw: ImageDraw.ImageDraw, text: str, x: int, y: int, bg_col: tuple[int, int, int, int], fg_col: tuple[int, int, int, int], s: int) -> None:
    font = _load_font(24 * s, bold=True)
    tw, th = _measure(draw, text, font, spacing=0)
    px, py = 22 * s, 12 * s
    draw.rounded_rectangle((x, y, x + tw + px * 2, y + th + py * 2), radius=999, fill=bg_col)
    draw.text((x + px, y + py - 2 * s), text, font=font, fill=fg_col)


def _render_post(package: ContentPackage, out_path: Path) -> Path:
    cfg = load_config()
    s = 2
    size = (cfg.render.post_w * s, cfg.render.post_h * s)
    img = _bg_canvas(size, cfg.brand.bg_color, "#0B1220", cfg.brand.accent_color, cfg.brand.accent_color_2, s)
    draw = ImageDraw.Draw(img)
    w = size[0]
    m = 72 * s

    _badge(draw, f"VELRIX AI • {package.pillar.upper()}", m, 74 * s, _rgba(cfg.brand.accent_color, 230), _rgba("#FFFFFF"), s)

    t_font, t_wrap = _fit_text(draw, package.title, w - 2 * m, 240 * s, 68 * s, 38 * s, bold=True, spacing=10 * s)
    draw.multiline_text((m, 160 * s), t_wrap, font=t_font, fill=_rgba("#FFFFFF"), spacing=10 * s)

    h_font, h_wrap = _fit_text(draw, package.hook, w - 2 * m, 150 * s, 36 * s, 24 * s, bold=False, spacing=8 * s)
    draw.multiline_text((m, 425 * s), h_wrap, font=h_font, fill=_rgba(cfg.brand.muted_color), spacing=8 * s)

    gap = 26 * s
    cw = (w - 2 * m - gap) // 2
    cy1, cy2 = 605 * s, 965 * s
    boxes = [
        ((m, cy1, m + cw, cy2), "ÖNCE (DARBOĞAZ)", package.problem, "#F43F5E"),
        ((m + cw + gap, cy1, w - m, cy2), "VELRİX SONRASI", f"{package.metric} — {package.solution}", cfg.brand.accent_color_2),
    ]
    for box, label, content, color in boxes:
        _card(draw, box, _rgba("#0E172A", 225), _rgba(color, 165), s)
        draw.text((box[0] + 28 * s, box[1] + 28 * s), label, font=_load_font(22 * s, bold=True), fill=_rgba(color))
        bf, bw = _fit_text(draw, content, box[2] - box[0] - 56 * s, box[3] - box[1] - 110 * s, 30 * s, 20 * s, bold=False, spacing=8 * s)
        draw.multiline_text((box[0] + 28 * s, box[1] + 78 * s), bw, font=bf, fill=_rgba("#F8FAFC"), spacing=8 * s)

    cta_box = (m, 1005 * s, w - m, 1185 * s)
    _card(draw, cta_box, _rgba("#16213E", 235), _rgba(cfg.brand.accent_color, 210), s)
    cf, cw_txt = _fit_text(draw, package.cta, cta_box[2] - cta_box[0] - 60 * s, 68 * s, 36 * s, 24 * s, bold=True)
    draw.multiline_text((cta_box[0] + 30 * s, cta_box[1] + 34 * s), cw_txt, font=cf, fill=_rgba("#FFFFFF"))
    rf, rw_txt = _fit_text(draw, f"{package.metric} • {package.roi}", cta_box[2] - cta_box[0] - 60 * s, 54 * s, 26 * s, 18 * s, bold=False)
    draw.multiline_text((cta_box[0] + 30 * s, cta_box[1] + 108 * s), rw_txt, font=rf, fill=_rgba(cfg.brand.accent_color_2))

    draw.text((m, 1235 * s), f"{cfg.brand.logo_text}   •   {cfg.brand.brand_handle}", font=_load_font(24 * s, bold=True), fill=_rgba(cfg.brand.muted_color))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").resize((cfg.render.post_w, cfg.render.post_h), resample=_resample()).save(out_path, format="PNG", optimize=True)
    return out_path


def _render_story(package: ContentPackage, out_path: Path) -> Path:
    cfg = load_config()
    s = 2
    size = (cfg.render.story_w * s, cfg.render.story_h * s)
    img = _bg_canvas(size, cfg.brand.bg_color, "#090F1E", cfg.brand.accent_color, cfg.brand.accent_color_2, s)
    draw = ImageDraw.Draw(img)
    w = size[0]
    m = 80 * s

    # Safe-zone: top 260px clear, bottom 320px clear (content stays in y=275..1560)
    _badge(draw, f"VELRIX AI • {package.pillar.upper()}", m, 280 * s, _rgba(cfg.brand.accent_color, 230), _rgba("#FFFFFF"), s)

    hf, hw = _fit_text(draw, package.hook, w - 2 * m, 330 * s, 68 * s, 38 * s, bold=True, spacing=12 * s)
    draw.multiline_text((m, 375 * s), hw, font=hf, fill=_rgba("#FFFFFF"), spacing=12 * s)

    stat_box = (m, 740 * s, w - m, 1020 * s)
    _card(draw, stat_box, _rgba("#0E172A", 225), _rgba(cfg.brand.accent_color_2, 185), s)
    mf, mw = _fit_text(draw, package.metric, stat_box[2] - stat_box[0] - 64 * s, 110 * s, 64 * s, 36 * s, bold=True)
    draw.multiline_text((stat_box[0] + 32 * s, stat_box[1] + 42 * s), mw, font=mf, fill=_rgba(cfg.brand.accent_color_2))
    rf, rw = _fit_text(draw, f"{package.roi} — {package.solution}", stat_box[2] - stat_box[0] - 64 * s, 100 * s, 30 * s, 20 * s, bold=False, spacing=8 * s)
    draw.multiline_text((stat_box[0] + 32 * s, stat_box[1] + 150 * s), rw, font=rf, fill=_rgba("#F8FAFC"), spacing=8 * s)

    qa_box = (m, 1065 * s, w - m, 1455 * s)
    _card(draw, qa_box, _rgba("#16213E", 235), _rgba(cfg.brand.accent_color, 195), s)
    draw.text((qa_box[0] + 32 * s, qa_box[1] + 30 * s), "ANKET • SİZİN EKİPTE DURUM NE?", font=_load_font(22 * s, bold=True), fill=_rgba(cfg.brand.accent_color_2))
    q_text = package.platform_texts["instagram"].first_comment or "Sizde bu süreç kaç saat sürüyor?"
    qf, qw = _fit_text(draw, q_text, qa_box[2] - qa_box[0] - 64 * s, 140 * s, 40 * s, 24 * s, bold=True, spacing=8 * s)
    draw.multiline_text((qa_box[0] + 32 * s, qa_box[1] + 82 * s), qw, font=qf, fill=_rgba("#FFFFFF"), spacing=8 * s)
    cf, cw_t = _fit_text(draw, package.cta, qa_box[2] - qa_box[0] - 64 * s, 80 * s, 32 * s, 22 * s, bold=True)
    draw.multiline_text((qa_box[0] + 32 * s, qa_box[1] + 275 * s), cw_t, font=cf, fill=_rgba(cfg.brand.accent_color_2))

    draw.text((m, 1500 * s), f"{cfg.brand.logo_text}   •   {cfg.brand.brand_handle}", font=_load_font(26 * s, bold=True), fill=_rgba(cfg.brand.muted_color))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").resize((cfg.render.story_w, cfg.render.story_h), resample=_resample()).save(out_path, format="PNG", optimize=True)
    return out_path


def _render_scene_frame(scene: SceneSpec, total_scenes: int, package: ContentPackage, out_path: Path) -> Path:
    cfg = load_config()
    size = (cfg.render.video_w, cfg.render.video_h)
    img = _bg_canvas(size, cfg.brand.bg_color, "#0B1220", cfg.brand.accent_color, cfg.brand.accent_color_2, 1)
    draw = ImageDraw.Draw(img)

    # Safe zones: top 220, bottom 360 (subtitles at y=1260..1550), right 140
    left = 84
    right_limit = size[0] - 150
    max_w = right_limit - left

    # Progress bar at top safe boundary
    bar_y = 215
    draw.rounded_rectangle((left, bar_y, right_limit, bar_y + 10), radius=5, fill=_rgba("#1E293B"))
    prog_w = int(max_w * (scene.index / max(1, total_scenes)))
    draw.rounded_rectangle((left, bar_y, left + max(24, prog_w), bar_y + 10), radius=5, fill=_rgba(cfg.brand.accent_color_2))

    _badge(draw, f"{scene.stage}  •  0{scene.index}/0{total_scenes}", left, 250, _rgba(cfg.brand.accent_color, 230), _rgba("#FFFFFF"), 1)

    hf, hw = _fit_text(draw, scene.headline, max_w, 340, 68, 38, bold=True, spacing=12)
    draw.multiline_text((left, 345), hw, font=hf, fill=_rgba("#FFFFFF"), spacing=12)

    card = (left, 725, right_limit, 1110)
    _card(draw, card, _rgba("#101B33", 225), _rgba(cfg.brand.accent_color, 175), 1)
    draw.text((card[0] + 32, card[1] + 30), package.pillar.upper(), font=_load_font(22, bold=True), fill=_rgba(cfg.brand.accent_color_2))
    sf, sw = _fit_text(draw, scene.subtext, card[2] - card[0] - 64, 260, 38, 24, bold=False, spacing=10)
    draw.multiline_text((card[0] + 32, card[1] + 82), sw, font=sf, fill=_rgba("#F8FAFC"), spacing=10)

    draw.text((left, 1155), f"{cfg.brand.logo_text}  •  {cfg.brand.brand_handle}", font=_load_font(26, bold=True), fill=_rgba(cfg.brand.muted_color))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"FFmpeg hatası: {err[-1200:]}")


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


async def _synth_edge_tts(text: str, voice: str, out_mp3: Path) -> tuple[bool, list[dict[str, Any]]]:
    try:
        import edge_tts
    except Exception:
        return False, []
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+3%", volume="+0%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+3%", volume="+0%")

    audio_chunks: list[bytes] = []
    words: list[dict[str, Any]] = []
    try:
        async for chunk in comm.stream():
            if not isinstance(chunk, dict):
                continue
            ctype = str(chunk.get("type") or "").lower()
            if ctype == "audio" and isinstance(chunk.get("data"), (bytes, bytearray)):
                audio_chunks.append(bytes(chunk["data"]))
            elif ctype in {"wordboundary", "word_boundary"}:
                w = str(chunk.get("text") or "").strip()
                if not w:
                    continue
                off = _norm_time(chunk.get("offset") or 0.0)
                dur = max(0.12, _norm_time(chunk.get("duration") or 0.22))
                words.append({"word": w, "start": off, "end": off + dur})
    except Exception:
        audio_chunks = []

    if audio_chunks:
        out_mp3.write_bytes(b"".join(audio_chunks))
        return out_mp3.exists() and out_mp3.stat().st_size > 0, words

    try:
        await edge_tts.Communicate(text=text, voice=voice).save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 0, []
    except Exception:
        return False, []


def _fmt_ass_ts(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m = (s_total // 60) % 60
    h = s_total // 3600
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _build_ass(words: list[dict[str, Any]], accent_hex: str, out_path: Path) -> Path:
    hi_bgr = _hex_to_bgr_ass(accent_hex)
    font_name = "Segoe UI" if os.name == "nt" else "Noto Sans"
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nScaledBorderAndShadow: yes\nWrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Velrix,{font_name},56,&H00{hi_bgr}&,&H00FFFFFF&,&H00080C18&,&H80000000&,1,0,0,0,100,100,0,0,1,5,1,2,72,150,390,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for i in range(0, len(words), 3):
        grp = words[i : i + 3]
        if not grp:
            continue
        start = float(grp[0]["start"])
        end = max(start + 0.3, float(grp[-1]["end"]))
        parts = []
        for w in grp:
            txt = str(w["word"]).replace("\\", "").replace("{", "").replace("}", "")
            cs = max(8, int(round(max(0.1, float(w["end"]) - float(w["start"])) * 100)))
            parts.append(f"{{\\kf{cs}}}{txt}")
        lines.append(f"Dialogue: 0,{_fmt_ass_ts(start)},{_fmt_ass_ts(end)},Velrix,,0,0,0,,{' '.join(parts)}")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def _scale_scenes(scenes: list[SceneSpec], target: float) -> list[SceneSpec]:
    total = sum(s.seconds for s in scenes) or 1.0
    factor = target / total
    out = [SceneSpec(s.index, s.stage, s.headline, s.subtext, s.voiceover, max(2.2, round(s.seconds * factor, 2))) for s in scenes]
    diff = round(target - sum(s.seconds for s in out), 2)
    out[-1].seconds = max(2.2, round(out[-1].seconds + diff, 2))
    return out


class MediaFactory:
    def __init__(self) -> None:
        self.cfg = load_config()

    def render_package(self, package: ContentPackage, out_dir: Path) -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp = out_dir / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)

        post_path = _render_post(package, out_dir / f"POST_{package.package_id}.png")
        story_path = _render_story(package, out_dir / f"STORY_{package.package_id}.png")

        voice_mp3 = tmp / "voice.mp3"
        try:
            voice_ok, words = asyncio.run(_synth_edge_tts(package.narration, self.cfg.brand.voice_name, voice_mp3))
        except Exception:
            voice_ok, words = False, []

        audio_input = voice_mp3
        if not voice_ok:
            audio_input = tmp / "silence.m4a"
            dur = max(22.0, sum(s.seconds for s in package.scenes))
            _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.2f}", "-c:a", "aac", "-b:a", "192k", str(audio_input)])
            words = []

        audio_dur = _ffprobe_duration(audio_input)
        target_dur = max(20.0, min(35.0, max(sum(s.seconds for s in package.scenes), audio_dur + 0.8)))
        scenes = _scale_scenes(package.scenes, target_dur)

        if not words:
            tokens = [t for t in package.narration.split() if t]
            step = max(0.18, (audio_dur or target_dur) / max(1, len(tokens)))
            words = [{"word": t, "start": idx * step, "end": (idx + 1) * step} for idx, t in enumerate(tokens)]

        clips: list[Path] = []
        for sc in scenes:
            png = _render_scene_frame(sc, len(scenes), package, tmp / f"scene_{sc.index:02d}.png")
            clip = tmp / f"scene_{sc.index:02d}.mp4"
            frames = max(30, int(round(sc.seconds * 30)))
            _run([
                "ffmpeg", "-y", "-loop", "1", "-i", png.name,
                "-vf", f"scale=1080:1920,zoompan=z='min(zoom+0.0008,1.09)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,format=yuv420p",
                "-t", f"{sc.seconds:.2f}", "-r", "30",
                "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
                clip.name,
            ], cwd=tmp)
            clips.append(clip)

        (tmp / "concat.txt").write_text("\n".join(f"file '{c.name}'" for c in clips), encoding="utf-8")
        _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "raw.mp4"], cwd=tmp)

        _build_ass(words, self.cfg.brand.accent_color_2, tmp / "subs.ass")
        final_video = out_dir / f"REEL_{package.package_id}.mp4"
        _run([
            "ffmpeg", "-y", "-i", "raw.mp4", "-i", audio_input.name,
            "-vf", "ass=subs.ass,format=yuv420p",
            "-af", "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-50dB,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo,apad",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
            "-crf", "19", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest",
            str(final_video),
        ], cwd=tmp)

        meta = out_dir / "metadata.json"
        meta.write_text(json.dumps(package.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"video": final_video, "post": post_path, "story": story_path, "metadata": meta}

    def cleanup_temp(self, out_dir: Path) -> None:
        tmp = out_dir / "_tmp"
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)