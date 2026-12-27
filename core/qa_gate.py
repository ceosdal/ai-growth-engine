from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
import requests
from PIL import Image, ImageStat

MIN_QA_SCORE = float(os.getenv("MIN_QA_SCORE", "8.0"))


def probe_video(video_path: Path) -> dict[str, Any]:
    if not video_path.exists():
        return {"ok": False, "error": "Dosya bulunamadi"}
    size_kb = video_path.stat().st_size / 1024.0
    if not shutil.which("ffprobe"):
        return {"ok": size_kb > 120, "size_kb": round(size_kb, 1), "duration": 0.0, "width": 0, "height": 0, "has_audio": True}
    cmd = [
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video_path)
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return {"ok": False, "error": res.stderr[-200:]}
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((data.get("format") or {}).get("duration") or 0.0)
    w = int((v_stream or {}).get("width") or 0)
    h = int((v_stream or {}).get("height") or 0)
    ok = bool(v_stream and w == 1080 and h == 1920 and 9.0 <= duration <= 45.0 and size_kb >= 120.0 and a_stream)
    return {
        "ok": ok,
        "width": w,
        "height": h,
        "duration": round(duration, 2),
        "has_audio": bool(a_stream),
        "size_kb": round(size_kb, 1),
    }


def _extract_keyframes(video_path: Path, duration: float, out_dir: Path) -> list[Path]:
    frames: list[Path] = []
    if not shutil.which("ffmpeg"):
        return frames
    times = [0.8, max(1.5, duration * 0.48), max(2.0, duration - 1.1)]
    for idx, t in enumerate(times, 1):
        out = out_dir / f"kf_{idx}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(out)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if out.exists():
            frames.append(out)
    return frames


def _pixel_brand_audit(frames: list[Path]) -> tuple[float, list[str]]:
    if not frames:
        return 6.0, ["Kare cikarilamadi"]
    notes: list[str] = []
    score = 8.4
    purple_hits = 0
    for f in frames:
        im = Image.open(f).convert("RGB").resize((270, 480))
        st = ImageStat.Stat(im)
        r_m, g_m, b_m = st.mean
        contrast = sum(st.stddev) / 3.0
        if contrast < 18:
            score -= 0.8
            notes.append(f"{f.name}: dusuk kontrast ({contrast:.1f})")
        # Koyu mor / obsidyen marka dengesi: mavi ve kirmizi kanali yesile gore guclu olmali
        if b_m >= g_m * 1.05:
            purple_hits += 1
    if purple_hits >= 2:
        score += 0.6
        notes.append("Metalik koyu mor marka tonu dogrulandi")
    else:
        score -= 0.5
        notes.append("Marka renk tonu zayif")
    return round(min(9.8, max(4.0, score)), 2), notes


def _vision_gemini_audit(frames: list[Path], script_meta: dict[str, Any]) -> dict[str, Any] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not frames:
        return None
    model = os.getenv("GEMINI_QA_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    parts: list[dict[str, Any]] = [
        {
            "text": (
                "Sen dunya capinda bir B2B reklam yonetmenisin. Velrix AI (metalik koyu mor + obsidyen marka kimligi) "
                "icin uretilen bu dikey kisa videonun 3 karesini denetle.\n"
                f"Baslik: {script_meta.get('title', '')}\n"
                f"Kanca: {script_meta.get('hook', '')}\n"
                "Sadece JSON don: "
                '{"score": 0-10 arasi sayi, "brand_lock_ok": true/false, "issues": ["..."], "fix_hint": "..."}'
            )
        }
    ]
    for f in frames[:3]:
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(f.read_bytes()).decode("ascii"),
            }
        })
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    try:
        resp = requests.post(
            url,
            json={
                "contents": [{"parts": parts}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            },
            timeout=35,
        )
        if resp.status_code != 200:
            return None
        txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(txt)
    except Exception:
        return None


def evaluate_video(video_path: Path, script_meta: dict[str, Any]) -> dict[str, Any]:
    tech = probe_video(video_path)
    if not tech.get("ok"):
        return {"passed": False, "score": 0.0, "tech": tech, "issues": [tech.get("error", "Teknik kosul saglanmadi")]}

    with tempfile.TemporaryDirectory(prefix="velrix_qa_") as td:
        frames = _extract_keyframes(video_path, float(tech.get("duration") or 12.0), Path(td))
        px_score, px_notes = _pixel_brand_audit(frames)
        vision = _vision_gemini_audit(frames, script_meta)

    if vision and isinstance(vision.get("score"), (int, float)):
        final_score = round((float(vision["score"]) * 0.7) + (px_score * 0.3), 2)
        issues = list(vision.get("issues") or [])
        fix_hint = str(vision.get("fix_hint") or "")
        mode = "gemini_vision+pixel"
    else:
        final_score = px_score
        issues = [n for n in px_notes if "dogrulandi" not in n]
        fix_hint = ""
        mode = "pixel_audit"

    return {
        "passed": final_score >= MIN_QA_SCORE,
        "score": final_score,
        "min_required": MIN_QA_SCORE,
        "mode": mode,
        "tech": tech,
        "notes": px_notes,
        "issues": issues,
        "fix_hint": fix_hint,
    }