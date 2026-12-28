from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .audio_fx import produce_master_audio
from .config import load_config
from .content_brain import ContentPackage, SceneSpec
from .editorial_designer import EditorialDesigner
from .pexels_video_engine import PexelsVideoEngine


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"FFmpeg hatasi: {err[-1200:]}")


def _rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = hex_color.lstrip("#")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    paths = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for p in paths:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_minimal_hud(scene: SceneSpec, total: int, package: ContentPackage, out_png: Path) -> Path:
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Ust ve alt okunabilirlik icin zarif seffaf gradient (videonun merkezi %100 acik kalir)
    for y in range(0, 380, 6):
        a = int(170 * (1.0 - y / 380.0))
        d.rectangle((0, y, w, y + 6), fill=(5, 8, 22, a))
    for y in range(1260, h, 6):
        a = int(195 * ((y - 1260) / (h - 1260)))
        d.rectangle((0, y, w, y + 6), fill=(5, 8, 22, a))

    left, right_lim = 72, w - 148
    accent = {"crisis": "#F43F5E", "solution": "#22D3EE", "cta": "#8B5CF6"}.get(scene.mood, "#22D3EE")

    # 2px ince ilerleme cizgisi
    d.rounded_rectangle((left, 206, right_lim, 211), radius=3, fill=(255, 255, 255, 45))
    prog = int((right_lim - left) * (scene.index / max(1, total)))
    d.rounded_rectangle((left, 206, left + max(24, prog), 211), radius=3, fill=_rgba(accent, 240))

    # Sol ustte kilitli VELRIX AI prizma logosu
    cx, cy, r = left + 13, 240, 10
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=_rgba("#8B5CF6", 255))
    d.polygon([(cx, cy - 5), (cx + 5, cy), (cx, cy + 5), (cx - 5, cy)], fill=_rgba("#22D3EE", 255))
    d.text((left + 32, 227), "VELRIX AI", font=_load_font(23, bold=True), fill=(248, 250, 252, 245))

    # Yalnizca KPI olan sahnelerde 1px ince cam efektli veri kapsulu (gorseli bogmaz)
    if scene.kpi_badge:
        kf = _load_font(28, bold=True)
        bb = d.textbbox((0, 0), scene.kpi_badge, font=kf)
        kw, kh = bb[2] - bb[0], bb[3] - bb[1]
        kbox = (left, 282, min(right_lim, left + kw + 44), 282 + kh + 22)
        d.rounded_rectangle(kbox, radius=14, fill=(8, 13, 28, 205), outline=_rgba(accent, 210), width=2)
        d.text((kbox[0] + 22, kbox[1] + 9), scene.kpi_badge, font=kf, fill=_rgba(accent, 255))

    img.save(out_png, format="PNG")
    return out_png


class MediaFactory:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.pexels = PexelsVideoEngine()
        self.editorial = EditorialDesigner()

    def _assemble_xfade(self, clips: list[Path], slots: list[float], xfade_dur: float, out_name: str, tmp: Path) -> None:
        if len(clips) == 1:
            shutil.copy2(clips[0], tmp / out_name)
            return
        inputs: list[str] = []
        for c in clips:
            inputs.extend(["-i", c.name])
        parts: list[str] = []
        cur = "[0:v]"
        offset = 0.0
        transitions = ["fadeblack", "smoothleft", "dissolve", "wipeleft"]
        for i in range(len(clips) - 1):
            offset += slots[i]
            nxt = f"[v{i+1}]" if i < len(clips) - 2 else "[vout]"
            parts.append(f"{cur}[{i+1}:v]xfade=transition={transitions[i % len(transitions)]}:duration={xfade_dur:.2f}:offset={offset:.3f}{nxt}")
            cur = nxt
        _run([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", ";".join(parts),
            "-map", "[vout]",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
            out_name,
        ], cwd=tmp)

    def render_package(self, package: ContentPackage, out_dir: Path) -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp = out_dir / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)

        # 1) Ses + SFX + dark bed + CapCut/Bloomberg ASS altyazi
        audio_bundle = produce_master_audio(package.scenes, tmp)
        scene_results = audio_bundle.scene_results

        slots: list[float] = []
        for i, sr in enumerate(scene_results):
            if i + 1 < len(scene_results):
                slots.append(max(1.5, round(scene_results[i + 1].start_at - sr.start_at, 3)))
            else:
                slots.append(max(1.8, round(audio_bundle.total_duration - sr.start_at, 3)))

        xfade_dur = 0.12
        scene_clips: list[Path] = []
        video_sources: list[str] = []
        hero_frame: Path | None = None

        # 2) Her sahne icin gercek Pexels 4K/HD dikey video + minimal Linear HUD bindirme
        for i, (sc, slot_sec) in enumerate(zip(package.scenes, slots)):
            clip_dur = slot_sec + (xfade_dur if i < len(package.scenes) - 1 else 0.0)
            asset = self.pexels.get_scene_clip(sc.index, sc.image_prompt or sc.headline, sc.mood, clip_dur, tmp)
            video_sources.append(asset.source)

            if hero_frame is None and asset.source in {"pexels_video", "pixabay_video"}:
                hf = tmp / "hero_frame.png"
                try:
                    _run(["ffmpeg", "-y", "-ss", "0.5", "-i", asset.clip_path.name, "-vframes", "1", hf.name], cwd=tmp)
                    if hf.exists():
                        hero_frame = hf
                except Exception:
                    pass

            hud_png = _render_minimal_hud(sc, len(package.scenes), package, tmp / f"hud_{sc.index:02d}.png")
            comp_mp4 = tmp / f"comp_{sc.index:02d}.mp4"
            _run([
                "ffmpeg", "-y",
                "-i", asset.clip_path.name,
                "-i", hud_png.name,
                "-filter_complex", "[0:v][1:v]overlay=0:0,format=yuv420p[v]",
                "-map", "[v]",
                "-t", f"{clip_dur:.3f}", "-r", "30",
                "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
                comp_mp4.name,
            ], cwd=tmp)
            scene_clips.append(comp_mp4)

        try:
            self._assemble_xfade(scene_clips, slots, xfade_dur, "joined.mp4", tmp)
        except Exception:
            (tmp / "concat.txt").write_text("\n".join(f"file '{c.name}'" for c in scene_clips), encoding="utf-8")
            _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "joined.mp4"], cwd=tmp)

        final_video = out_dir / f"REEL_{package.package_id}.mp4"
        _run([
            "ffmpeg", "-y",
            "-i", "joined.mp4",
            "-i", audio_bundle.master_audio.name,
            "-vf", f"ass={audio_bundle.ass_path.name},format=yuv420p",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
            "-crf", "19", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", "-shortest",
            str(final_video),
        ], cwd=tmp)

        ep_num = int((package.metadata or {}).get("episode_number") or 1)
        tmpl = ["a", "b", "c"][ep_num % 3]
        post_path = self.editorial.render_post(package, out_dir / f"POST_{package.package_id}.png", photo_path=hero_frame, template=tmpl)
        story_path = self.editorial.render_story(package, out_dir / f"STORY_{package.package_id}.png", photo_path=hero_frame)

        package.metadata["video_sources"] = video_sources
        package.metadata["post_template"] = tmpl
        package.metadata["actual_duration"] = round(audio_bundle.total_duration, 2)
        meta = out_dir / "metadata.json"
        meta.write_text(json.dumps(package.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"video": final_video, "post": post_path, "story": story_path, "metadata": meta}

    def cleanup_temp(self, out_dir: Path) -> None:
        tmp = out_dir / "_tmp"
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)