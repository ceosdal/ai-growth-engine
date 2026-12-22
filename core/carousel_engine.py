from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from core.video_engine import THEMES

CAROUSEL_W, CAROUSEL_H = 1080, 1350


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _smart_clip(s: str, max_chars: int) -> str:
    s = " ".join((s or "").replace("\n", " ").split())
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars]
    for sep in (". ", "! ", "? "):
        idx = cut.rfind(sep)
        if idx > max_chars * 0.55:
            return cut[: idx + 1].strip()
    sp = cut.rfind(" ")
    if sp > 0:
        cut = cut[:sp]
    return cut.rstrip(" ,;:-") + "..."


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = (text or "").split()
    lines, current = [], []
    for word in words:
        test = " ".join(current + [word])
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def _draw_bg(theme: dict) -> Image.Image:
    img = Image.new("RGB", (CAROUSEL_W, CAROUSEL_H), theme["bg_top"])
    draw = ImageDraw.Draw(img)
    r1, g1, b1 = theme["bg_top"]
    r2, g2, b2 = theme["bg_bot"]
    for y in range(CAROUSEL_H):
        t = y / CAROUSEL_H
        color = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
        draw.line([(0, y), (CAROUSEL_W, y)], fill=color)
    # Hafif ızgara dokusu
    for x in range(0, CAROUSEL_W, 90):
        draw.line([(x, 0), (x, CAROUSEL_H)], fill=theme["grid"], width=1)
    for y in range(0, CAROUSEL_H, 90):
        draw.line([(0, y), (CAROUSEL_W, y)], fill=theme["grid"], width=1)
    return img


def render_carousel(
    slides: list[dict],
    output_dir: Path,
    theme_name: str = "cyber_slate",
    brand_name: str = "VELRIX AI",
    export_pdf: bool = True,
) -> dict:
    """
    Her slide dict'i: {"badge": "...", "headline": "...", "body": "...", "footer": "..."}
    Dönüş: {"images": [Path, ...], "pdf": Path | None}
    """
    theme = THEMES.get(theme_name, THEMES["cyber_slate"])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    f_brand = _load_font(28, bold=True)
    f_badge = _load_font(24, bold=True)
    f_head = _load_font(62, bold=True)
    f_body = _load_font(38, bold=False)
    f_foot = _load_font(26, bold=False)
    f_num = _load_font(28, bold=True)

    total = len(slides)
    rendered_images: list[Image.Image] = []
    image_paths: list[Path] = []

    for idx, slide in enumerate(slides, start=1):
        img = _draw_bg(theme)
        draw = ImageDraw.Draw(img)

        # Üst bar: Marka + Slayt numarası
        draw.text((72, 62), brand_name.upper(), fill=theme["accent"], font=f_brand)
        page_label = f"{idx:02d} / {total:02d}"
        bbox = draw.textbbox((0, 0), page_label, font=f_num)
        draw.text((CAROUSEL_W - 72 - (bbox[2] - bbox[0]), 62), page_label, fill=theme["muted"], font=f_num)
        draw.line([(72, 118), (CAROUSEL_W - 72, 118)], fill=theme["accent"], width=3)

        # Ana kart
        card_box = (64, 168, CAROUSEL_W - 64, CAROUSEL_H - 150)
        draw.rounded_rectangle(card_box, radius=28, fill=theme["card"], outline=theme["grid"], width=2)

        y = 230
        badge = (slide.get("badge") or "").strip().upper()
        if badge:
            bb = draw.textbbox((0, 0), badge, font=f_badge)
            bw = bb[2] - bb[0] + 36
            draw.rounded_rectangle((112, y, 112 + bw, y + 48), radius=12, fill=theme["accent"])
            draw.text((130, y + 10), badge, fill=theme["accent_text"], font=f_badge)
            y += 96

        # Başlık (akıllı kırpma + ferah satır aralığı)
        head_txt = _smart_clip(slide.get("headline", ""), 95)
        for line in _wrap_text(draw, head_txt, f_head, CAROUSEL_W - 224)[:4]:
            draw.text((112, y), line, fill=theme["text"], font=f_head)
            y += 82
        y += 32

        # Gövde metni (akıllı kırpma + taşma koruması)
        body_txt = _smart_clip(slide.get("body", ""), 320)
        for line in _wrap_text(draw, body_txt, f_body, CAROUSEL_W - 224)[:9]:
            if y > CAROUSEL_H - 210:
                break
            draw.text((112, y), line, fill=theme["muted"], font=f_body)
            y += 60

        # Alt bilgi + kaydır işareti
        footer = (slide.get("footer") or ("Kaydır →" if idx < total else "Yoruma ANALİZ yaz")).strip()
        draw.text((72, CAROUSEL_H - 96), footer, fill=theme["accent"], font=f_foot)

        out_path = output_dir / f"slide_{idx:02d}.png"
        img.save(out_path, format="PNG")
        image_paths.append(out_path)
        rendered_images.append(img.convert("RGB"))

    pdf_path = None
    if export_pdf and rendered_images:
        pdf_path = output_dir / "carousel.pdf"
        rendered_images[0].save(
            pdf_path,
            format="PDF",
            save_all=True,
            append_images=rendered_images[1:],
            resolution=150.0,
        )

    return {"images": image_paths, "pdf": pdf_path}
