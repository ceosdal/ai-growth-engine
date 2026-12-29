from __future__ import annotations
import argparse, json, math, os, subprocess, sys, tempfile
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from .config import TZ_TR, load_config
from .content_brain import ContentBrain, ContentPackage, PlatformCopy, SceneSpec
from .memory_store import ApexMemory
from .qa_gate import QualityGate, QualityGateError

def _now() -> str:
    return datetime.now(TZ_TR).isoformat()

def _rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = hex_color.lstrip("#")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha

def _resample() -> int:
    return getattr(Image, "Resampling", Image).LANCZOS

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

def _measure(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, spacing: int = 8) -> tuple[int, int]:
    bb = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="left")
    return bb[2] - bb[0], bb[3] - bb[1]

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

def _fit_text(draw: ImageDraw.ImageDraw, text: str, max_w: int, max_h: int, start: int, min_size: int, bold: bool = False, spacing: int = 8) -> tuple[ImageFont.ImageFont, str]:
    size = start
    while size >= min_size:
        f = _load_font(size, bold=bold)
        wr = _wrap(draw, text, f, max_w)
        w, h = _measure(draw, wr, f, spacing=spacing)
        if w <= max_w and h <= max_h:
            return f, wr
        size -= 2
    f = _load_font(min_size, bold=bold)
    return f, _wrap(draw, text, f, max_w)

