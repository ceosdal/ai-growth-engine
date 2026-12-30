from __future__ import annotations
import argparse, json, random
from datetime import datetime, timedelta
from pathlib import Path

CTA_FOOTER = (
    "\n\n---\n"
    "Üretim ve operasyon süreçlerinizde manuel iş yükünü azaltmak için:\n"
    "Ücretsiz 15 dk analiz: https://velrix-ai.tech\n"
    "Veya DM'den 'ANALİZ' yazın."
)

def build_schedule(day_str: str, base_dir: Path) -> Path:
    day_dir = base_dir / day_str
    day_dir.mkdir(parents=True, exist_ok=True)

    videos = sorted(day_dir.glob("*.mp4"))
    images = sorted([p for p in day_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])

    stories = [p for p in images if "story" in p.name.lower() or p.name.lower().startswith("s0")]
    posts = [p for p in images if p not in stories]

    rng = random.Random(day_str)
    queue = []

    def add_items(files: list[Path], item_type: str, start_hour: int, gap_min_range: tuple[int, int]):
        t = datetime.strptime(f"{day_str} {start_hour:02d}:00", "%Y-%m-%d %H:%M")
        for idx, f in enumerate(files):
            if idx > 0:
                gap = rng.randint(*gap_min_range)
                jitter = rng.randint(-6, 9)
                t += timedelta(minutes=gap + jitter)
            else:
                t += timedelta(minutes=rng.randint(0, 12))
            if t.date() != datetime.strptime(day_str, "%Y-%m-%d").date():
                break
            title = f.stem.replace("_", " ").title()
            caption = f"{title}{CTA_FOOTER}" if item_type != "story" else ""
            queue.append({
                "time": t.strftime("%H:%M"),
                "type": item_type,
                "file": str(f.relative_to(base_dir.parent)).replace("\\", "/"),
                "caption": caption,
            })

    # İnsan gibi aralikli dagitim:
    # Story: 09:00'dan itibaren ~2 - 2.5 saat ara
    # Post:  10:00'dan itibaren ~6 saat ara
    # Video: 11:00'dan itibaren ~3.5 - 4.5 saat ara
    add_items(stories, "story", 9, (120, 150))
    add_items(posts, "post", 10, (345, 375))
    add_items(videos, "video", 11, (210, 270))

    queue.sort(key=lambda x: x["time"])
    out_file = day_dir / "queue.json"
    out_file.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_file

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=(datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"))
    args = ap.parse_args()
    out_path = build_schedule(args.date, Path("out"))
    print(f"[TAMAM] Kuyruk olusturuldu: {out_path}")

if __name__ == "__main__":
    main()
