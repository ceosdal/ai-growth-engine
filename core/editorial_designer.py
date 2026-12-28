from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import load_config
from .content_brain import ContentPackage


def _rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = hex_color.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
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
    # Minimal geometrik Velrix prizma amblemi + keskin tipografi
    cx, cy, r = x + 14 * s, y + 16 * s, 11 * s
    draw.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=_rgba("#8B5CF6", 255))
    draw.polygon([(cx, cy - r // 2), (cx + r // 2, cy), (cx, cy + r // 2), (cx - r // 2, cy)], fill=_rgba("#22D3EE", 255))
    draw.text((x + 36 * s, y + 2 * s), "VELRIX AI", font=_load_font(26 * s, bold=True), fill=_rgba("#F8FAFC", 255))


class EditorialDesigner:
    def __init__(self) -> None:
        self.cfg = load_config()

    def _base_bg(self, size: tuple[int, int], photo_path: Path | None, s: int, dark_alpha: int = 195) -> Image.Image:
        w, h = size
        base = Image.new("RGBA", size, _rgba("#050816"))
        if photo_path and photo_path.exists():
            try:
                with Image.open(photo_path) as im:
                    fit = ImageOps.fit(im.convert("RGB"), size, method=_resample()).convert("RGBA")
                ov = Image.new("RGBA", size, (5, 8, 22, dark_alpha))
                base = Image.alpha_composite(fit, ov)
            except Exception:
                pass
        # Zarif tek ust-sag mor isik suzmesi (Linear estetik)
        glow = Image.new("RGBA", size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((int(w * 0.58), -int(h * 0.12), int(w * 1.15), int(h * 0.35)), fill=_rgba("#8B5CF6", 65))
        return Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(95 * s)))

    def render_post(self, package: ContentPackage, out_path: Path, photo_path: Path | None = None, template: str = "a") -> Path:
        s = 2
        w, h = 1080 * s, 1350 * s
        img = self._base_bg((w, h), photo_path, s, dark_alpha=185 if template == "c" else 210)
        draw = ImageDraw.Draw(img)
        m = 74 * s

        _draw_logo(draw, m, 70 * s, s)
        cat = package.pillar.upper()[:24]
        cf = _load_font(20 * s, bold=True)
        cw, _ = _measure(draw, cat, cf, spacing=0)
        draw.text((w - m - cw, 76 * s), cat, font=cf, fill=_rgba("#94A3B8", 230))
        draw.line((m, 128 * s, w - m, 128 * s), fill=(255, 255, 255, 34), width=max(1, s))

        if template == "b":
            # Sablon B: Bloomberg / Ramp Dev Metrik Raporu
            mf, mw = _fit_text(draw, package.metric, w - 2 * m, 180 * s, 112 * s, 54 * s, bold=True)
            draw.multiline_text((m, 185 * s), mw, font=mf, fill=_rgba("#22D3EE"))
            tf, tw = _fit_text(draw, package.hook, w - 2 * m, 175 * s, 52 * s, 32 * s, bold=True, spacing=10 * s)
            draw.multiline_text((m, 395 * s), tw, font=tf, fill=_rgba("#F8FAFC"), spacing=10 * s)
            rows = [("DARBOĞAZ", package.problem, "#F43F5E"), ("ÇÖZÜM", package.solution, "#22D3EE"), ("SONUÇ", f"{package.metric} — {package.roi}", "#8B5CF6")]
            y = 615 * s
            for lbl, txt, col in rows:
                box = (m, y, w - m, y + 150 * s)
                draw.rounded_rectangle(box, radius=20 * s, fill=(11, 16, 32, 225), outline=(255, 255, 255, 36), width=max(1, s))
                draw.rectangle((box[0], box[1] + 24 * s, box[0] + 6 * s, box[3] - 24 * s), fill=_rgba(col))
                draw.text((box[0] + 28 * s, box[1] + 20 * s), lbl, font=_load_font(20 * s, bold=True), fill=_rgba(col))
                bf, bw = _fit_text(draw, txt, box[2] - box[0] - 56 * s, 80 * s, 28 * s, 18 * s, bold=False, spacing=6 * s)
                draw.multiline_text((box[0] + 28 * s, box[1] + 56 * s), bw, font=bf, fill=_rgba("#E2E8F0"), spacing=6 * s)
                y += 172 * s
        else:
            # Sablon A / C: Linear / Vercel Veri & Benchmark Afisi
            tf, tw = _fit_text(draw, package.hook, w - 2 * m, 240 * s, 66 * s, 38 * s, bold=True, spacing=10 * s)
            draw.multiline_text((m, 175 * s), tw, font=tf, fill=_rgba("#F8FAFC"), spacing=10 * s)

            # Ince 1px KPI seridi
            k_txt = f"{package.metric}   •   {package.roi}"
            kf, kw_t = _fit_text(draw, k_txt, w - 2 * m - 48 * s, 56 * s, 32 * s, 22 * s, bold=True)
            kbox = (m, 455 * s, w - m, 540 * s)
            draw.rounded_rectangle(kbox, radius=16 * s, fill=(11, 18, 36, 225), outline=_rgba("#22D3EE", 145), width=max(1, 2 * s))
            draw.text((kbox[0] + 24 * s, kbox[1] + 22 * s), kw_t, font=kf, fill=_rgba("#22D3EE"))

            # 2 sutunlu 1px hairline Once / Velrix Sonrasi karti (y=585..975)
            gap = 24 * s
            col_w = (w - 2 * m - gap) // 2
            for box, lbl, body, col in [
                ((m, 585 * s, m + col_w, 975 * s), "ESKİ DÜZEN", package.problem, "#F43F5E"),
                ((m + col_w + gap, 585 * s, w - m, 975 * s), "VELRİX AI", package.solution, "#22D3EE"),
            ]:
                draw.rounded_rectangle(box, radius=22 * s, fill=(10, 15, 30, 228), outline=(255, 255, 255, 38), width=max(1, s))
                draw.text((box[0] + 28 * s, box[1] + 28 * s), lbl, font=_load_font(22 * s, bold=True), fill=_rgba(col))
                bf, bw = _fit_text(draw, body, box[2] - box[0] - 56 * s, 275 * s, 30 * s, 20 * s, bold=False, spacing=8 * s)
                draw.multiline_text((box[0] + 28 * s, box[1] + 76 * s), bw, font=bf, fill=_rgba("#F1F5F9"), spacing=8 * s)

            # Alt CTA bandi (y=1015..1165)
            cbox = (m, 1015 * s, w - m, 1165 * s)
            draw.rounded_rectangle(cbox, radius=20 * s, fill=(17, 24, 48, 238), outline=_rgba("#8B5CF6", 175), width=max(1, 2 * s))
            ctf, ctw = _fit_text(draw, package.cta, cbox[2] - cbox[0] - 56 * s, 60 * s, 32 * s, 22 * s, bold=True)
            draw.multiline_text((cbox[0] + 28 * s, cbox[1] + 32 * s), ctw, font=ctf, fill=_rgba("#FFFFFF"))
            draw.text((cbox[0] + 28 * s, cbox[1] + 102 * s), "48 saat içinde kendi şirket verinizle canlı test.", font=_load_font(22 * s, bold=False), fill=_rgba("#94A3B8"))

        # Alt imza (y=1220..1260 — kesinlikle 1350 siniri icinde)
        draw.line((m, 1205 * s, w - m, 1205 * s), fill=(255, 255, 255, 30), width=max(1, s))
        draw.text((m, 1228 * s), f"{self.cfg.brand.brand_url}   •   {self.cfg.brand.brand_handle}", font=_load_font(22 * s, bold=True), fill=_rgba("#94A3B8"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((1080, 1350), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path

    def render_story(self, package: ContentPackage, out_path: Path, photo_path: Path | None = None) -> Path:
        s = 2
        w, h = 1080 * s, 1920 * s
        img = self._base_bg((w, h), photo_path, s, dark_alpha=190)
        draw = ImageDraw.Draw(img)
        m = 78 * s

        # Kesin Story Safe-Zone: y=275..1545
        _draw_logo(draw, m, 280 * s, s)
        hf, hw = _fit_text(draw, package.hook, w - 2 * m, 310 * s, 68 * s, 38 * s, bold=True, spacing=12 * s)
        draw.multiline_text((m, 375 * s), hw, font=hf, fill=_rgba("#F8FAFC"), spacing=12 * s)

        sbox = (m, 725 * s, w - m, 1000 * s)
        draw.rounded_rectangle(sbox, radius=24 * s, fill=(10, 15, 30, 228), outline=_rgba("#22D3EE", 155), width=max(1, 2 * s))
        mf, mw = _fit_text(draw, package.metric, sbox[2] - sbox[0] - 56 * s, 96 * s, 60 * s, 34 * s, bold=True)
        draw.multiline_text((sbox[0] + 28 * s, sbox[1] + 34 * s), mw, font=mf, fill=_rgba("#22D3EE"))
        rf, rw = _fit_text(draw, f"{package.roi} — {package.solution}", sbox[2] - sbox[0] - 56 * s, 110 * s, 28 * s, 20 * s, bold=False, spacing=8 * s)
        draw.multiline_text((sbox[0] + 28 * s, sbox[1] + 138 * s), rw, font=rf, fill=_rgba("#E2E8F0"), spacing=8 * s)

        qbox = (m, 1045 * s, w - m, 1440 * s)
        draw.rounded_rectangle(qbox, radius=24 * s, fill=(17, 24, 48, 236), outline=_rgba("#8B5CF6", 175), width=max(1, 2 * s))
        draw.text((qbox[0] + 28 * s, qbox[1] + 28 * s), "ANKET • YANITLA", font=_load_font(22 * s, bold=True), fill=_rgba("#22D3EE"))
        ig_copy = package.platform_texts.get("instagram")
        q_txt = (ig_copy.first_comment if ig_copy else "") or "Sizde bu süreç kaç saat sürüyor?"
        qf, qw = _fit_text(draw, q_txt, qbox[2] - qbox[0] - 56 * s, 145 * s, 40 * s, 24 * s, bold=True, spacing=8 * s)
        draw.multiline_text((qbox[0] + 28 * s, qbox[1] + 78 * s), qw, font=qf, fill=_rgba("#FFFFFF"), spacing=8 * s)
        cf, cw_t = _fit_text(draw, package.cta, qbox[2] - qbox[0] - 56 * s, 76 * s, 28 * s, 20 * s, bold=True)
        draw.multiline_text((qbox[0] + 28 * s, qbox[1] + 275 * s), cw_t, font=cf, fill=_rgba("#22D3EE"))

        draw.text((m, 1495 * s), f"{self.cfg.brand.brand_url}   •   {self.cfg.brand.brand_handle}", font=_load_font(24 * s, bold=True), fill=_rgba("#94A3B8"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((1080, 1920), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path