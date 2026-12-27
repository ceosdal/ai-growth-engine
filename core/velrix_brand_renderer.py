from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BRAND_FILE = Path("config/brand_bible.json")
CUSTOM_LOGO_CANDIDATES = [
    Path("assets/brand/velrix_logo.png"),
    Path("assets/brand/logo.png"),
    Path("assets/velrix_logo.png"),
]
AUTO_EMBLEM_PATH = Path("assets/brand/velrix_emblem_auto.png")


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def load_brand() -> dict:
    if BRAND_FILE.exists():
        return json.loads(BRAND_FILE.read_text(encoding="utf-8"))
    return {
        "brand": {"name": "Velrix AI", "tagline": "Kurumsal Kaosa Son.", "handle": "@velrixai"},
        "visual_identity": {
            "palette": {
                "bg_obsidian": "#080412",
                "surface_deep": "#140A26",
                "purple_dark": "#3B0764",
                "purple_metallic": "#6D28D9",
                "purple_glow": "#A855F7",
                "purple_highlight": "#D8B4FE",
                "silver_metallic": "#E2E8F0",
                "text_primary": "#F8FAFC",
                "text_muted": "#CBD5E1",
            }
        },
    }


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            test = f"{cur} {w}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def ensure_velrix_emblem() -> Path:
    """Kullanici ozel PNG logo yuklediyse onu kullanir; yoksa metalik koyu mor V amblemi uretir."""
    for cand in CUSTOM_LOGO_CANDIDATES:
        if cand.exists() and cand.stat().st_size > 1000:
            return cand

    AUTO_EMBLEM_PATH.parent.mkdir(parents=True, exist_ok=True)
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # Dis parilti (amethyst glow)
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle([54, 54, 458, 458], radius=112, fill=(109, 40, 217, 130))
    glow = glow.filter(ImageFilter.GaussianBlur(28))
    img = Image.alpha_composite(img, glow)

    # Metalik koyu mor kalkan (hex/rounded)
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)
    bd.rounded_rectangle([68, 68, 444, 444], radius=96, fill=(20, 10, 38, 248), outline=(168, 85, 247, 230), width=6)
    bd.rounded_rectangle([84, 84, 428, 428], radius=82, outline=(91, 33, 182, 160), width=3)

    # Geometrik cift katmanli metalik "V" amblemi
    left_arm = [(146, 152), (210, 152), (266, 332), (232, 366)]
    right_arm = [(366, 152), (302, 152), (246, 332), (280, 366)]
    inner_accent = [(216, 152), (256, 266), (296, 152), (268, 152), (256, 198), (244, 152)]
    bd.polygon(left_arm, fill=(139, 92, 246, 255))
    bd.polygon(right_arm, fill=(226, 232, 240, 255))
    bd.polygon(inner_accent, fill=(168, 85, 247, 255))

    img = Image.alpha_composite(img, base)
    img.save(AUTO_EMBLEM_PATH, "PNG")
    return AUTO_EMBLEM_PATH


