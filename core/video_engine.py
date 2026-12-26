import random
import asyncio
import re
import subprocess
from pathlib import Path
import edge_tts
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1080, 1920

THEMES = {
    "cyber_slate": {
        "bg_top": (8, 14, 28),
        "bg_bot": (13, 24, 46),
        "glow": (14, 116, 144),
        "card": (20, 32, 56),
        "card_alt": (15, 25, 44),
        "accent": (56, 189, 248),
        "accent_text": (8, 14, 28),
        "danger": (244, 63, 94),
        "success": (16, 185, 129),
        "text": (248, 250, 252),
        "muted": (148, 163, 184),
        "grid": (30, 48, 82),
    },
    "industrial_amber": {
        "bg_top": (15, 15, 18),
        "bg_bot": (28, 24, 18),
        "glow": (180, 83, 9),
        "card": (36, 33, 28),
        "card_alt": (26, 24, 21),
        "accent": (251, 191, 36),
        "accent_text": (15, 15, 18),
        "danger": (239, 68, 68),
        "success": (34, 197, 94),
        "text": (250, 250, 249),
        "muted": (168, 162, 158),
        "grid": (55, 48, 36),
    },
    "executive_emerald": {
        "bg_top": (8, 20, 18),
        "bg_bot": (11, 34, 29),
        "glow": (5, 150, 105),
        "card": (18, 43, 38),
        "card_alt": (13, 32, 28),
        "accent": (52, 211, 153),
        "accent_text": (6, 22, 18),
        "danger": (248, 113, 113),
        "success": (110, 231, 183),
        "text": (240, 253, 250),
        "muted": (148, 185, 176),
        "grid": (26, 60, 52),
    },
    "crimson_alert": {
        "bg_top": (18, 10, 16),
        "bg_bot": (32, 16, 24),
        "glow": (190, 18, 60),
        "card": (42, 24, 34),
        "card_alt": (30, 17, 25),
        "accent": (251, 113, 133),
        "accent_text": (20, 8, 14),
        "danger": (244, 63, 94),
        "success": (56, 189, 248),
        "text": (255, 241, 242),
        "muted": (190, 155, 165),
        "grid": (64, 32, 46),
    },
}


def _tr_upper(text: str) -> str:
    return (text or "").replace("i", "İ").replace("ı", "I").upper()


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, start_size: int = 76, min_size: int = 34) -> ImageFont.FreeTypeFont:
    for size in range(start_size, min_size - 1, -2):
        font = _load_font(size, bold=True)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
    return _load_font(min_size, bold=True)


def _wrap_px(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bw = draw.textbbox((0, 0), test, font=font)[2]
        if bw <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _run_cmd(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"Komut hatası ({cmd[0]}):\n{res.stderr[-800:]}")
    return res.stdout


def _audio_duration(path: Path) -> float:
    out = _run_cmd(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    ).strip()
    return float(out)


async def _tts_with_timings(text: str, output_mp3: Path, voice: str = "tr-TR-AhmetNeural", rate: str = "+22%") -> list[dict]:
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)

    timings: list[dict] = []
    with open(output_mp3, "wb") as f:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                w_text = (chunk.get("text") or "").strip()
                if w_text:
                    start_s = chunk["offset"] / 10_000_000.0
                    end_s = (chunk["offset"] + chunk["duration"]) / 10_000_000.0
                    timings.append({"text": w_text, "start": start_s, "end": max(start_s + 0.08, end_s)})
    return timings


def _fallback_timings(text: str, duration: float) -> list[dict]:
    words = text.split()
    if not words:
        return []
    weights = [max(2, len(w)) for w in words]
    total_w = sum(weights)
    cursor = 0.0
    out = []
    for w, wt in zip(words, weights):
        seg = (wt / total_w) * duration
        out.append({"text": w, "start": cursor, "end": cursor + seg})
        cursor += seg
    return out


