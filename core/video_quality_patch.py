from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except Exception:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _theme_from_scenes(scenes: list[dict[str, Any]], fallback: str = "cyber_slate") -> str:
    if not scenes:
        return fallback
    first = scenes[0] if isinstance(scenes[0], dict) else {}
    layout = _clean(first.get("layout") or "").lower()
    hook = _clean(first.get("hook_type") or first.get("angle") or first.get("headline") or "").lower()

    if layout == "comparison" or any(key in hook for key in ["karşı", "before", "after", "fark", "vs"]):
        return "industrial_amber"
    if layout == "metric_bar" or any(key in hook for key in ["roi", "maliyet", "kayıp", "süre"]):
        return "executive_emerald"
    if layout == "steps":
        return "cyber_slate"
    return fallback


def _run_cmd(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"Komut hatası ({cmd[0]}):\n{res.stderr[-1200:]}")


def _premium_reencode(input_mp4: Path, output_mp4: Path, *, duration_sec: float) -> Path:
    export_preset = (os.getenv("VELRIX_VIDEO_EXPORT_PRESET") or "slow").strip() or "slow"
    export_crf = _env_int("VELRIX_VIDEO_EXPORT_CRF", 18)
    export_audio_kbps = _env_int("VELRIX_VIDEO_EXPORT_AUDIO_KBPS", 160)
    sharpen = (os.getenv("VELRIX_VIDEO_SHARPEN") or "1").strip() != "0"
    denoise = (os.getenv("VELRIX_VIDEO_DENOISE") or "1").strip() != "0"

    vf_parts = ["scale=1080:1920:flags=lanczos"]
    if denoise:
        vf_parts.append("hqdn3d=1.2:1.2:6:6")
    if sharpen:
        vf_parts.append("unsharp=5:5:0.28:3:3:0.0")
    vf_parts.append("format=yuv420p")
    vf = ",".join(vf_parts)

    af_parts = [f"loudnorm=I=-14:TP=-1.5:LRA=11"]
    if _env_bool("VELRIX_VIDEO_AUDIO_COMPRESS", True):
        af_parts.insert(0, "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=120")
    af = ",".join(af_parts)

    tmp_out = output_mp4.with_suffix(".premium.tmp.mp4")
    _run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_mp4),
            "-vf",
            vf,
            "-af",
            af,
            "-c:v",
            "libx264",
            "-crf",
            str(export_crf),
            "-preset",
            export_preset,
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            f"{export_audio_kbps}k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-t",
            f"{duration_sec:.3f}",
            str(tmp_out),
        ]
    )

    if output_mp4.exists():
        output_mp4.unlink()
    tmp_out.replace(output_mp4)
    return output_mp4


def apply_video_quality_patch() -> None:
    """Apply a premium post-processing layer to the video engine."""
    try:
        from core import video_engine as ve
    except Exception:
        return

    if getattr(ve, "_velrix_video_quality_patch_applied", False):
        return

    original_build_video = ve.build_video
    original_tts = getattr(ve, "_tts_with_timings", None)
    original_fetch_bg = getattr(ve, "_fetch_ai_background", None)

    async def wrapped_tts(text: str, output_mp3: Path, voice: str = "tr-TR-AhmetNeural", rate: str = "+22%"):
        # Daha doğal, premium okunabilirlik için hız kısılır.
        if isinstance(rate, str) and rate.endswith("%"):
            try:
                val = int(rate.replace("+", "").replace("%", ""))
            except Exception:
                val = 10
        else:
            val = 10
        val = max(6, min(val, 11))
        return await original_tts(text, output_mp3, voice=voice, rate=f"+{val}%")

    def wrapped_fetch_bg(scene: dict, width: int, height: int):
        if not _env_bool("VELRIX_ENABLE_AI_BACKGROUND", False):
            return None
        if original_fetch_bg is None:
            return None
        bg = original_fetch_bg(scene, width, height)
        return bg

    def wrapped_build_video(
        brand_name: str,
        scenes: list[dict],
        output_mp4: Path,
        work_dir: Path,
        theme_name: str = "cyber_slate",
    ) -> tuple[Path, float]:
        requested_theme = (os.getenv("VELRIX_VIDEO_THEME") or "").strip() or theme_name
        if requested_theme == "cyber_slate":
            requested_theme = _theme_from_scenes(scenes, fallback=requested_theme)

        out_path, duration_sec = original_build_video(
            brand_name=brand_name,
            scenes=scenes,
            output_mp4=output_mp4,
            work_dir=work_dir,
            theme_name=requested_theme,
        )

        # Final post-process: cleaner encoding and slightly more premium finishing pass.
        try:
            return _premium_reencode(out_path, out_path, duration_sec=duration_sec), duration_sec
        except Exception:
            return out_path, duration_sec

    if original_tts is not None:
        ve._tts_with_timings = wrapped_tts  # type: ignore[assignment]
    if original_fetch_bg is not None:
        ve._fetch_ai_background = wrapped_fetch_bg  # type: ignore[assignment]
    ve.build_video = wrapped_build_video  # type: ignore[assignment]
    ve._velrix_video_quality_patch_applied = True
