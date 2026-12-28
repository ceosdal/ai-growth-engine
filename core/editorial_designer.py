from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import load_config
from .content_brain import ContentPackage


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


class EditorialDesigner:
    def __init__(self) -> None:
        self.cfg = load_config()

    def _bg(self, size: tuple[int, int], photo_path: Path | None, s: int) -> Image.Image:
        w, h = size
        base = Image.new("RGBA", size, _rgba("#050816"))
        if photo_path and photo_path.exists():
            try:
                with Image.open(photo_path) as im:
                    fit = ImageOps.fit(im.convert("RGB"), size, method=_resample()).convert("RGBA")
                # Ustte fotograf dokusunu koruyan, altta okunabilirligi artiran dereceli karartma
                ov = Image.new("RGBA", size, (5, 8, 22, 185))
                base = Image.alpha_composite(fit, ov)
            except Exception:
                pass
        glow = Image.new("RGBA", size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((int(w * 0.55), -int(h * 0.10), int(w * 1.15), int(h * 0.36)), fill=_rgba("#8B5CF6", 75))
        gd.ellipse((-int(w * 0.15), int(h * 0.65), int(w * 0.45), int(h * 1.10)), fill=_rgba("#22D3EE", 45))
        return Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(105 * s)))

    def render_post(self, package: ContentPackage, out_path: Path, photo_path: Path | None = None, template: str = "a") -> Path:
        s = 2
        w, h = 1080 * s, 1350 * s
        img = self._bg((w, h), photo_path, s)
        d = ImageDraw.Draw(img)
        m = 72 * s

        # Ust marka bandi
        _draw_logo(d, m, 66 * s, s)
        pill = "KURUMSAL AI RAPORU"
        pf = _load_font(19 * s, bold=True)
        pw, ph = _measure(d, pill, pf, spacing=0)
        pbox = (w - m - pw - 32 * s, 64 * s, w - m, 64 * s + ph + 18 * s)
        d.rounded_rectangle(pbox, radius=999, fill=(15, 23, 42, 210), outline=_rgba("#22D3EE", 150), width=max(1, s))
        d.text((pbox[0] + 16 * s, pbox[1] + 8 * s), pill, font=pf, fill=_rgba("#22D3EE"))
        d.line((m, 128 * s, w - m, 128 * s), fill=(255, 255, 255, 36), width=max(1, s))

        # Ana baslik (guclu kontrast + bol nefes alani)
        tf, tw = _fit_text(d, package.hook, w - 2 * m, 235 * s, 64 * s, 38 * s, bold=True, spacing=10 * s)
        d.multiline_text((m, 165 * s), tw, font=tf, fill=_rgba("#F8FAFC"), spacing=10 * s)

        # Dev Vurgu Metrik + Gorsel Performans Cubugu Karti (y=435..735)
        card1 = (m, 435 * s, w - m, 735 * s)
        d.rounded_rectangle(card1, radius=24 * s, fill=(9, 14, 28, 232), outline=(255, 255, 255, 42), width=max(1, 2 * s))
        mf, mw = _fit_text(d, package.metric, card1[2] - card1[0] - 60 * s, 90 * s, 66 * s, 36 * s, bold=True)
        d.multiline_text((card1[0] + 30 * s, card1[1] + 28 * s), mw, font=mf, fill=_rgba("#22D3EE"))
        d.text((card1[0] + 30 * s, card1[1] + 118 * s), package.roi[:64], font=_load_font(25 * s, bold=False), fill=_rgba("#CBD5E1"))

        # Gorsel Bar Chart (Manuel Surec vs Velrix AI)
        bx1, bx2 = card1[0] + 30 * s, card1[2] - 30 * s
        bar_w = bx2 - bx1
        d.text((bx1, card1[1] + 168 * s), "MANUEL SÜREÇ (SAATLER / HATA RİSKİ)", font=_load_font(18 * s, bold=True), fill=_rgba("#F43F5E"))
        d.rounded_rectangle((bx1, card1[1] + 196 * s, bx2, card1[1] + 214 * s), radius=9 * s, fill=(30, 41, 59, 220))
        d.rounded_rectangle((bx1, card1[1] + 196 * s, bx1 + int(bar_w * 0.92), card1[1] + 214 * s), radius=9 * s, fill=_rgba("#F43F5E", 230))

        d.text((bx1, card1[1] + 230 * s), "VELRİX AI OTOMASYONU (SANİYELER / %99+ DOĞRULUK)", font=_load_font(18 * s, bold=True), fill=_rgba("#22D3EE"))
        d.rounded_rectangle((bx1, card1[1] + 258 * s, bx2, card1[1] + 276 * s), radius=9 * s, fill=(30, 41, 59, 220))
        d.rounded_rectangle((bx1, card1[1] + 258 * s, bx1 + int(bar_w * 0.14), card1[1] + 276 * s), radius=9 * s, fill=_rgba("#22D3EE", 255))

        # 2 Sutunlu Problem / Cozum Karti (y=765..1020)
        gap = 22 * s
        cw = (w - 2 * m - gap) // 2
        for box, lbl, txt, col in [
            ((m, 765 * s, m + cw, 1020 * s), "MEVCUT KAYIP", package.problem, "#F43F5E"),
            ((m + cw + gap, 765 * s, w - m, 1020 * s), "VELRİX ÇÖZÜMÜ", package.solution, "#22D3EE"),
        ]:
            d.rounded_rectangle(box, radius=20 * s, fill=(10, 15, 30, 228), outline=(255, 255, 255, 34), width=max(1, s))
            d.text((box[0] + 24 * s, box[1] + 22 * s), lbl, font=_load_font(20 * s, bold=True), fill=_rgba(col))
            bf, bw = _fit_text(d, txt, box[2] - box[0] - 48 * s, 175 * s, 27 * s, 18 * s, bold=False, spacing=7 * s)
            d.multiline_text((box[0] + 24 * s, box[1] + 62 * s), bw, font=bf, fill=_rgba("#F1F5F9"), spacing=7 * s)

        # Guclu Kurumsal CTA Bandi (y=1050..1185)
        cbox = (m, 1050 * s, w - m, 1185 * s)
        d.rounded_rectangle(cbox, radius=20 * s, fill=(18, 26, 52, 240), outline=_rgba("#8B5CF6", 200), width=max(1, 2 * s))
        cf, cw_t = _fit_text(d, "48 Saat Ücretsiz Pilot • Yoruma VELRIX Yaz", cbox[2] - cbox[0] - 56 * s, 52 * s, 32 * s, 22 * s, bold=True)
        d.multiline_text((cbox[0] + 28 * s, cbox[1] + 28 * s), cw_t, font=cf, fill=_rgba("#FFFFFF"))
        d.text((cbox[0] + 28 * s, cbox[1] + 84 * s), "Kendi şirket verinizle risksiz canlı test ve ROI raporu.", font=_load_font(22 * s, bold=False), fill=_rgba("#94A3B8"))

        # Alt imza
        d.line((m, 1218 * s, w - m, 1218 * s), fill=(255, 255, 255, 28), width=max(1, s))
        d.text((m, 1240 * s), f"{self.cfg.brand.brand_url}   •   {self.cfg.brand.brand_handle}", font=_load_font(22 * s, bold=True), fill=_rgba("#94A3B8"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((1080, 1350), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path

    def render_story(self, package: ContentPackage, out_path: Path, photo_path: Path | None = None) -> Path:
        s = 2
        w, h = 1080 * s, 1920 * s
        img = self._bg((w, h), photo_path, s)
        d = ImageDraw.Draw(img)
        m = 78 * s

        _draw_logo(d, m, 280 * s, s)
        hf, hw = _fit_text(d, package.hook, w - 2 * m, 310 * s, 66 * s, 38 * s, bold=True, spacing=12 * s)
        d.multiline_text((m, 375 * s), hw, font=hf, fill=_rgba("#F8FAFC"), spacing=12 * s)

        sbox = (m, 725 * s, w - m, 1020 * s)
        d.rounded_rectangle(sbox, radius=24 * s, fill=(10, 15, 30, 232), outline=_rgba("#22D3EE", 165), width=max(1, 2 * s))
        mf, mw = _fit_text(d, package.metric, sbox[2] - sbox[0] - 56 * s, 96 * s, 62 * s, 34 * s, bold=True)
        d.multiline_text((sbox[0] + 28 * s, sbox[1] + 32 * s), mw, font=mf, fill=_rgba("#22D3EE"))
        rf, rw = _fit_text(d, f"{package.roi} — {package.solution}", sbox[2] - sbox[0] - 56 * s, 125 * s, 28 * s, 20 * s, bold=False, spacing=8 * s)
        d.multiline_text((sbox[0] + 28 * s, sbox[1] + 138 * s), rw, font=rf, fill=_rgba("#E2E8F0"), spacing=8 * s)

        qbox = (m, 1065 * s, w - m, 1445 * s)
        d.rounded_rectangle(qbox, radius=24 * s, fill=(18, 26, 52, 238), outline=_rgba("#8B5CF6", 190), width=max(1, 2 * s))
        d.text((qbox[0] + 28 * s, qbox[1] + 28 * s), "48 SAAT ÜCRETSİZ PİLOT", font=_load_font(22 * s, bold=True), fill=_rgba("#22D3EE"))
        qf, qw = _fit_text(d, "Şirketinizde en çok zaman kaybettiren belge veya onay süreci hangisi?", qbox[2] - qbox[0] - 56 * s, 145 * s, 38 * s, 24 * s, bold=True, spacing=8 * s)
        d.multiline_text((qbox[0] + 28 * s, qbox[1] + 76 * s), qw, font=qf, fill=_rgba("#FFFFFF"), spacing=8 * s)
        d.text((qbox[0] + 28 * s, qbox[1] + 285 * s), "DM'den VELRIX yazın, canlı test kuralım.", font=_load_font(28 * s, bold=True), fill=_rgba("#22D3EE"))

        d.text((m, 1495 * s), f"{self.cfg.brand.brand_url}   •   {self.cfg.brand.brand_handle}", font=_load_font(24 * s, bold=True), fill=_rgba("#94A3B8"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((1080, 1920), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path