def _make_metallic_bg(width: int, height: int, pal: dict) -> Image.Image:
    bg = Image.new("RGBA", (width, height), hex_to_rgb(pal["bg_obsidian"]) + (255,))
    # Metalik koyu mor radial isik havuzlari
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        [-int(width * 0.2), -int(height * 0.1), int(width * 0.9), int(height * 0.55)],
        fill=hex_to_rgb(pal["purple_dark"]) + (210,),
    )
    gd.ellipse(
        [int(width * 0.25), int(height * 0.45), int(width * 1.2), int(height * 1.15)],
        fill=hex_to_rgb(pal["purple_metallic"]) + (140,),
    )
    gd.ellipse(
        [int(width * 0.15), int(height * 0.22), int(width * 0.85), int(height * 0.62)],
        fill=hex_to_rgb(pal["purple_glow"]) + (65,),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(max(width, height) // 9))
    bg = Image.alpha_composite(bg, glow)

    # Ince teknolojik izgaralar
    grid = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    grd = ImageDraw.Draw(grid)
    step = 72
    for x in range(0, width, step):
        grd.line([(x, 0), (x, height)], fill=(168, 85, 247, 16), width=1)
    for y in range(0, height, step):
        grd.line([(0, y), (width, y)], fill=(168, 85, 247, 16), width=1)
    return Image.alpha_composite(bg, grid)


def render_branded_cover(
    headline: str,
    subheadline: str,
    tag: str,
    out_path: Path,
    aspect: str = "9:16",
    bg_image_path: Path | None = None,
) -> Path:
    """Yuksek CTR, guvenli alan kilitli, metalik koyu mor Velrix AI kapak gorseli uretir."""
    brand = load_brand()
    pal = brand["visual_identity"]["palette"]
    width, height = (1080, 1920) if aspect == "9:16" else (1080, 1080)

    if bg_image_path and bg_image_path.exists():
        raw = Image.open(bg_image_path).convert("RGBA")
        scale = max(width / raw.width, height / raw.height)
        nw, nh = int(raw.width * scale), int(raw.height * scale)
        raw = raw.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - width) // 2
        top = (nh - height) // 2
        canvas = raw.crop((left, top, left + width, top + height))
        # Sinematik koyu mor karartma katmani
        veil = Image.new("RGBA", (width, height), hex_to_rgb(pal["bg_obsidian"]) + (165,))
        canvas = Image.alpha_composite(canvas, veil)
    else:
        canvas = _make_metallic_bg(width, height, pal)

    # Cam efektli cerceve (TikTok/Reels guvenli alani korunur)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    pad_x = 72
    pad_top = 240 if aspect == "9:16" else 72
    pad_bot = 320 if aspect == "9:16" else 72

    d.rounded_rectangle(
        [pad_x, pad_top, width - pad_x, height - pad_bot],
        radius=44,
        fill=(18, 10, 34, 178),
        outline=hex_to_rgb(pal["purple_glow"]) + (195,),
        width=4,
    )

    # Ust marka seridi + Velrix AI amblemi
    emblem = Image.open(ensure_velrix_emblem()).convert("RGBA").resize((96, 96), Image.Resampling.LANCZOS)
    overlay.alpha_composite(emblem, (pad_x + 48, pad_top + 48))

    f_brand = load_font(34, bold=True)
    f_tag = load_font(24, bold=True)
    d.text((pad_x + 162, pad_top + 56), brand["brand"]["name"].upper(), fill=hex_to_rgb(pal["text_primary"]) + (255,), font=f_brand)
    d.text((pad_x + 162, pad_top + 102), tag.upper(), fill=hex_to_rgb(pal["purple_highlight"]) + (240,), font=f_tag)

    # Ana merak basligi (0.4 sn'de okunur)
    f_head = load_font(92 if aspect == "9:16" else 78, bold=True)
    max_w = width - (pad_x + 56) * 2
    head_lines = wrap_text(d, headline.upper(), f_head, max_w)
    y = pad_top + (270 if aspect == "9:16" else 210)
    for line in head_lines[:3]:
        bbox = d.textbbox((0, 0), line, font=f_head)
        lw = bbox[2] - bbox[0]
        # Hafif mor golge
        d.text(((width - lw) // 2 + 3, y + 5), line, fill=hex_to_rgb(pal["purple_dark"]) + (220,), font=f_head)
        d.text(((width - lw) // 2, y), line, fill=hex_to_rgb(pal["text_primary"]) + (255,), font=f_head)
        y += 108 if aspect == "9:16" else 92

    # Vurgu cizgisi
    y += 28
    d.rounded_rectangle([(width // 2) - 120, y, (width // 2) + 120, y + 8], radius=4, fill=hex_to_rgb(pal["purple_glow"]) + (255,))
    y += 46

    # Alt aciklama
    f_sub = load_font(40 if aspect == "9:16" else 34, bold=False)
    for line in wrap_text(d, subheadline, f_sub, max_w)[:4]:
        bbox = d.textbbox((0, 0), line, font=f_sub)
        lw = bbox[2] - bbox[0]
        d.text(((width - lw) // 2, y), line, fill=hex_to_rgb(pal["text_muted"]) + (245,), font=f_sub)
        y += 56 if aspect == "9:16" else 48

    # Alt CTA hapi
    cta_y = height - pad_bot - 148
    d.rounded_rectangle(
        [pad_x + 64, cta_y, width - pad_x - 64, cta_y + 92],
        radius=28,
        fill=hex_to_rgb(pal["purple_metallic"]) + (240,),
        outline=hex_to_rgb(pal["purple_highlight"]) + (210,),
        width=2,
    )
    cta_txt = f"{brand['brand']['name']}  •  {brand['brand']['handle']}"
    f_cta = load_font(32, bold=True)
    cb = d.textbbox((0, 0), cta_txt, font=f_cta)
    d.text(((width - (cb[2] - cb[0])) // 2, cta_y + 26), cta_txt, fill=(255, 255, 255, 255), font=f_cta)

    final = Image.alpha_composite(canvas, overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, "PNG", optimize=True)
    return out_path


def render_caption_overlay(text: str, out_path: Path, width: int = 1080, height: int = 1920) -> Path:
    """FFmpeg drawtext font/Turkce sorunlarini sifirlamak icin seffaf PNG altyazi katmani uretir."""
    pal = load_brand()["visual_identity"]["palette"]
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = load_font(56, bold=True)
    lines = wrap_text(d, text, font, width - 200)[:3]

    line_h = 72
    box_h = len(lines) * line_h + 44
    box_y = int(height * 0.67) - (box_h // 2)
    d.rounded_rectangle(
        [74, box_y, width - 74, box_y + box_h],
        radius=28,
        fill=(10, 5, 22, 212),
        outline=hex_to_rgb(pal["purple_glow"]) + (220,),
        width=3,
    )
    y = box_y + 22
    for line in lines:
        bb = d.textbbox((0, 0), line, font=font)
        lw = bb[2] - bb[0]
        d.text(((width - lw) // 2, y), line, fill=(255, 255, 255, 255), font=font)
        y += line_h

    img.save(out_path, "PNG")
    return out_path


FULL_LOGO_PATH = Path("assets/brand/velrix_full_logo.png")


def render_outro_card(cta_text: str, out_path: Path) -> Path:
    brand = load_brand()
    if not FULL_LOGO_PATH.exists():
        return render_branded_cover(
            headline=brand["brand"]["name"],
            subheadline=cta_text,
            tag=brand["brand"]["tagline"],
            out_path=out_path,
            aspect="9:16",
        )

    pal = brand["visual_identity"]["palette"]
    width, height = 1080, 1920
    canvas = _make_metallic_bg(width, height, pal)
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # Guvenli alan icinde cam efektli Outro cercevesi
    d.rounded_rectangle(
        [72, 240, width - 72, height - 300],
        radius=48,
        fill=(14, 7, 28, 190),
        outline=hex_to_rgb(pal["purple_glow"]) + (205,),
        width=4,
    )

    # Gercek tam VELRIX AI logosunu ortala
    logo = Image.open(FULL_LOGO_PATH).convert("RGBA")
    max_lw, max_lh = 760, 760
    sc = min(max_lw / max(1, logo.width), max_lh / max(1, logo.height))
    lw, lh = int(logo.width * sc), int(logo.height * sc)
    logo = logo.resize((lw, lh), Image.Resampling.LANCZOS)
    logo_x = (width - lw) // 2
    logo_y = 330
    ov.alpha_composite(logo, (logo_x, logo_y))

    # Vurgu cizgisi + slogan + CTA
    y = logo_y + lh + 44
    d.rounded_rectangle([(width // 2) - 130, y, (width // 2) + 130, y + 7], radius=4, fill=hex_to_rgb(pal["purple_glow"]) + (255,))
    y += 42

    f_tag = load_font(34, bold=True)
    for line in wrap_text(d, brand["brand"]["tagline"], f_tag, width - 220)[:2]:
        bb = d.textbbox((0, 0), line, font=f_tag)
        d.text(((width - (bb[2] - bb[0])) // 2, y), line, fill=hex_to_rgb(pal["purple_highlight"]) + (245,), font=f_tag)
        y += 48

    y += 26
    f_cta = load_font(44, bold=True)
    for line in wrap_text(d, cta_text, f_cta, width - 220)[:2]:
        bb = d.textbbox((0, 0), line, font=f_cta)
        d.text(((width - (bb[2] - bb[0])) // 2, y), line, fill=(255, 255, 255, 255), font=f_cta)
        y += 58

    pill_y = height - 430
    d.rounded_rectangle(
        [140, pill_y, width - 140, pill_y + 92],
        radius=28,
        fill=hex_to_rgb(pal["purple_metallic"]) + (242,),
        outline=hex_to_rgb(pal["purple_highlight"]) + (215,),
        width=2,
    )
    pill_txt = f"{brand['brand']['handle']}  •  {brand['brand']['website']}"
    f_pill = load_font(32, bold=True)
    pb = d.textbbox((0, 0), pill_txt, font=f_pill)
    d.text(((width - (pb[2] - pb[0])) // 2, pill_y + 26), pill_txt, fill=(255, 255, 255, 255), font=f_pill)

    final = Image.alpha_composite(canvas, ov).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, "PNG", optimize=True)
    return out_path


def assemble_branded_video(
    scene_clips: Sequence[Path],
    caption_segments: Sequence[tuple[float, float, str]],
    out_mp4: Path,
    cta_text: str = "Demo için yoruma 'VELRIX' yaz",
    voiceover_path: Path | None = None,
    bgm_path: Path | None = None,
) -> Path:
    """Ham klipleri metalik koyu mor renk tonu, gercek Velrix amblemi, Turkce altyazi ve Outro ile birlestirir."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")
    if not scene_clips:
        raise ValueError("En az 1 video klibi gerekli.")

    emblem_path = ensure_velrix_emblem()
    with tempfile.TemporaryDirectory(prefix="velrix_post_") as td:
        tmp = Path(td)
        norm_clips: list[Path] = []
        for idx, clip in enumerate(scene_clips):
            nc = tmp / f"clip_{idx}.mp4"
            cmd = [
                "ffmpeg", "-y", "-i", str(clip),
                "-vf", (
                    "scale=1080:1920:force_original_aspect_ratio=increase,"
                    "crop=1080:1920,fps=30,"
                    "eq=contrast=1.06:saturation=1.08:brightness=-0.02,"
                    "colorbalance=bs=0.06:rs=0.03:bm=0.05:rm=0.02,"
                    "format=yuv420p"
                ),
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                str(nc),
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"Klip normalize hatasi ({clip.name}): {res.stderr[-250:]}")
            norm_clips.append(nc)

        # 2.2 sn metalik koyu mor Outro klibi
        outro_png = render_outro_card(cta_text, tmp / "outro.png")
        outro_mp4 = tmp / "outro.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "30", "-loop", "1", "-t", "2.2", "-i", str(outro_png),
                "-vf", "fade=t=in:st=0:d=0.25,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(outro_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        norm_clips.append(outro_mp4)

        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # Filigran + zamanli Turkce altyazi katmanlari
        wm_png = tmp / "wm.png"
        Image.open(emblem_path).convert("RGBA").resize((112, 112), Image.Resampling.LANCZOS).save(wm_png, "PNG")

        inputs = ["-i", str(stitched), "-i", str(wm_png)]
        filter_parts = ["[0:v][1:v]overlay=W-w-44:72[v0]"]
        cur_v = "v0"
        inp_idx = 2

        for c_idx, (t0, t1, txt) in enumerate(caption_segments):
            if not txt.strip():
                continue
            cap_png = render_caption_overlay(txt.strip(), tmp / f"cap_{c_idx}.png")
            inputs.extend(["-i", str(cap_png)])
            nxt_v = f"v{c_idx + 1}"
            filter_parts.append(f"[{cur_v}][{inp_idx}:v]overlay=0:0:enable='between(t,{t0:.2f},{t1:.2f})'[{nxt_v}]")
            cur_v = nxt_v
            inp_idx += 1

        # Ses: voiceover + bgm varsa miksle; yoksa temiz sessiz AAC ekle
        audio_map = []
        if voiceover_path and voiceover_path.exists() and bgm_path and bgm_path.exists():
            inputs.extend(["-i", str(voiceover_path), "-stream_loop", "-1", "-i", str(bgm_path)])
            vo_i, bg_i = inp_idx, inp_idx + 1
            filter_parts.append(f"[{vo_i}:a]apad[vopad];[{bg_i}:a]volume=0.14[bg];[vopad][bg]amix=inputs=2:duration=shortest:dropout_transition=2[aout]")
            audio_map = ["-map", "[aout]"]
        elif voiceover_path and voiceover_path.exists():
            inputs.extend(["-i", str(voiceover_path)])
            filter_parts.append(f"[{inp_idx}:a]apad[aout]")
            audio_map = ["-map", "[aout]"]
        elif bgm_path and bgm_path.exists():
            inputs.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
            filter_parts.append(f"[{inp_idx}:a]volume=0.22[aout]")
            audio_map = ["-map", "[aout]"]
        else:
            inputs.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
            audio_map = ["-map", f"{inp_idx}:a"]

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        final_cmd = [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{cur_v}]", *audio_map,
            "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ]
        res = subprocess.run(final_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Final render hatasi: {res.stderr[-300:]}")
        return out_mp4


if __name__ == "__main__":
    emblem = ensure_velrix_emblem()
    c916 = render_branded_cover(
        headline="4 SAAT → 8 SN",
        subheadline="14 tedarikçi teklifini Excel'de kıyaslamaya son.",
        tag="Kurumsal Yapay Zeka",
        out_path=Path("output/studio_preview/sample_cover_9x16.png"),
        aspect="9:16",
    )
    c11 = render_branded_cover(
        headline="DOSYA NEREDE?!",
        subheadline="Eski çalışanın bilgisayarında kaybolan tüm PDF'ler 2 saniyede elinizde.",
        tag="Velrix AI • Otomasyon",
        out_path=Path("output/studio_preview/sample_cover_1x1.png"),
        aspect="1:1",
    )
    print(f"[BrandRenderer] OK | emblem={emblem} | 9:16={c916} | 1:1={c11}")