def _draw_logo(draw: ImageDraw.ImageDraw, x: int, y: int, s: int) -> None:
    cx, cy, r = x + 15 * s, y + 16 * s, 12 * s
    draw.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=_rgba("#8B5CF6", 255))
    draw.polygon([(cx, cy - r // 2), (cx + r // 2, cy), (cx, cy + r // 2), (cx - r // 2, cy)], fill=_rgba("#22D3EE", 255))
    draw.text((x + 38 * s, y + 1 * s), "VELRIX AI", font=_load_font(27 * s, bold=True), fill=_rgba("#F8FAFC", 255))

def _brand_bg(size: tuple[int, int]) -> Image.Image:
    w, h = size
    base = Image.new("RGBA", size, _rgba("#050816"))
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((int(w * 0.55), -int(h * 0.10), int(w * 1.15), int(h * 0.36)), fill=_rgba("#8B5CF6", 75))
    gd.ellipse((-int(w * 0.15), int(h * 0.65), int(w * 0.45), int(h * 1.10)), fill=_rgba("#22D3EE", 45))
    return Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(105)))

def _draw_card(size: tuple[int, int], title: str, subtitle: str, metric: str, body: str, cta: str) -> Image.Image:
    w, h = size
    img = _brand_bg(size)
    d = ImageDraw.Draw(img)
    m = 72
    _draw_logo(d, m, 66, 1)
    pill = "KURUMSAL AI RAPORU"
    pf = _load_font(20, bold=True)
    pw, ph = _measure(d, pill, pf, spacing=0)
    pbox = (w - m - pw - 32, 64, w - m, 64 + ph + 18)
    d.rounded_rectangle(pbox, radius=999, fill=(15, 23, 42, 210), outline=_rgba("#22D3EE", 150), width=2)
    d.text((pbox[0] + 16, pbox[1] + 8), pill, font=pf, fill=_rgba("#22D3EE"))
    d.line((m, 128, w - m, 128), fill=(255, 255, 255, 36), width=1)
    tf, tw = _fit_text(d, title, w - 2 * m, 235, 64, 38, bold=True, spacing=10)
    d.multiline_text((m, 165), tw, font=tf, fill=_rgba("#F8FAFC"), spacing=10)
    d.rounded_rectangle((m, 435, w - m, 735), radius=24, fill=(9, 14, 28, 232), outline=(255, 255, 255, 42), width=2)
    mf, mw = _fit_text(d, metric, w - 2 * m - 60, 90, 66, 36, bold=True)
    d.multiline_text((m + 30, 435 + 28), mw, font=mf, fill=_rgba("#22D3EE"))
    d.text((m + 30, 435 + 118), subtitle[:90], font=_load_font(25), fill=_rgba("#CBD5E1"))
    bx1, bx2 = m + 30, w - m - 30
    bar_w = bx2 - bx1
    d.text((bx1, 435 + 168), "MANUEL SÜREÇ", font=_load_font(18, bold=True), fill=_rgba("#F43F5E"))
    d.rounded_rectangle((bx1, 435 + 196, bx2, 435 + 214), radius=9, fill=(30, 41, 59, 220))
    d.rounded_rectangle((bx1, 435 + 196, bx1 + int(bar_w * 0.92), 435 + 214), radius=9, fill=_rgba("#F43F5E", 230))
    d.text((bx1, 435 + 230), "VELRIX AI OTOMASYONU", font=_load_font(18, bold=True), fill=_rgba("#22D3EE"))
    d.rounded_rectangle((bx1, 435 + 258, bx2, 435 + 276), radius=9, fill=(30, 41, 59, 220))
    d.rounded_rectangle((bx1, 435 + 258, bx1 + int(bar_w * 0.14), 435 + 276), radius=9, fill=_rgba("#22D3EE", 255))
    gap = 22
    cw = (w - 2 * m - gap) // 2
    for box, lbl, txt, col in [((m, 765, m + cw, 1020), "MEVCUT KAYIP", body, "#F43F5E"), ((m + cw + gap, 765, w - m, 1020), "VELRIX ÇÖZÜMÜ", cta, "#22D3EE")]:
        d.rounded_rectangle(box, radius=20, fill=(10, 15, 30, 228), outline=(255, 255, 255, 34), width=1)
        d.text((box[0] + 24, box[1] + 22), lbl, font=_load_font(20, bold=True), fill=_rgba(col))
        bf, bw = _fit_text(d, txt, box[2] - box[0] - 48, 175, 27, 18, bold=False, spacing=7)
        d.multiline_text((box[0] + 24, box[1] + 62), bw, font=bf, fill=_rgba("#F1F5F9"), spacing=7)
    cbox = (m, 1050, w - m, 1185)
    d.rounded_rectangle(cbox, radius=20, fill=(18, 26, 52, 240), outline=_rgba("#8B5CF6", 200), width=2)
    cf, cw_t = _fit_text(d, "48 Saat Ücretsiz Pilot • Yoruma VELRIX Yaz", cbox[2] - cbox[0] - 56, 52, 32, 22, bold=True)
    d.multiline_text((cbox[0] + 28, cbox[1] + 28), cw_t, font=cf, fill=_rgba("#FFFFFF"))
    d.text((cbox[0] + 28, cbox[1] + 84), "Kendi şirket verinizle risksiz canlı test ve ROI raporu.", font=_load_font(22), fill=_rgba("#94A3B8"))
    d.line((m, 1218, w - m, 1218), fill=(255, 255, 255, 28), width=1)
    d.text((m, 1240), "velrix.ai   •   @velrix_ai", font=_load_font(22, bold=True), fill=_rgba("#94A3B8"))
    return img.convert("RGB").resize(size, resample=_resample())

def _render_post(package: ContentPackage, out_path: Path) -> Path:
    img = _draw_card((1080, 1350), package.hook, package.problem, package.metric, package.problem, package.solution)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    return out_path

def _render_story(package: ContentPackage, out_path: Path) -> Path:
    img = _brand_bg((1080, 1920))
    d = ImageDraw.Draw(img)
    m = 78
    _draw_logo(d, m, 280, 1)
    hf, hw = _fit_text(d, package.hook, 1080 - 2 * m, 310, 66, 38, bold=True, spacing=12)
    d.multiline_text((m, 375), hw, font=hf, fill=_rgba("#F8FAFC"), spacing=12)
    sbox = (m, 725, 1080 - m, 1020)
    d.rounded_rectangle(sbox, radius=24, fill=(10, 15, 30, 232), outline=_rgba("#22D3EE", 165), width=2)
    mf, mw = _fit_text(d, package.metric, sbox[2] - sbox[0] - 56, 96, 62, 34, bold=True)
    d.multiline_text((sbox[0] + 28, sbox[1] + 32), mw, font=mf, fill=_rgba("#22D3EE"))
    rf, rw = _fit_text(d, f"{package.roi} — {package.solution}", sbox[2] - sbox[0] - 56, 125, 28, 20, bold=False, spacing=8)
    d.multiline_text((sbox[0] + 28, sbox[1] + 138), rw, font=rf, fill=_rgba("#E2E8F0"), spacing=8)
    qbox = (m, 1065, 1080 - m, 1445)
    d.rounded_rectangle(qbox, radius=24, fill=(18, 26, 52, 238), outline=_rgba("#8B5CF6", 190), width=2)
    d.text((qbox[0] + 28, qbox[1] + 28), "48 SAAT ÜCRETSİZ PİLOT", font=_load_font(22, bold=True), fill=_rgba("#22D3EE"))
    qf, qw = _fit_text(d, "Şirketinizde en çok zaman kaybettiren belge veya onay süreci hangisi?", qbox[2] - qbox[0] - 56, 145, 38, 24, bold=True, spacing=9)
    d.multiline_text((qbox[0] + 28, qbox[1] + 78), qw, font=qf, fill=_rgba("#F8FAFC"), spacing=9)
    d.text((qbox[0] + 28, qbox[1] + 292), package.cta[:66], font=_load_font(24, bold=True), fill=_rgba("#8B5CF6"))
    img = img.filter(ImageFilter.UnsharpMask(radius=1.6, percent=130, threshold=2))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").resize((1080, 1920), resample=_resample()).save(out_path, format="PNG", optimize=True)
    return out_path

def _render_scene(scene: SceneSpec, out_path: Path) -> Path:
    img = _brand_bg((1080, 1920))
    d = ImageDraw.Draw(img)
    m = 72
    _draw_logo(d, m, 66, 1)
    d.text((m, 260), scene.stage, font=_load_font(22, bold=True), fill=_rgba("#22D3EE"))
    hf, hw = _fit_text(d, scene.headline, 1080 - 2 * m, 220, 60, 34, bold=True, spacing=10)
    d.multiline_text((m, 320), hw, font=hf, fill=_rgba("#F8FAFC"), spacing=10)
    sf, sw = _fit_text(d, scene.subtext, 1080 - 2 * m, 320, 34, 22, bold=False, spacing=8)
    d.multiline_text((m, 570), sw, font=sf, fill=_rgba("#CBD5E1"), spacing=8)
    kbox = (m, 930, 1080 - m, 1045)
    d.rounded_rectangle(kbox, radius=20, fill=(18, 26, 52, 220), outline=_rgba("#8B5CF6", 160), width=2)
    d.text((kbox[0] + 24, kbox[1] + 22), scene.kpi_badge, font=_load_font(30, bold=True), fill=_rgba("#22D3EE"))
    d.text((m, 1110), scene.voiceover, font=_load_font(24), fill=_rgba("#F1F5F9"))
    d.text((m, 1180), f"{scene.mood.upper()}  •  {scene.seconds:.1f}s", font=_load_font(19, bold=True), fill=_rgba("#94A3B8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").resize((1080, 1920), resample=_resample()).save(out_path, format="PNG", optimize=True)
    return out_path

def _run(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"FFmpeg hatasi: {err[-1200:]}")

def _make_audio(duration: float, out_wav: Path) -> Path:
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={duration:.3f}", "-filter:a", "volume=0.08", str(out_wav)])
    return out_wav

def _generate_local_bundle(package: ContentPackage, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    scene_paths = []
    total = 0.0
    for scene in package.scenes:
        total += max(1.6, float(scene.seconds))
        scene_paths.append(_render_scene(scene, tmp / f"scene_{scene.index:02d}.png"))
    post = _render_post(package, out_dir / f"POST_{package.package_id}.png")
    story = _render_story(package, out_dir / f"STORY_{package.package_id}.png")
    clips = []
    for scene, img_path in zip(package.scenes, scene_paths):
        clip = tmp / f"clip_{scene.index:02d}.mp4"
        _run(["ffmpeg", "-y", "-loop", "1", "-i", str(img_path), "-t", f"{max(1.6, scene.seconds):.3f}", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast", str(clip)])
        clips.append(clip)
    concat = tmp / "concat.txt"
    concat.write_text("\n".join(f"file '{c.name}'" for c in clips), encoding="utf-8")
    joined = tmp / "joined.mp4"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(joined)], cwd=tmp)
    audio = _make_audio(total, tmp / "tone.wav")
    video = out_dir / f"REEL_{package.package_id}.mp4"
    _run(["ffmpeg", "-y", "-i", str(joined), "-i", str(audio), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(video)])
    meta = out_dir / "metadata.json"
    meta.write_text(json.dumps(package.to_dict() | {"video_sources": ["local_scene_renderer"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"video": video, "post": post, "story": story, "metadata": meta}

def _cooldown_active(memory: ApexMemory, gap_min: int) -> tuple[bool, str]:
    last = str(memory.data.get("last_publish_at") or memory.data.get("last_run") or "")
    if not last:
        return False, ""
    try:
        last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
        now = datetime.now(TZ_TR)
        delta = now - last_dt
        if delta < timedelta(minutes=gap_min):
            remain = timedelta(minutes=gap_min) - delta
            return True, f"{int(remain.total_seconds() // 60)}m{int((remain.total_seconds() % 60))}s"
    except Exception:
        pass
    return False, ""

def _quality_summary(reports: dict[str, Any]) -> dict[str, Any]:
    return {k: {"ok": r.ok, "issues": [i.__dict__ for i in r.issues], "details": r.details} for k, r in reports.items()}

def build_package(*, dry_run: bool = False, publish: bool = False) -> dict[str, Any]:
    cfg = load_config()
    memory = ApexMemory.load(cfg.paths.memory_path)
    if publish and not dry_run:
        active, remain = _cooldown_active(memory, int(os.getenv("MIN_PUBLISH_GAP_MINUTES", "150") or 150))
        if active:
            return {"skipped": True, "reason": f"cooldown_active:{remain}"}
    brain = ContentBrain(memory)
    gate = QualityGate()
    last_err: Exception | None = None
    for attempt in range(1, 4):
        package = brain.build_with_gemini() if (cfg.brain.use_gemini and cfg.brain.gemini_api_key) else brain.build_package()
        pack_dir = cfg.paths.pack_dir / package.package_id
        pack_dir.mkdir(parents=True, exist_ok=True)
        try:
            if dry_run:
                bundle = _generate_local_bundle(package, pack_dir)
            else:
                from .media_factory import MediaFactory
                bundle = MediaFactory().render_package(package, pack_dir)
            quality = gate.validate_bundle(bundle, package=package, memory=memory)
            signature = memory.record_generated(package.to_dict())
            if not dry_run:
                memory.mark_run(package.package_id)
                memory.mark_publish(package.package_id)
            meta_path = bundle["metadata"]
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["signature"] = signature
            meta["quality"] = _quality_summary(quality)
            meta["dry_run"] = dry_run
            meta["attempt"] = attempt
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            result = {"package_id": package.package_id, "signature": signature, "topic": package.topic, "out_dir": str(pack_dir), "bundle": {k: str(v) for k, v in bundle.items()}, "quality": _quality_summary(quality), "package": package.to_dict()}
            if publish and not dry_run:
                from .velrix_publisher_analytics import PublisherHub, PackageBundle
                pub_bundle = PackageBundle(package=package, root=pack_dir, video=bundle["video"], post=bundle["post"], story=bundle["story"], signature=signature)
                PublisherHub().publish_bundle(pub_bundle)
            return result
        except QualityGateError as exc:
            last_err = exc
            memory.record_note(f"qa_retry_{attempt}:{package.package_id}:{exc}")
            try:
                import shutil
                shutil.rmtree(pack_dir, ignore_errors=True)
            except Exception:
                pass
            if attempt >= 3:
                raise
        except Exception as exc:
            last_err = exc
            try:
                import shutil
                shutil.rmtree(pack_dir, ignore_errors=True)
            except Exception:
                pass
            if attempt >= 3:
                raise
    if last_err:
        raise last_err
    raise RuntimeError("Paket uretimi tamamlanamadi.")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m core.velrix_autonomous_suite")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        res = build_package(dry_run=args.dry_run, publish=args.publish or not args.dry_run)
    except QualityGateError as exc:
        print(f"[VelrixSuite] QUALITY_GATE_ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[VelrixSuite] ERROR: {exc}", file=sys.stderr)
        return 1
    if res.get("skipped"):
        print(f"[VelrixSuite] SKIP: {res['reason']}")
        return 0
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"[VelrixSuite] HAZIR: {res['package_id']} | {res['topic']}")
        print(f"[VelrixSuite] KLASOR: {res['out_dir']}")
        for k, v in res["quality"].items():
            print(f"[VelrixSuite] QA {k}: {'OK' if v['ok'] else 'HATA'} {v['details']}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
