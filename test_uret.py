import json
from pathlib import Path
from core.analytics_optimizer import init_db
from core.brain import generate_b2b_video_package
from core.video_engine import build_video

init_db()
brand = json.loads(Path("brand_memory.json").read_text(encoding="utf-8"))

paket = generate_b2b_video_package(
    brand_memory=brand,
    learning_context={},
    market_signals=["Üretim ve sanayi şirketlerinde manuel evrak ve onay süreçlerinin dijitalleştirilmesi"],
    platform="instagram",
)

print("Başlık:", paket["title"])
print("Açıklama:\n", paket["caption"])
print("Hashtagler:", " ".join(paket["hashtags"]))

video_yolu = build_video(
    brand_name=brand["brand_name"],
    scenes=paket["scenes"],
    output_mp4=Path("cikti/ilk_video.mp4"),
    work_dir=Path("cikti/gecici"),
)
print("\nVideo hazır:", video_yolu)