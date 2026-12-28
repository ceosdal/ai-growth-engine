from __future__ import annotations

import base64
import hashlib
import io
import os
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

from .config import load_config
from .content_brain import ContentPackage, SceneSpec


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = hex_color.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha


def _resample() -> int:
    return getattr(Image, "Resampling", Image).LANCZOS


def _font_paths(bold: bool = False) -> list[str]:
    if os.name == "nt":
        return (
            [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"]
            if bold
            else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]
        )
    return (
        [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]
    )


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in _font_paths(bold=bold):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _measure(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, spacing: int = 8) -> tuple[int, int]:
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="left")
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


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


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    max_h: int,
    start: int,
    min_size: int,
    bold: bool = False,
    spacing: int = 8,
) -> tuple[ImageFont.ImageFont, str]:
    size = start
    while size >= min_size:
        font = _load_font(size, bold=bold)
        wrapped = _wrap(draw, text, font, max_w)
        w, h = _measure(draw, wrapped, font, spacing=spacing)
        if w <= max_w and h <= max_h:
            return font, wrapped
        size -= max(2, (start - min_size) // 14 or 2)
    font = _load_font(min_size, bold=bold)
    return font, _wrap(draw, text, font, max_w)


def _valid_photo(raw: bytes, target_size: tuple[int, int]) -> Image.Image | None:
    if not raw or len(raw) < 6000:
        return None
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.width < 256 or im.height < 256:
            return None
        std = sum(ImageStat.Stat(im).stddev) / 3.0
        if std < 7.5:
            return None
        fitted = ImageOps.fit(im, target_size, method=_resample(), centering=(0.5, 0.45))
        fitted = ImageEnhance.Contrast(fitted).enhance(1.08)
        fitted = ImageEnhance.Color(fitted).enhance(1.06)
        return fitted.convert("RGBA")
    except Exception:
        return None


class VisualEngine:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.gemini_key = _env("GEMINI_API_KEY")
        self.pexels_key = _env("PEXELS_API_KEY")
        self.use_ai_images = _env("VELRIX_AI_IMAGES", "1").lower() not in {"0", "false", "no"}

    def _try_gemini_image(self, prompt: str, size: tuple[int, int]) -> Image.Image | None:
        if not self.gemini_key:
            return None
        # 1) Gemini native image generation models
        for model in ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"):
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.gemini_key}"
                payload = {
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"]},
                }
                r = requests.post(url, json=payload, timeout=30)
                if not r.ok:
                    continue
                parts = (((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                for pt in parts:
                    inline = pt.get("inlineData") or pt.get("inline_data") or {}
                    b64 = inline.get("data")
                    if b64:
                        img = _valid_photo(base64.b64decode(b64), size)
                        if img is not None:
                            return img
            except Exception:
                continue

        # 2) Imagen 3 REST endpoint
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={self.gemini_key}"
            r = requests.post(
                url,
                json={"instances": [{"prompt": prompt}], "parameters": {"sampleCount": 1, "aspectRatio": "9:16"}},
                timeout=30,
            )
            if r.ok:
                preds = r.json().get("predictions") or []
                if preds and preds[0].get("bytesBase64Encoded"):
                    img = _valid_photo(base64.b64decode(preds[0]["bytesBase64Encoded"]), size)
                    if img is not None:
                        return img
        except Exception:
            pass
        return None

    def _try_pexels(self, prompt: str, size: tuple[int, int], seed: int) -> Image.Image | None:
        if not self.pexels_key:
            return None
        query = "modern dark corporate office technology"
        low = prompt.lower()
        if "warehouse" in low or "logistics" in low or "truck" in low:
            query = "industrial logistics warehouse night"
        elif "factory" in low or "manufacturing" in low or "cnc" in low:
            query = "modern factory automation industrial"
        elif "contract" in low or "signing" in low:
            query = "executive signing contract office"
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": self.pexels_key},
                params={"query": query, "orientation": "portrait", "per_page": 8},
                timeout=15,
            )
            if not r.ok:
                return None
            photos = r.json().get("photos") or []
            if not photos:
                return None
            chosen = photos[seed % len(photos)]
            src_url = (chosen.get("src") or {}).get("large2x") or (chosen.get("src") or {}).get("portrait")
            if not src_url:
                return None
            img_r = requests.get(src_url, timeout=20)
            if img_r.ok:
                return _valid_photo(img_r.content, size)
        except Exception:
            return None
        return None

    def _try_pollinations(self, prompt: str, size: tuple[int, int], seed: int) -> Image.Image | None:
        try:
            short_p = " ".join(prompt.split())[:340]
            enc = urllib.parse.quote(short_p, safe="")
            url = f"https://image.pollinations.ai/prompt/{enc}?width=768&height=1344&nologo=true&seed={seed}&model=flux"
            r = requests.get(url, headers={"User-Agent": "VelrixCinema/2.0"}, timeout=28)
            if r.ok and "image/" in (r.headers.get("Content-Type") or "").lower():
                return _valid_photo(r.content, size)
        except Exception:
            return None
        return None

    def _procedural_cinematic_bg(self, mood: str, size: tuple[int, int], index: int) -> Image.Image:
        w, h = size
        palettes = {
            "crisis": ("#1A0710", "#050711", "#F43F5E", "#F59E0B"),
            "tension": ("#13091F", "#050816", "#A855F7", "#F43F5E"),
            "solution": ("#061826", "#050816", "#22D3EE", "#10B981"),
            "cta": ("#0D0A24", "#040712", "#8B5CF6", "#22D3EE"),
        }
        top_c, bot_c, glow1, glow2 = palettes.get(mood, palettes["tension"])
        base = Image.new("RGBA", size, _rgba(bot_c))
        grad = Image.new("RGBA", size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        step = max(2, h // 28)
        for y in range(0, h, step):
            a = int(215 * (1.0 - y / max(1, h)))
            gd.rectangle((0, y, w, y + step), fill=_rgba(top_c, a))
        img = Image.alpha_composite(base, grad.filter(ImageFilter.GaussianBlur(45)))

        # Deep bokeh cinema lighting
        cx1 = int(w * (0.24 if index % 2 else 0.78))
        cy1 = int(h * 0.28)
        cx2 = int(w * (0.76 if index % 2 else 0.22))
        cy2 = int(h * 0.70)
        for cx, cy, rad, col, alp in [
            (cx1, cy1, int(w * 0.42), glow1, 130),
            (cx2, cy2, int(w * 0.36), glow2, 95),
            (int(w * 0.5), int(h * 0.52), int(w * 0.28), glow1, 55),
        ]:
            gl = Image.new("RGBA", size, (0, 0, 0, 0))
            ImageDraw.Draw(gl).ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=_rgba(col, alp))
            img = Image.alpha_composite(img, gl.filter(ImageFilter.GaussianBlur(110)))

        # Subtle HUD wireframe + telemetry bars in center visual area (depth feel, never text clutter)
        hud = Image.new("RGBA", size, (0, 0, 0, 0))
        hd = ImageDraw.Draw(hud)
        for x in range(0, w, 90):
            hd.line((x, 0, x, h), fill=_rgba(glow1, 18), width=1)
        for y in range(0, h, 90):
            hd.line((0, y, w, y), fill=_rgba(glow1, 18), width=1)
        # Abstract glowing dashboard card silhouette in middle background
        panel = (int(w * 0.12), int(h * 0.44), int(w * 0.88), int(h * 0.65))
        hd.rounded_rectangle(panel, radius=32, fill=_rgba("#0B1328", 115), outline=_rgba(glow1, 75), width=2)
        bar_x = panel[0] + 44
        bar_base = panel[3] - 42
        heights = [85, 130, 72, 165, 118, 190, 142, 210]
        bw = (panel[2] - panel[0] - 88 - 7 * 18) // 8
        for bi, bh in enumerate(heights):
            bx = bar_x + bi * (bw + 18)
            h_scaled = int(bh * (0.75 if mood == "crisis" else 1.0))
            bcol = glow1 if bi >= 5 else glow2
            hd.rounded_rectangle((bx, bar_base - h_scaled, bx + bw, bar_base), radius=10, fill=_rgba(bcol, 135))
        img = Image.alpha_composite(img, hud)
        return img

    def generate_scene_art(self, scene: SceneSpec, size: tuple[int, int] = (1080, 1920)) -> tuple[Image.Image, str]:
        seed = int(hashlib.sha256(f"{scene.index}:{scene.headline}:{scene.image_prompt}".encode("utf-8")).hexdigest()[:8], 16)
        if self.use_ai_images and scene.image_prompt:
            img = self._try_gemini_image(scene.image_prompt, size)
            if img is not None:
                return img, "gemini_image"
            img = self._try_pexels(scene.image_prompt, size, seed)
            if img is not None:
                return img, "pexels"
            img = self._try_pollinations(scene.image_prompt, size, seed)
            if img is not None:
                return img, "pollinations"
        return self._procedural_cinematic_bg(scene.mood, size, scene.index), "procedural_cinema"

    def _apply_cinema_grade(self, bg: Image.Image) -> Image.Image:
        w, h = bg.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        # Top gradient for badge/toast/hook readability
        top_h = int(h * 0.44)
        for y in range(0, top_h, 6):
            p = 1.0 - (y / max(1, top_h))
            a = int(215 * (p ** 1.35))
            d.rectangle((0, y, w, y + 6), fill=(4, 7, 18, a))
        # Bottom gradient for CapCut subtitles readability
        bot_start = int(h * 0.56)
        bot_h = h - bot_start
        for y in range(bot_start, h, 6):
            p = (y - bot_start) / max(1, bot_h)
            a = int(225 * (p ** 1.25))
            d.rectangle((0, y, w, y + 6), fill=(4, 7, 18, a))
        return Image.alpha_composite(bg, overlay)

    def compose_video_frame(
        self,
        scene: SceneSpec,
        total_scenes: int,
        package: ContentPackage,
        bg_art: Image.Image,
        out_path: Path,
    ) -> Path:
        img = self._apply_cinema_grade(bg_art.copy())
        draw = ImageDraw.Draw(img)
        w, h = img.size

        # Kesin Safe-Zone sinirlari (sag 145px, ust 210px, alt 370px temiz)
        left = 74
        right_lim = w - 150
        max_w = right_lim - left

        mood_color = {
            "crisis": "#F43F5E",
            "tension": "#F59E0B",
            "solution": "#22D3EE",
            "cta": "#8B5CF6",
        }.get(scene.mood, "#22D3EE")

        # 1) Ust ince ilerleme cubugu
        bar_y = 210
        draw.rounded_rectangle((left, bar_y, right_lim, bar_y + 8), radius=4, fill=(255, 255, 255, 45))
        prog = int(max_w * (scene.index / max(1, total_scenes)))
        draw.rounded_rectangle((left, bar_y, left + max(28, prog), bar_y + 8), radius=4, fill=_rgba(mood_color, 240))

        # 2) Dizi / Sahne rozeti
        ep_num = (package.metadata or {}).get("episode_number", 1)
        series = (package.metadata or {}).get("series_name") or package.pillar
        badge_txt = f"{series.upper()} #{ep_num}  •  {scene.stage}"
        bf = _load_font(22, bold=True)
        bw, bh = _measure(draw, badge_txt, bf, spacing=0)
        draw.rounded_rectangle((left, 234, left + bw + 36, 234 + bh + 18), radius=999, fill=_rgba(mood_color, 225))
        draw.text((left + 18, 241), badge_txt, font=bf, fill=(255, 255, 255, 255))

        cur_y = 296

        # 3) Gercekci iOS / WhatsApp / Velrix OS Bildirim Karti (varsa)
        if scene.notification_toast:
            parts = scene.notification_toast.split("|", 1)
            sender = parts[0].strip()
            msg = parts[1].strip() if len(parts) > 1 else sender
            if len(parts) == 1:
                sender = "VELRİX BİLDİRİM • şimdi"
            toast_h = 116
            tbox = (left, cur_y, right_lim, cur_y + toast_h)
            draw.rounded_rectangle(tbox, radius=24, fill=(10, 16, 32, 218), outline=_rgba(mood_color, 185), width=2)
            # Durum noktasi
            draw.ellipse((tbox[0] + 20, tbox[1] + 22, tbox[0] + 36, tbox[1] + 38), fill=_rgba(mood_color, 255))
            sf = _load_font(21, bold=True)
            draw.text((tbox[0] + 48, tbox[1] + 18), sender[:48], font=sf, fill=_rgba(mood_color, 255))
            mf, mw = _fit_text(draw, msg, max_w - 44, 52, 26, 18, bold=True, spacing=4)
            draw.multiline_text((tbox[0] + 22, tbox[1] + 50), mw, font=mf, fill=(248, 250, 252, 255), spacing=4)
            cur_y = tbox[3] + 26

        # 4) 0.4 sn Odak Basligi (en fazla 3-4 kelime, golgeli, dev ve net)
        if scene.headline:
            hf, hw = _fit_text(draw, scene.headline.upper(), max_w, 185, 66, 38, bold=True, spacing=8)
            draw.multiline_text((left + 3, cur_y + 4), hw, font=hf, fill=(0, 0, 0, 200), spacing=8)
            draw.multiline_text((left, cur_y), hw, font=hf, fill=(255, 255, 255, 255), spacing=8)
            _, hh = _measure(draw, hw, hf, spacing=8)
            cur_y += hh + 18

        # 5) Parlayan KPI kapsulu (varsa)
        if scene.kpi_badge:
            kf = _load_font(30, bold=True)
            kw, kh = _measure(draw, scene.kpi_badge, kf, spacing=0)
            kbox = (left, cur_y, min(right_lim, left + kw + 48), cur_y + kh + 24)
            draw.rounded_rectangle(kbox, radius=18, fill=(8, 15, 32, 215), outline=_rgba(mood_color, 235), width=3)
            draw.text((kbox[0] + 24, kbox[1] + 10), scene.kpi_badge, font=kf, fill=_rgba(mood_color, 255))

        # 6) Alt-ust marka imzasi (CapCut altyazilarinin hemen ustunde, cakismaz)
        draw.text((left, 1285), f"{self.cfg.brand.logo_text}  •  {self.cfg.brand.brand_handle}", font=_load_font(22, bold=True), fill=(203, 213, 225, 195))

        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").save(out_path, format="PNG", optimize=True)
        return out_path

    def render_cinematic_post(self, package: ContentPackage, hero_art: Image.Image, out_path: Path) -> Path:
        s = 2
        w, h = self.cfg.render.post_w * s, self.cfg.render.post_h * s
        bg = ImageOps.fit(hero_art.convert("RGB"), (w, h), method=_resample(), centering=(0.5, 0.35)).convert("RGBA")
        # Sinematik karartma
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for y in range(0, h, 8):
            p = y / max(1, h)
            a = int(125 + 115 * (p ** 1.15))
            od.rectangle((0, y, w, y + 8), fill=(5, 8, 20, a))
        img = Image.alpha_composite(bg, ov)
        draw = ImageDraw.Draw(img)
        m = 72 * s

        ep_num = (package.metadata or {}).get("episode_number", 1)
        series = (package.metadata or {}).get("series_name") or package.pillar
        b_txt = f"{series.upper()} • BÖLÜM {ep_num}"
        bf = _load_font(24 * s, bold=True)
        bw, bh = _measure(draw, b_txt, bf, spacing=0)
        draw.rounded_rectangle((m, 72 * s, m + bw + 44 * s, 72 * s + bh + 22 * s), radius=999, fill=_rgba("#8B5CF6", 235))
        draw.text((m + 22 * s, 81 * s), b_txt, font=bf, fill=(255, 255, 255, 255))

        tf, tw = _fit_text(draw, package.hook, w - 2 * m, 230 * s, 68 * s, 38 * s, bold=True, spacing=10 * s)
        draw.multiline_text((m + 3 * s, 164 * s), tw, font=tf, fill=(0, 0, 0, 190), spacing=10 * s)
        draw.multiline_text((m, 160 * s), tw, font=tf, fill=(255, 255, 255, 255), spacing=10 * s)

        # KPI Pill
        kf = _load_font(34 * s, bold=True)
        k_txt = f"{package.metric}   •   {package.roi}"
        kw, kh = _measure(draw, k_txt, kf, spacing=0)
        draw.rounded_rectangle((m, 415 * s, min(w - m, m + kw + 48 * s), 415 * s + kh + 26 * s), radius=20 * s, fill=(7, 16, 32, 220), outline=_rgba("#22D3EE", 235), width=3 * s)
        draw.text((m + 24 * s, 426 * s), k_txt, font=kf, fill=_rgba("#22D3EE", 255))

        # Glassmorphism Once / Sonra Kartlari
        gap = 24 * s
        cw = (w - 2 * m - gap) // 2
        cy1, cy2 = 580 * s, 945 * s
        for box, lbl, body, col in [
            ((m, cy1, m + cw, cy2), "ÖNCE (KRİZ)", package.problem, "#F43F5E"),
            ((m + cw + gap, cy1, w - m, cy2), "VELRİX SONRASI", package.solution, "#22D3EE"),
        ]:
            draw.rounded_rectangle(box, radius=28 * s, fill=(9, 15, 30, 224), outline=_rgba(col, 200), width=2 * s)
            draw.text((box[0] + 26 * s, box[1] + 26 * s), lbl, font=_load_font(22 * s, bold=True), fill=_rgba(col, 255))
            cf, cw_t = _fit_text(draw, body, box[2] - box[0] - 52 * s, box[3] - box[1] - 105 * s, 30 * s, 20 * s, bold=False, spacing=8 * s)
            draw.multiline_text((box[0] + 26 * s, box[1] + 76 * s), cw_t, font=cf, fill=(248, 250, 252, 255), spacing=8 * s)

        # Alt CTA Bandi
        cbox = (m, 985 * s, w - m, 1175 * s)
        draw.rounded_rectangle(cbox, radius=28 * s, fill=(18, 25, 54, 238), outline=_rgba("#8B5CF6", 225), width=3 * s)
        ctf, ctw = _fit_text(draw, package.cta, cbox[2] - cbox[0] - 56 * s, 72 * s, 34 * s, 22 * s, bold=True)
        draw.multiline_text((cbox[0] + 28 * s, cbox[1] + 34 * s), ctw, font=ctf, fill=(255, 255, 255, 255))
        draw.text((cbox[0] + 28 * s, cbox[1] + 118 * s), "Bunu hemen ofis grubuna veya patronuna gönder.", font=_load_font(24 * s, bold=False), fill=_rgba("#22D3EE", 255))

        draw.text((m, 1225 * s), f"{self.cfg.brand.logo_text}   •   {self.cfg.brand.brand_handle}", font=_load_font(24 * s, bold=True), fill=(226, 232, 240, 225))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((self.cfg.render.post_w, self.cfg.render.post_h), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path

    def render_cinematic_story(self, package: ContentPackage, hero_art: Image.Image, out_path: Path) -> Path:
        s = 2
        w, h = self.cfg.render.story_w * s, self.cfg.render.story_h * s
        bg = ImageOps.fit(hero_art.convert("RGB"), (w, h), method=_resample(), centering=(0.5, 0.4)).convert("RGBA")
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for y in range(0, h, 8):
            a = 155 if y < h * 0.5 else 210
            od.rectangle((0, y, w, y + 8), fill=(5, 8, 20, a))
        img = Image.alpha_composite(bg, ov)
        draw = ImageDraw.Draw(img)
        m = 78 * s

        # Kesin Story Safe-Zone: y=275..1540 (ust 260px ve alt 320px tamamen bos)
        ep_num = (package.metadata or {}).get("episode_number", 1)
        b_txt = f"VELRIX AI • BÖLÜM {ep_num}"
        bf = _load_font(24 * s, bold=True)
        bw, bh = _measure(draw, b_txt, bf, spacing=0)
        draw.rounded_rectangle((m, 280 * s, m + bw + 44 * s, 280 * s + bh + 22 * s), radius=999, fill=_rgba("#F43F5E", 235))
        draw.text((m + 22 * s, 289 * s), b_txt, font=bf, fill=(255, 255, 255, 255))

        hf, hw = _fit_text(draw, package.hook, w - 2 * m, 310 * s, 68 * s, 38 * s, bold=True, spacing=12 * s)
        draw.multiline_text((m + 3 * s, 378 * s), hw, font=hf, fill=(0, 0, 0, 195), spacing=12 * s)
        draw.multiline_text((m, 374 * s), hw, font=hf, fill=(255, 255, 255, 255), spacing=12 * s)

        # Sonuc Karti
        sbox = (m, 725 * s, w - m, 1005 * s)
        draw.rounded_rectangle(sbox, radius=28 * s, fill=(9, 15, 30, 224), outline=_rgba("#22D3EE", 215), width=3 * s)
        mf, mw = _fit_text(draw, package.metric, sbox[2] - sbox[0] - 60 * s, 100 * s, 62 * s, 34 * s, bold=True)
        draw.multiline_text((sbox[0] + 30 * s, sbox[1] + 34 * s), mw, font=mf, fill=_rgba("#22D3EE", 255))
        rf, rw = _fit_text(draw, f"{package.roi} — {package.solution}", sbox[2] - sbox[0] - 60 * s, 115 * s, 29 * s, 20 * s, bold=False, spacing=8 * s)
        draw.multiline_text((sbox[0] + 30 * s, sbox[1] + 138 * s), rw, font=rf, fill=(248, 250, 252, 255), spacing=8 * s)

        # Anket / Etkilesim Karti
        qbox = (m, 1045 * s, w - m, 1445 * s)
        draw.rounded_rectangle(qbox, radius=28 * s, fill=(18, 25, 54, 236), outline=_rgba("#8B5CF6", 220), width=3 * s)
        draw.text((qbox[0] + 30 * s, qbox[1] + 30 * s), "ANKET • YANITLA", font=_load_font(22 * s, bold=True), fill=_rgba("#22D3EE", 255))
        q_txt = (package.platform_texts.get("instagram").first_comment if package.platform_texts.get("instagram") else "") or "Sizde bu süreç kaç saat sürüyor?"
        qf, qw = _fit_text(draw, q_txt, qbox[2] - qbox[0] - 60 * s, 145 * s, 40 * s, 24 * s, bold=True, spacing=8 * s)
        draw.multiline_text((qbox[0] + 30 * s, qbox[1] + 82 * s), qw, font=qf, fill=(255, 255, 255, 255), spacing=8 * s)
        cf, cw_t = _fit_text(draw, package.cta, qbox[2] - qbox[0] - 60 * s, 80 * s, 30 * s, 20 * s, bold=True)
        draw.multiline_text((qbox[0] + 30 * s, qbox[1] + 275 * s), cw_t, font=cf, fill=_rgba("#FACC15", 255))

        draw.text((m, 1495 * s), f"{self.cfg.brand.logo_text}   •   {self.cfg.brand.brand_handle}", font=_load_font(26 * s, bold=True), fill=(226, 232, 240, 225))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").resize((self.cfg.render.story_w, self.cfg.render.story_h), resample=_resample()).save(out_path, format="PNG", optimize=True)
        return out_path