def _make_background(theme: dict) -> Image.Image:
    """Sinematik, ucretsiz ve yuksek kontrastli prosedurel arka plan (1080x1920)."""
    bg_top = theme.get("bg_top", (8, 14, 28))
    bg_bot = theme.get("bg_bot", (13, 24, 46))
    glow = theme.get("glow", (14, 116, 144))
    accent = theme.get("accent", (56, 189, 248))
    grid_col = theme.get("grid", (30, 48, 82))

    # 1. Dikey yumusak gecis (gradient)
    img = Image.new("RGBA", (WIDTH, HEIGHT), (*bg_top, 255))
    grad = Image.new("RGBA", (1, HEIGHT))
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        r = int(bg_top[0] + (bg_bot[0] - bg_top[0]) * t)
        g = int(bg_top[1] + (bg_bot[1] - bg_top[1]) * t)
        b = int(bg_top[2] + (bg_bot[2] - bg_top[2]) * t)
        grad.putpixel((0, y), (r, g, b, 255))
    img = grad.resize((WIDTH, HEIGHT))

    # 2. Cift katmanli radyal parlama (depth glow)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for step in range(28, 0, -1):
        ratio = step / 28.0
        alpha = int(14 * (1 - ratio * 0.85))
        rad_top = int(560 * ratio)
        odraw.ellipse(
            (WIDTH // 2 - rad_top, -120 - rad_top // 2, WIDTH // 2 + rad_top, 420 + rad_top // 2),
            fill=(*glow, alpha),
        )
        rad_bot = int(460 * ratio)
        odraw.ellipse(
            (int(WIDTH * 0.82) - rad_bot, int(HEIGHT * 0.78) - rad_bot, int(WIDTH * 0.82) + rad_bot, int(HEIGHT * 0.78) + rad_bot),
            fill=(*accent, max(1, alpha // 2)),
        )
    img = Image.alpha_composite(img, overlay)

    # 3. Ince teknik izgaralar (subtle architectural grid)
    grid_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grid_layer)
    spacing = 90
    for x in range(0, WIDTH, spacing):
        gdraw.line([(x, 0), (x, HEIGHT)], fill=(*grid_col, 42), width=1)
    for y in range(0, HEIGHT, spacing):
        gdraw.line([(0, y), (WIDTH, y)], fill=(*grid_col, 42), width=1)
    img = Image.alpha_composite(img, grid_layer)

    # 4. Kenar vinyeti (vignette - kartlari ve yaziyi one cikarir)
    vig = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vig)
    for step in range(18):
        margin = step * 18
        alpha = int(18 * (1 - step / 18.0))
        vdraw.rectangle([margin, margin, WIDTH - margin, HEIGHT - margin], outline=(0, 0, 0, alpha), width=22)
    img = Image.alpha_composite(img, vig)

    return img.convert("RGB")
    sw, sh = 108, 192
    small = Image.new("RGB", (sw, sh))
    px = small.load()
    bt, bb, gl = theme["bg_top"], theme["bg_bot"], theme["glow"]
    gx, gy = 0.85 * sw, 0.16 * sh
    for y in range(sh):
        t = y / max(1, sh - 1)
        for x in range(sw):
            dx = (x - gx) / sw
            dy = (y - gy) / (sh * 0.55)
            d2 = dx * dx + dy * dy
            g = max(0.0, 1.0 - d2 * 1.45) * 0.42
            r = int(min(255, bt[0] + (bb[0] - bt[0]) * t + (gl[0] - bt[0]) * g))
            gr = int(min(255, bt[1] + (bb[1] - bt[1]) * t + (gl[1] - bt[1]) * g))
            b = int(min(255, bt[2] + (bb[2] - bt[2]) * t + (gl[2] - bt[2]) * g))
            px[x, y] = (r, gr, b)
    bg = small.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(bg)
    for y in range(90, 1580, 68):
        for x in range(60, WIDTH - 40, 68):
            draw.ellipse([(x, y), (x + 3, y + 3)], fill=theme["grid"])
    return bg


def _draw_header(draw: ImageDraw.ImageDraw, brand_name: str, badge: str, theme: dict) -> None:
    f_brand = _load_font(34, bold=True)
    f_badge = _load_font(27, bold=True)

    draw.rounded_rectangle([(80, 96), (112, 128)], radius=7, fill=theme["accent"])
    draw.text((132, 92), _tr_upper(brand_name), fill=theme["text"], font=f_brand)

    badge_txt = _tr_upper(badge or "ANALİZ")
    bb = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = (bb[2] - bb[0]) + 44
    bx = WIDTH - 80 - bw
    draw.rounded_rectangle([(bx, 86), (bx + bw, 138)], radius=24, fill=theme["card"], outline=theme["accent"], width=2)
    draw.text((bx + 22, 96), badge_txt, fill=theme["accent"], font=f_badge)


def _render_scene_base(brand_name: str, scene: dict, theme: dict, idx: int, total: int) -> Image.Image:
    img = _make_background(theme)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, brand_name, scene.get("badge", "ANALİZ"), theme)

    layout = (scene.get("layout") or "hook").strip().lower()
    if idx == 0:
        layout = "hook"
    elif idx == total - 1:
        layout = "cta"

    f_head_big = _load_font(74, bold=True)
    f_head_md = _load_font(58, bold=True)
    f_sub = _load_font(38, bold=False)
    f_item = _load_font(36, bold=False)
    f_label = _load_font(30, bold=True)

    if layout == "hook":
        y = 320
        draw.rectangle([(80, y - 34), (210, y - 22)], fill=theme["accent"])
        metric = str(scene.get("metric") or "").strip()
        if metric:
            fm = _fit_font(draw, metric, 840, start_size=62, min_size=36)
            mb = draw.textbbox((0, 0), metric, font=fm)
            mw = min(920, (mb[2] - mb[0]) + 64)
            draw.rounded_rectangle([(80, y), (80 + mw, y + 108)], radius=18, fill=theme["accent"])
            draw.text((112, y + (108 - (mb[3] - mb[1])) // 2 - mb[1]), metric, fill=theme["accent_text"], font=fm)
            y += 155
        for line in _wrap_px(draw, scene.get("headline", ""), f_head_big, 920)[:5]:
            draw.text((80, y), line, fill=theme["text"], font=f_head_big)
            y += 92
        y += 32
        for line in _wrap_px(draw, scene.get("subtext", ""), f_sub, 900)[:3]:
            draw.text((80, y), line, fill=theme["muted"], font=f_sub)
            y += 54

    elif layout == "comparison":
        y = 225
        for line in _wrap_px(draw, scene.get("headline", ""), f_head_md, 920)[:2]:
            draw.text((80, y), line, fill=theme["text"], font=f_head_md)
            y += 72
        y += 38

        left_title = _tr_upper(scene.get("left_title") or "MANUEL AKIŞ")
        left_items = scene.get("left_items") or [scene.get("subtext", "Dağınık ve yavaş onaylar")]
        draw.rounded_rectangle([(80, y), (1000, y + 320)], radius=26, fill=theme["card_alt"], outline=theme["danger"], width=3)
        draw.rounded_rectangle([(116, y + 34), (132, y + 74)], radius=4, fill=theme["danger"])
        draw.text((150, y + 36), left_title, fill=theme["danger"], font=f_label)
        iy = y + 104
        for item in left_items[:2]:
            for ln in _wrap_px(draw, f"✕  {item}", f_item, 830)[:2]:
                draw.text((116, iy), ln, fill=theme["text"], font=f_item)
                iy += 48
            iy += 18

        vy = y + 356
        draw.rounded_rectangle([(475, vy - 14), (605, vy + 46)], radius=28, fill=theme["accent"])
        draw.text((514, vy - 3), "VS", fill=theme["accent_text"], font=f_label)

        y2 = y + 420
        right_title = _tr_upper(scene.get("right_title") or "VELRIX AI")
        right_items = scene.get("right_items") or ["Tek merkezden otomatik akış"]
        draw.rounded_rectangle([(80, y2), (1000, y2 + 320)], radius=26, fill=theme["card"], outline=theme["success"], width=3)
        draw.rounded_rectangle([(116, y2 + 34), (132, y2 + 74)], radius=4, fill=theme["success"])
        draw.text((150, y2 + 36), right_title, fill=theme["success"], font=f_label)
        iy = y2 + 104
        for item in right_items[:2]:
            for ln in _wrap_px(draw, f"✓  {item}", f_item, 830)[:2]:
                draw.text((116, iy), ln, fill=theme["text"], font=f_item)
                iy += 48
            iy += 18

    elif layout == "metric_bar":
        y = 240
        for line in _wrap_px(draw, scene.get("headline", ""), f_head_md, 920)[:3]:
            draw.text((80, y), line, fill=theme["text"], font=f_head_md)
            y += 72
        y += 28
        if scene.get("is_example", True):
            f_tiny = _load_font(24, bold=True)
            draw.rounded_rectangle([(80, y), (330, y + 44)], radius=12, fill=theme["card"], outline=theme["muted"], width=1)
            draw.text((100, y + 9), "ÖRNEK SENARYO", fill=theme["muted"], font=f_tiny)
            y += 72

        bars = scene.get("bars") or [
            {"label": "Manuel Süreç", "value": 90, "note": "Yüksek bekleme"},
            {"label": "Otomatik Akış", "value": 20, "note": "Hızlı onay"},
        ]
        draw.rounded_rectangle([(80, y), (1000, y + 520)], radius=28, fill=theme["card"])
        by = y + 60
        for b_idx, bar in enumerate(bars[:3]):
            lbl = str(bar.get("label") or f"Adım {b_idx+1}")
            note = str(bar.get("note") or "")
            raw_val = bar.get("value", 50)
            try:
                pct = float(raw_val)
            except Exception:
                m = re.search(r"(\d+(?:\.\d+)?)", str(raw_val))
                pct = float(m.group(1)) if m else 50.0
            pct = max(8.0, min(100.0, pct))
            bar_color = theme["danger"] if b_idx == 0 else (theme["success"] if b_idx == len(bars[:3]) - 1 else theme["accent"])

            draw.text((120, by), lbl, fill=theme["text"], font=f_label)
            if note:
                nb = draw.textbbox((0, 0), note, font=f_label)
                draw.text((960 - (nb[2] - nb[0]), by), note, fill=bar_color, font=f_label)
            track_y = by + 54
            draw.rounded_rectangle([(120, track_y), (960, track_y + 44)], radius=18, fill=theme["card_alt"])
            fill_x = int(120 + 840 * (pct / 100.0))
            draw.rounded_rectangle([(120, track_y), (fill_x, track_y + 44)], radius=18, fill=bar_color)
            by += 155

    elif layout == "steps":
        y = 240
        for line in _wrap_px(draw, scene.get("headline", ""), f_head_md, 920)[:2]:
            draw.text((80, y), line, fill=theme["text"], font=f_head_md)
            y += 72
        y += 60
        steps = scene.get("steps") or ["Veri otomatik alınır", "Yapay zeka sınıflandırır", "Onay tek ekranda biter"]
        step_gap = 210
        line_top = y + 48
        line_bot = y + (min(3, len(steps)) - 1) * step_gap + 48
        draw.line([(134, line_top), (134, line_bot)], fill=theme["accent"], width=5)

        for s_idx, step_txt in enumerate(steps[:3]):
            sy = y + s_idx * step_gap
            draw.ellipse([(88, sy), (180, sy + 92)], fill=theme["accent"])
            num = f"0{s_idx + 1}"
            nb = draw.textbbox((0, 0), num, font=_load_font(36, bold=True))
            draw.text((134 - (nb[2] - nb[0]) // 2, sy + 24), num, fill=theme["accent_text"], font=_load_font(36, bold=True))

            draw.rounded_rectangle([(212, sy - 10), (1000, sy + 128)], radius=22, fill=theme["card"])
            slines = _wrap_px(draw, str(step_txt), f_item, 720)[:2]
            ty = sy + (138 - len(slines) * 46) // 2 - 8
            for ln in slines:
                draw.text((246, ty), ln, fill=theme["text"], font=f_item)
                ty += 46

    else:  # cta
        y = 330
        for line in _wrap_px(draw, scene.get("headline", ""), f_head_big, 920)[:3]:
            draw.text((80, y), line, fill=theme["text"], font=f_head_big)
            y += 90
        y += 28
        for line in _wrap_px(draw, scene.get("subtext", ""), f_sub, 900)[:3]:
            draw.text((80, y), line, fill=theme["muted"], font=f_sub)
            y += 52
        y += 54
        kw = _tr_upper(scene.get("cta_keyword") or "ANALİZ")
        f_kw = _fit_font(draw, f"Yoruma yaz: {kw}", 780, start_size=56, min_size=36)
        draw.rounded_rectangle([(80, y), (1000, y + 170)], radius=30, fill=theme["accent"])
        kb = draw.textbbox((0, 0), f"Yoruma yaz: {kw}", font=f_kw)
        draw.text((540 - (kb[2] - kb[0]) // 2, y + (170 - (kb[3] - kb[1])) // 2 - kb[1]), f"Yoruma yaz: {kw}", fill=theme["accent_text"], font=f_kw)
        f_url = _load_font(34, bold=True)
        url_txt = "velrixai.com"
        ub = draw.textbbox((0, 0), url_txt, font=f_url)
        draw.text((540 - (ub[2] - ub[0]) // 2, y + 210), url_txt, fill=theme["accent"], font=f_url)

    return img


def _chunk_timings(timings: list[dict], max_words: int = 3, max_chars: int = 20) -> list[list[dict]]:
    chunks = []
    cur = []
    cur_len = 0
    for item in timings:
        w_len = len(item["text"])
        if cur and (len(cur) >= max_words or cur_len + w_len + 1 > max_chars):
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(item)
        cur_len += w_len + 1
    if cur:
        chunks.append(cur)
    return chunks


def _draw_dynamic_frame(base: Image.Image, theme: dict, progress: float, chunk: list[dict] | None, active_idx: int, zoom: float = 1.0) -> Image.Image:
    frame = base.copy()
    if zoom > 1.001:
        nw, nh = int(WIDTH * zoom), int(HEIGHT * zoom)
        scaled = frame.resize((nw, nh), Image.Resampling.BILINEAR)
        left = (nw - WIDTH) // 2
        top = (nh - HEIGHT) // 2
        frame = scaled.crop((left, top, left + WIDTH, top + HEIGHT))

    draw = ImageDraw.Draw(frame)
    # Video-geneli üst ilerleme çubuğu
    draw.rectangle([(0, 0), (WIDTH, 14)], fill=theme["card_alt"])
    px_end = max(14, int(WIDTH * max(0.0, min(1.0, progress))))
    draw.rectangle([(0, 0), (px_end, 14)], fill=theme["accent"])

    # Dinamik kelime vurgulu altyazı (safe zone)
    if chunk:
        words = [_tr_upper(c["text"]) for c in chunk]
        f_cap = _load_font(54, bold=True)
        space_w = 24
        widths = [draw.textbbox((0, 0), w, font=f_cap)[2] - draw.textbbox((0, 0), w, font=f_cap)[0] for w in words]
        total_w = sum(widths) + space_w * (len(words) - 1)
        if total_w > 880:
            f_cap = _load_font(42, bold=True)
            space_w = 18
            widths = [draw.textbbox((0, 0), w, font=f_cap)[2] - draw.textbbox((0, 0), w, font=f_cap)[0] for w in words]
            total_w = sum(widths) + space_w * (len(words) - 1)

        pill_w = min(980, total_w + 88)
        px1 = (WIDTH - pill_w) // 2
        py1, py2 = 1265, 1390
        draw.rounded_rectangle([(px1, py1), (px1 + pill_w, py2)], radius=28, fill=(5, 8, 15), outline=theme["grid"], width=2)

        x = (WIDTH - total_w) // 2
        cy = (py1 + py2) // 2
        for i, (w, ww) in enumerate(zip(words, widths)):
            bb = draw.textbbox((0, 0), w, font=f_cap)
            wh = bb[3] - bb[1]
            wy = cy - wh // 2 - bb[1]
            if i == active_idx:
                draw.rounded_rectangle([(x - 14, py1 + 16), (x + ww + 14, py2 - 16)], radius=18, fill=theme["accent"])
                draw.text((x, wy), w, fill=theme["accent_text"], font=f_cap)
            else:
                draw.text((x, wy), w, fill=theme["text"], font=f_cap)
            x += ww + space_w

    return frame



def _fetch_ai_background(scene: dict, width: int, height: int):
    return None  # Free mode: ucretli dis API kapatildi
    """Sifir API key ile sahneye ozel dikey sinematik AI arka plan gorseli indirir."""
    import random as _rnd
    import urllib.parse
    import urllib.request
    from io import BytesIO
    from PIL import Image, ImageEnhance

    styles = [
        "futuristic dark automated smart factory robotics, neon cyan lighting, cinematic 9:16 vertical, shallow depth of field, no text, 4k",
        "modern corporate executive glass office at night, dramatic moody lighting, data screens glowing, vertical photography, no text, 4k",
        "high-tech AI server room corridor, glowing fiber optics, dark slate and amber contrast, photorealistic vertical shot, no text, 4k",
        "industrial engineer tablet hologram workflow close-up, moody dark cinema aesthetic, vertical 9:16, ultra detailed, no text, 4k",
        "minimalist dark abstract 3d glass waves and light trails, luxury tech keynote aesthetic, vertical wallpaper, no text, 4k",
    ]
    prompt = _rnd.choice(styles)
    encoded = urllib.parse.quote(prompt)

    for attempt in range(2):
        try:
            seed = _rnd.randint(1000, 999999)
            url = f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true&seed={seed}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            img = Image.open(BytesIO(raw)).convert("RGBA").resize((width, height))
            # Yazilarin net okunmasi icin kontrollu karartma
            return ImageEnhance.Brightness(img).enhance(0.58)
        except Exception as e:
            print(f"[BG-WARN] Deneme {attempt + 1} basarisiz: {e}")
    return None


def build_video(
    brand_name: str,
    scenes: list[dict],
    output_mp4: Path,
    work_dir: Path,
    theme_name: str = "cyber_slate",
) -> tuple[Path, float]:
    if not scenes:
        raise ValueError("Boş sahne listesi döndü.")
    scenes = scenes[:4]

    theme = THEMES.get(theme_name, THEMES["cyber_slate"])
    work_dir.mkdir(parents=True, exist_ok=True)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    pad = 0.12

    # 1. Aşama: Tüm sahnelerin seslendirmelerini ve kelime zamanlamalarını üret
    scene_audio_info = []
    total_video_dur = 0.0
    for idx, scene in enumerate(scenes):
        vo_text = str(scene.get("voiceover") or "").strip() or str(scene.get("headline") or brand_name)
        _words = vo_text.split()
        if len(_words) > 14:
            vo_text = " ".join(_words[:14]).rstrip(",;:") + "."
        mp3_path = work_dir / f"voice_{idx}.mp3"
        rate = "+17%" if idx == 0 else "+14%"
        timings = asyncio.run(_tts_with_timings(vo_text, mp3_path, rate=rate))
        audio_dur = _audio_duration(mp3_path)
        if not timings:
            timings = _fallback_timings(vo_text, audio_dur)
        clip_dur = audio_dur + pad
        scene_audio_info.append((mp3_path, audio_dur, clip_dur, timings))
        total_video_dur += clip_dur

    # 2. Aşama: Sahne görsellerini, punch-in kesmeleri ve kelime vurgulu altyazıları oluştur
    clip_paths = []
    elapsed = 0.0
    for idx, (scene, (mp3_path, audio_dur, clip_dur, timings)) in enumerate(zip(scenes, scene_audio_info)):
        base = _render_scene_base(brand_name, scene, theme, idx, len(scenes))
        try:
            ai_bg = _fetch_ai_background(scene, base.width, base.height)
            if ai_bg is not None:
                from PIL import Image
                overlay = base.convert("RGBA")
                # Ustteki mevcut koyu zemini yari saydam yapip AI gorselini altina koy
                base = Image.blend(ai_bg, overlay, alpha=0.48).convert(base.mode)
        except Exception:
            pass
        chunks = _chunk_timings(timings, max_words=3, max_chars=20)
        timeline: list[tuple[float, list[dict] | None, int, float]] = []

        # Flat list of (start, end, chunk, active_idx)
        events = []
        for ch in chunks:
            for ci, item in enumerate(ch):
                st = max(0.0, min(clip_dur - 0.05, item["start"]))
                events.append((st, ch, ci))

        if not events:
            timeline.append((clip_dur, None, -1, 1.0))
        else:
            if events[0][0] > 0.06:
                timeline.append((events[0][0], events[0][1], 0, 1.04))
            for ei, (st, ch, ci) in enumerate(events):
                nxt = events[ei + 1][0] if ei + 1 < len(events) else clip_dur
                dur = max(0.04, nxt - st)
                if ei == 0 and dur > 0.14:
                    timeline.append((0.08, ch, ci, 1.045))
                    timeline.append((dur - 0.08, ch, ci, 1.0))
                else:
                    timeline.append((dur, ch, ci, 1.0))

        frame_lines = []
        local_t = 0.0
        last_png = None
        for fi, (fdur, ch, ci, zoom) in enumerate(timeline):
            prog = (elapsed + local_t) / max(0.1, total_video_dur)
            fr = _draw_dynamic_frame(base, theme, prog, ch, ci, zoom=zoom)
            png_path = work_dir / f"s{idx}_f{fi}.png"
            fr.save(png_path)
            frame_lines.append(f"file '{png_path.name}'")
            frame_lines.append(f"duration {fdur:.4f}")
            last_png = png_path
            local_t += fdur
        if last_png is not None:
            frame_lines.append(f"file '{last_png.name}'")

        frames_txt = work_dir / f"frames_{idx}.txt"
        frames_txt.write_text("\n".join(frame_lines), encoding="utf-8")

        mp4_path = work_dir / f"clip_{idx}.mp4"
        try:
            _run_cmd(
                [
                    "ffmpeg", "-y",
                    "-f", "concat", "-safe", "0", "-i", str(frames_txt),
                    "-i", str(mp3_path),
                    "-f", "lavfi", "-t", "0.18",
                    "-i", "anoisesrc=color=pink:r=44100:amplitude=0.12",
                    "-f", "lavfi", "-t", f"{clip_dur:.3f}",
                    "-i", "aevalsrc=0.18*sin(2*PI*55*t)*(0.6+0.4*sin(2*PI*2.0*t))+0.09*sin(2*PI*110*t):s=44100",
                    "-filter_complex",
                    (
                        f"[1:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={pad}[vo];"
                        f"[2:a]bandpass=f=1100:width_type=o:w=1.2,afade=t=in:st=0:d=0.03,afade=t=out:st=0.05:d=0.13,volume=0.45,aformat=channel_layouts=stereo[fx];"
                        f"[3:a]lowpass=f=220,volume=0.16,afade=t=in:st=0:d=0.2,afade=t=out:st={max(0.1, clip_dur-0.25):.3f}:d=0.25,aformat=channel_layouts=stereo[bgm];"
                        f"[vo][fx][bgm]amix=inputs=3:duration=first:normalize=0[aout]"
                    ),
                    "-map", "0:v", "-map", "[aout]",
                    "-vf", "scale=1134:2016,crop=1080:1920:'(in_w-out_w)/2+18*sin(t*0.6)':'(in_h-out_h)/2+18*cos(t*0.5)',fps=30,format=yuv420p",
                    "-t", f"{clip_dur:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                    str(mp4_path),
                ]
            )
        except RuntimeError:
            _run_cmd(
                [
                    "ffmpeg", "-y",
                    "-f", "concat", "-safe", "0", "-i", str(frames_txt),
                    "-i", str(mp3_path),
                    "-vf", "fps=30,format=yuv420p",
                    "-af", f"apad=pad_dur={pad}",
                    "-t", f"{clip_dur:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                    str(mp4_path),
                ]
            )
        clip_paths.append(mp4_path)
        elapsed += clip_dur

    concat_file = work_dir / "concat.txt"
    concat_file.write_text("\n".join(f"file '{p.name}'" for p in clip_paths), encoding="utf-8")
    raw_mp4 = work_dir / "raw_concat.mp4"
    _run_cmd(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c", "copy",
            str(raw_mp4),
        ]
    )
    music_dir = Path("assets/music")
    tracks = list(music_dir.glob("*.mp3")) if music_dir.exists() else []
    if not tracks:
        # Telifsiz, hafif ritimli arka plan muzigini FFmpeg ile otomatik uret
        auto_bgm = work_dir / "auto_bgm.mp3"
        try:
            _run_cmd(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi",
                    "-i", "aevalsrc='0.18*sin(2*PI*110*t)*exp(-4*mod(t,0.5))+0.12*sin(2*PI*220*t)*exp(-6*mod(t,0.25))+0.08*sin(2*PI*55*t)':s=44100:d=" + f"{total_video_dur + 1:.2f}",
                    "-af", "lowpass=f=900,aecho=0.8:0.7:120:0.3",
                    "-c:a", "libmp3lame", "-b:a", "96k",
                    str(auto_bgm),
                ]
            )
            if auto_bgm.exists():
                tracks = [auto_bgm]
        except RuntimeError:
            pass

    if tracks:
        bgm = random.choice(tracks)
        try:
            fade_st = max(0.5, total_video_dur - 0.8)
            _run_cmd(
                [
                    "ffmpeg", "-y",
                    "-i", str(raw_mp4),
                    "-stream_loop", "-1", "-i", str(bgm),
                    "-filter_complex",
                    (
                        "[1:a]volume=0.14,aformat=channel_layouts=stereo[bgm];"
                        "[bgm][0:a]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=250[ducked];"
                        f"[0:a][ducked]amix=inputs=2:duration=first:normalize=0,afade=t=out:st={fade_st:.2f}:d=0.8[aout]"
                    ),
                    "-map", "0:v", "-map", "[aout]",
                    "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "128k", "-shortest",
                    str(output_mp4),
                ]
            )
        except RuntimeError:
            raw_mp4.replace(output_mp4)
    else:
        raw_mp4.replace(output_mp4)
    return output_mp4, round(total_video_dur, 1)