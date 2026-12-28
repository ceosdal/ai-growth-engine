from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path

VAULT_DIR = Path("flow_vault")
REMOTION_DIR = Path("remotion_studio")
PUBLIC_CLIPS = REMOTION_DIR / "public" / "clips"
EPISODE_JSON = REMOTION_DIR / "src" / "episode_data.json"
REGISTRY_JSON = Path("data/oss_registry.json")
STAGES = ["01_kriz", "02_kaos", "03_velrix", "04_final"]
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}


def build_and_render_remotion_episode() -> Path:
    reg = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    print(f"[OSS-Registry] Aktif motor: {reg['repositories']['video_composition']['repo']}")

    PUBLIC_CLIPS.mkdir(parents=True, exist_ok=True)
    for old in PUBLIC_CLIPS.glob("*.mp4"):
        old.unlink(missing_ok=True)

    scenario = [
        {"stage": "01_kriz", "badge": "PATRON • CUMA 17:55", "text": "14 tedarikçi PDF'ini 10 dakikada kıyasla yoksa çıkış yok"},
        {"stage": "02_kaos", "badge": "İÇ SES", "text": "4 saatlik Excel işi bu çayım bile soğudu"},
        {"stage": "03_velrix", "badge": "VELRIX AI • 8 SANİYE", "text": "Tek tıkla tarandı en kârlı teklif hazır"},
        {"stage": "04_final", "badge": "PATRON ŞOKTA", "text": "8 saniye mi çayını tazele erken çıkıyorsun"},
    ]

    acts_out = []
    for idx, item in enumerate(scenario):
        folder = VAULT_DIR / item["stage"]
        clips = sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS])
        if not clips:
            raise RuntimeError(f"Klasor bos: {folder}")
        src = random.choice(clips)
        dst_name = f"act_{idx}.mp4"
        dst = PUBLIC_CLIPS / dst_name

        trim_start = 1.35 if ("exhausted_engineer" in src.name.lower() or "6278db2f" in src.name.lower()) else 0.05
        dur_sec = 2.6
        subprocess.run(
            [
                "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(src),
                "-t", f"{dur_sec:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-c:a", "aac", "-b:a", "192k", str(dst),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        acts_out.append({
            "stage": item["stage"],
            "clip": dst_name,
            "badge": item["badge"],
            "text": item["text"],
            "durationFrames": int(dur_sec * 30),
        })

    EPISODE_JSON.write_text(json.dumps({"acts": acts_out}, ensure_ascii=False, indent=2), encoding="utf-8")
    out_mp4 = Path("output/studio_preview/Velrix_Remotion_Cinema.mp4")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    print("[Remotion] TypeScript/React kinetik sinema render basliyor...")
    subprocess.run("npm run render", cwd=str(REMOTION_DIR), shell=True, check=True)
    return out_mp4


if __name__ == "__main__":
    out = build_and_render_remotion_episode()
    print(f"[Remotion] TAMAMLANDI: {out.resolve()}")