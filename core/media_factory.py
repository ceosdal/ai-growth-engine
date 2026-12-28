from __future__ import annotations

import json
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


def _render_hud(scene: SceneSpec, total: int, out_png: Path) -> Path:
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    for y in range(0, 360, 6):
        d.rectangle((0, y, w, y + 6), fill=(5, 8, 22, int(175 * (1.0 - y / 360.0))))
    for y in range(1240, h, 6):
        d.rectangle((0, y, w, y + 6), fill=(5, 8, 22, int(205 * ((y - 1240) / (h - 1240)))))

    left, right_lim = 72, w - 148
    accent = {"crisis": "#F43F5E", "solution": "#22D3EE", "cta": "#8B5CF6"}.get(scene.mood, "#22D3EE")

    d.rounded_rectangle((left, 206, right_lim, 211), radius=3, fill=(255, 255, 255, 45))
    prog = int((right_lim - left) * (scene.index / max(1, total)))
    d.rounded_rectangle((left, 206, left + max(24, prog), 211), radius=3, fill=_rgba(accent, 240))

    cx, cy, r = left + 13, 240, 10
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=_rgba("#8B5CF6", 255))
    d.polygon([(cx, cy - 5), (cx + 5, cy), (cx, cy + 5), (cx - 5, cy)], fill=_rgba("#22D3EE", 255))
    d.text((left + 32, 227), "VELRIX AI", font=_load_font(23, bold=True), fill=(248, 250, 252, 245))

    if scene.kpi_badge:
        kf = _load_font(28, bold=True)
        bb = d.textbbox((0, 0), scene.kpi_badge, font=kf)
        kw, kh = bb[2] - bb[0], bb[3] - bb[1]
        kbox = (left, 282, min(right_lim, left + kw + 44), 282 + kh + 22)
        d.rounded_rectangle(kbox, radius=14, fill=(8, 13, 28, 215), outline=_rgba(accent, 220), width=2)
        d.text((kbox[0] + 22, kbox[1] + 9), scene.kpi_badge, font=kf, fill=_rgba(accent, 255))

    img.save(out_png, format="PNG")
    return out_png


class MediaFactory:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.pexels = PexelsVideoEngine()
        self.editorial = EditorialDesigner()

    def render_package(self, package: ContentPackage, out_dir: Path) -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp = out_dir / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)

        # 1) Once sesleri uret ve her sahnenin kesin suresini olc
        audio_bundle = produce_master_audio(package.scenes, tmp)
        scene_results = audio_bundle.scene_results

        scene_clips: list[Path] = []
        video_sources: list[str] = []
        hero_frame: Path | None = None

        # 2) Her sahne klibi birebir kendi ses suresine (sr.duration) kilitlenir -> SIFIR KAYMA
        for sc, sr in zip(package.scenes, scene_results):
            clip_dur = sr.duration
            asset = self.pexels.get_scene_clip(sc.index, f"{sc.headline} {sc.voiceover} {sc.image_prompt}", sc.mood, clip_dur, tmp)
            video_sources.append(asset.source)

            if hero_frame is None and asset.source in {"pexels_video", "pixabay_video"}:
                hf = tmp / "hero_frame.png"
                try:
                    _run(["ffmpeg", "-y", "-ss", "0.4", "-i", asset.clip_path.name, "-vframes", "1", hf.name], cwd=tmp)
                    if hf.exists():
                        hero_frame = hf
                except Exception:
                    pass

            hud_png = _render_hud(sc, len(package.scenes), tmp / f"hud_{sc.index:02d}.png")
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

        # 3) Keskin senkron birlestirme (xfade kaymasi olmadan)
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