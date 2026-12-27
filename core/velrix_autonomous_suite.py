from __future__ import annotations

import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import textwrap
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

VAULT_DIR = Path("flow_vault")
MUSIC_DIR = VAULT_DIR / "music"
VOICE_DIR = VAULT_DIR / "voices"
STOCK_CACHE = VAULT_DIR / "stock_cache"
VIDEO_CACHE = VAULT_DIR / "stock_videos"
MEMORY_FILE = Path("data/apex_memory.json")
DAILY_ROOT = Path("output/daily_pack")
STAGES = ["01_kriz", "02_kaos", "03_velrix", "04_final"]
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
SR = 48000

_XTTS_MODEL = None

PHOTO_QUERIES = [
    "modern industrial factory dark",
    "corporate office night laptop",
    "futuristic technology server room",
    "engineer working tablet warehouse",
    "minimalist dark desk coffee",
    "business executive silhouette glass",
    "data analytics screen dark",
    "manufacturing robotics steel",
    "architecture glass building night",
    "team meeting modern office",
]

VIDEO_QUERIES = [
    "office typing laptop",
    "factory robotics",
    "data technology screen",
    "business stressed office",
]


def _ffprobe_duration(path: Path, default: float = 3.5) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()
        return float(out)
    except Exception:
        return default


def _has_audio(path: Path) -> bool:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            stderr=subprocess.DEVNULL, text=True,
        )
        return "audio" in out.lower()
    except Exception:
        return False


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _load_memory() -> dict[str, Any]:
    if MEMORY_FILE.exists():
        try:
            return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "episode": 0, "used_combos": [], "used_titles": [],
        "used_stock_ids": [], "used_video_ids": [], "used_stories": [], "trend_history": []
    }


def _save_memory(mem: dict[str, Any]) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_live_trends() -> list[str]:
    feeds = [
        "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=tr&gl=TR&ceid=TR:tr",
        "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=tr&gl=TR&ceid=TR:tr",
    ]
    titles: list[str] = []
    for url in feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                root = ET.fromstring(resp.read())
                for item in root.findall(".//item/title")[:8]:
                    if item.text:
                        clean = re.sub(r"\s*-\s*[^-]+$", "", item.text).strip()
                        if clean and clean not in titles:
                            titles.append(clean)
        except Exception:
            continue
    return titles[:10]


def fetch_stock_photo(query: str, mem: dict[str, Any]) -> Path | None:
    STOCK_CACHE.mkdir(parents=True, exist_ok=True)
    used_ids = set(mem.get("used_stock_ids") or [])
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()

    if pixabay_key:
        try:
            r = requests.get(
                "https://pixabay.com/api/",
                params={"key": pixabay_key, "q": query, "image_type": "photo", "per_page": 15, "safesearch": "true"},
                timeout=10,
            )
            if r.status_code == 200:
                hits = [h for h in r.json().get("hits", []) if f"pb_{h['id']}" not in used_ids]
                if hits:
                    pick = random.choice(hits)
                    out_p = STOCK_CACHE / f"pb_{pick['id']}.jpg"
                    out_p.write_bytes(requests.get(pick["largeImageURL"], timeout=15).content)
                    mem.setdefault("used_stock_ids", []).append(f"pb_{pick['id']}")
                    return out_p
        except Exception:
            pass

    cached = list(STOCK_CACHE.glob("*.jpg"))
    return random.choice(cached) if cached else None


def fetch_stock_video(query: str, mem: dict[str, Any]) -> Path | None:
    """Pixabay ucretsiz Video API'den benzersiz HD B-roll klibi indirir."""
    VIDEO_CACHE.mkdir(parents=True, exist_ok=True)
    used_vids = set(mem.get("used_video_ids") or [])
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not pixabay_key:
        return None
    try:
        r = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": pixabay_key, "q": query, "per_page": 10, "safesearch": "true"},
            timeout=12,
        )
        if r.status_code == 200:
            hits = [h for h in r.json().get("hits", []) if f"pbv_{h['id']}" not in used_vids]
            if hits:
                pick = random.choice(hits)
                vids = pick.get("videos") or {}
                vid_url = (vids.get("medium") or vids.get("small") or {}).get("url")
                if vid_url:
                    out_v = VIDEO_CACHE / f"pbv_{pick['id']}.mp4"
                    out_v.write_bytes(requests.get(vid_url, timeout=25).content)
                    mem.setdefault("used_video_ids", []).append(f"pbv_{pick['id']}")
                    return out_v
    except Exception:
        pass
    return None


def _pick_unique_clips(used_combos: list[str], mem: dict[str, Any]) -> list[tuple[str, Path]]:
    pools: dict[str, list[Path]] = {}
    for st in STAGES:
        folder = VAULT_DIR / st
        clips = sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS]) if folder.exists() else []
        if not clips:
            raise RuntimeError(f"flow_vault/{st} klasoru bos! En az 1 .mp4 gerekli.")
        pools[st] = clips

    picked = [(st, random.choice(pools[st])) for st in STAGES]
    for _ in range(30):
        cand = [(st, random.choice(pools[st])) for st in STAGES]
        sig = "|".join(p.name for _, p in cand)
        if sig not in used_combos[-30:]:
            picked = cand
            break

    # Her videoda 3. sahneyi (Velrix / teknoloji) %50 ihtimalle taze Pixabay HD B-roll ile zenginlestir
    if random.random() < 0.5:
        stock_v = fetch_stock_video(random.choice(VIDEO_QUERIES), mem)
        if stock_v and stock_v.exists():
            picked[2] = ("03_velrix", stock_v)

    return picked


def _pick_music() -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    tracks = sorted([p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS])
    return random.choice(tracks) if tracks else None


def _pick_custom_voice(speaker: str) -> Path | None:
    if not VOICE_DIR.exists():
        return None
    voices = sorted([p for p in VOICE_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS])
    if not voices:
        return None
    sp = speaker.lower()
    for v in voices:
        if sp in v.name.lower():
            return v
    return voices[0]


def _try_xtts_clone(text: str, ref_voice: Path, out_wav: Path) -> bool:
    global _XTTS_MODEL
    try:
        os.environ["COQUI_TOS_AGREED"] = "1"
        import torch
        from TTS.api import TTS
        if _XTTS_MODEL is None:
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            _XTTS_MODEL = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(dev)
        _XTTS_MODEL.tts_to_file(text=text, speaker_wav=str(ref_voice), language="tr", file_path=str(out_wav), speed=1.08)
        return out_wav.exists()
    except Exception:
        return False


async def _synth_edge_voice(text: str, speaker: str, out_mp3: Path) -> list[dict[str, Any]]:
    import edge_tts
    voice = "tr-TR-AhmetNeural"
    rate = "+10%" if speaker.upper() == "PATRON" else "+12%"
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    chunks = bytearray()
    words: list[dict[str, Any]] = []
    async for ch in comm.stream():
        if ch.get("type") == "audio":
            chunks.extend(ch["data"])
        elif ch.get("type") == "WordBoundary":
            st = float(ch.get("offset", 0)) / 10_000_000.0
            du = float(ch.get("duration", 0)) / 10_000_000.0
            tx = str(ch.get("text") or "").strip()
            if tx:
                words.append({"word": tx, "start": st, "end": st + max(0.08, du)})
    out_mp3.write_bytes(bytes(chunks))
    return words


def _generate_unique_script(ep_num: int, trends: list[str], used_titles: list[str]) -> dict[str, Any]:
    crises = [
        ("Cuma 17:55 Tedarikçi Krizi", "14 PDF → 8 SANİYE",
         "On dört tedarikçi teklifini on dakikaya kıyasla, yoksa çıkış yok!",
         "Dört saatlik Excel işi bu, çayım bile soğudu...",
         "Sakin ol, Velrix AI'a attım. Sekiz saniyede en kârlısı hazır.",
         "Sekiz saniye mi? Çayını tazele, erken çıkıyorsun!"),
        ("WhatsApp Onay Kaosu", "63 MESAJ → TEK ONAY",
         "Üretim bir saattir duruyor! Onay mesajımı görmedin mi sen?",
         "Gruba altmış üç günaydın çiçeği atmışlar, onay arada kaybolmuş...",
         "Velrix AI yetki zincirini sekiz saniyede onayladı, hat çalışıyor.",
         "Vay be! WhatsApp grubunu hemen sessize alıyorum."),
        ("Kayıp Sözleşme Krizi", "400 KLASÖR → 2 SANİYE",
         "Toplantıya beş dakika var, geçen yılın sözleşmesi nerede?",
         "Eski mühendis işten ayrılmış, dört yüz klasörün hangisinde bu?",
         "Velrix AI tüm arşivi iki saniyede taradı, madde madde ekranda.",
         "İki saniyede mi buldun? Bu sistemi tüm şirkete kuruyoruz."),
        ("Fatura Mutabakat Kabusu", "320 FATURA → 6 SANİYE",
         "Ay sonu geldi, üç yüz yirmi faturada tek kuruş hata istemiyorum!",
         "Gözlerim Excel hücrelerinde eridi, sabahlar olmaz bugün...",
         "Velrix AI tüm faturaları altı saniyede eşleştirdi, üç hata yakaladı.",
         "Üç hatayı da mı buldu? Bugün primin benden!"),
        ("Gece 23:00 İthalat Raporu", "90 SAYFA → 5 SANİYE",
         "Yarın sabah dokuzda yönetim kurulu var, gümrük raporu hazır mı?",
         "Doksan sayfa İngilizce PDF, çevirisi bile sabaha kadar sürer...",
         "Velrix AI beş saniyede özetledi, maliyet tablosunu çıkardı.",
         "Harikasın! Yarın öğlene kadar izinlisin."),
        ("Stok Sayım Paniği", "12 DEPO → 4 SANİYE",
         "Müşteri acil sipariş geçti, hangi depoda kaç ton mal var?",
         "Üç ayrı ERP ekranı, beş Excel tablosu, kafam yandı...",
         "Velrix AI tüm depoları dört saniyede birleştirdi, sevkiyat hazır.",
         "Bu hız ne böyle? Rakipler daha mail açamadı!"),
        ("Kalite Denetim Sürprizi", "85 BELGE → 7 SANİYE",
         "Denetçiler kapıda! Son altı ayın kalite sertifikaları nerede?",
         "Klasörler kilitli dolapta, taraması bile iki saat sürer...",
         "Velrix AI tüm sertifikaları yedi saniyede tek dosyada topladı.",
         "Denetimden tam puan aldık, helal olsun sana!"),
    ]
    c = crises[(ep_num - 1) % len(crises)]
    return {
        "title": f"{c[0]} #{ep_num}",
        "hook_stat": c[1],
        "post_headline": f"{c[0]}: Ekibiniz hâlâ manuel mi uğraşıyor?",
        "post_sub": "Velrix AI, sanayi ve kurumsal şirketlerin belge, arama ve onay süreçlerini saniyelere indirir.",
        "story_poll": f"Sizin şirkette de {c[0].lower()} yaşanıyor mu?",
        "caption": f"{c[0]} 😅 Sizin ofiste de böyle mi?\n\n#mesaisavaslari #ofishayati #yapayzeka #velrixai #reels",
        "first_comment": "Bunu her hafta yaşayan mesai arkadaşını etiketle 😅 Kurumsal demo için 'VELRIX' yazın.",
        "acts": [
            {"speaker": "PATRON", "text": c[2]},
            {"speaker": "CAN", "text": c[3]},
            {"speaker": "CAN", "text": c[4]},
            {"speaker": "PATRON", "text": c[5]},
        ],
    }


def _make_whoosh(out_wav: Path) -> Path:
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "anoisesrc=d=0.18:c=pink:r=48000,highpass=f=180,lowpass=f=1800,afade=t=in:st=0:d=0.04,afade=t=out:st=0.06:d=0.12,volume=0.35",
        "-ar", str(SR), "-ac", "2", str(out_wav),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_wav


def _fmt_ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _build_ass(all_words: list[dict[str, Any]], out_ass: Path) -> Path:
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: ApexPop,Arial,74,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,4,2,70,70,380,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for ci in range(0, len(all_words), 3):
        grp = all_words[ci:ci + 3]
        for wi, w_obj in enumerate(grp):
            t0 = w_obj["start"]
            t1 = grp[wi + 1]["start"] if wi + 1 < len(grp) else w_obj["end"] + 0.08
            hi_col = r"\c&H00FC84C0&" if w_obj.get("stage") == "03_velrix" else r"\c&H0047E0FD&"
            parts = []
            for j, gw in enumerate(grp):
                txt = gw["word"].upper()
                if j == wi:
                    parts.append("{" + hi_col + r"\fscx114\fscy114\t(0,85,\fscx100\fscy100)}" + txt + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parts.append(txt)
            lines.append(f"Dialogue: 0,{_fmt_ass_time(t0)},{_fmt_ass_time(max(t0 + 0.08, t1))},ApexPop,,0,0,0,,{' '.join(parts)}")
    out_ass.write_text("\n".join(lines), encoding="utf-8")
    return out_ass


def _render_hd_card(size: tuple[int, int], tag: str, headline: str, body: str, footer: str, bg_photo: Path | None, out_png: Path, style_idx: int = 0) -> Path:
    """3 farkli ajans tasarim sablonu ile birbirini tekrar etmeyen HD Post/Story."""
    w, h = size
    if bg_photo and bg_photo.exists():
        bg = Image.open(bg_photo).convert("RGB")
        scale = max(w / bg.width, h / bg.height)
        bg = bg.resize((int(bg.width * scale), int(bg.height * scale)), Image.Resampling.LANCZOS)
        left, top = (bg.width - w) // 2, (bg.height - h) // 2
        bg = bg.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(radius=3))
        img = ImageEnhance.Brightness(bg).enhance(0.26)
    else:
        img = Image.new("RGB", (w, h), (10, 10, 16))

    d = ImageDraw.Draw(img)
    accents = [(168, 85, 247), (250, 204, 21), (56, 189, 248)]
    accent = accents[style_idx % len(accents)]
    f_tag = _load_font(30, bold=True)
    f_head = _load_font(64 if h > 1500 else 56, bold=True)
    f_body = _load_font(38, bold=False)
    f_foot = _load_font(30, bold=True)

    if style_idx % 3 == 0:
        # Stil 1: Klasik Luks Editoryal
        d.rectangle([80, 95, 270, 103], fill=accent)
        d.text((80, 130), tag.upper(), fill=accent, font=f_tag)
        y = 260 if h > 1500 else 225
    elif style_idx % 3 == 1:
        # Stil 2: Sol Dikey Vurgu Cizgili Ajans Karti
        d.rectangle([60, 210, 70, h - 250], fill=accent)
        d.text((100, 140), f"// {tag.upper()}", fill=accent, font=f_tag)
        y = 240 if h > 1500 else 210
    else:
        # Stil 3: Minimalist Cerceveli Kutu
        d.rounded_rectangle([55, 75, w - 55, h - 75], radius=28, outline=accent, width=3)
        d.text((95, 130), tag.upper(), fill=accent, font=f_tag)
        y = 260 if h > 1500 else 225

    x_pad = 100 if style_idx % 3 == 1 else 85
    for line in textwrap.wrap(headline, width=21):
        d.text((x_pad, y), line, fill=(252, 252, 255), font=f_head)
        y += 84 if h > 1500 else 74

    y += 46
    for line in textwrap.wrap(body, width=34):
        d.text((x_pad, y), line, fill=(212, 216, 228), font=f_body)
        y += 54

    d.line([(80, h - 180), (w - 80, h - 180)], fill=(90, 90, 120), width=2)
    d.text((80, h - 140), footer, fill=(253, 224, 71), font=f_foot)
    d.text((w - 260, h - 140), "VELRIX AI", fill=(255, 255, 255), font=f_foot)
    img.save(out_png, "PNG")
    return out_png


def _render_single_reel(ep_num: int, bp: dict[str, Any], picked: list[tuple[str, Path]], out_mp4: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="velrix_reel_") as td:
        tmp = Path(td)
        whoosh_wav = _make_whoosh(tmp / "whoosh.wav")
        norm_clips, vo_tracks, sfx_offsets, timeline_words = [], [], [], []
        cursor = 0.0

        for idx, ((stage, clip_path), act) in enumerate(zip(picked, bp["acts"])):
            raw_audio = tmp / f"vo_raw_{idx}.wav"
            clean_wav = tmp / f"vo_{idx}.wav"
            words: list[dict[str, Any]] = []

            custom_ref = _pick_custom_voice(act["speaker"])
            if custom_ref and _try_xtts_clone(act["text"], custom_ref, raw_audio):
                src_vo = raw_audio
            else:
                raw_mp3 = tmp / f"vo_{idx}.mp3"
                words = asyncio.run(_synth_edge_voice(act["text"], act["speaker"], raw_mp3))
                src_vo = raw_mp3

            subprocess.run([
                "ffmpeg", "-y", "-i", str(src_vo),
                "-af", (
                    "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-40dB,"
                    "areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB,areverse,"
                    "highpass=f=80,equalizer=f=200:t=q:w=1.2:g=2.2"
                ),
                "-ar", str(SR), "-ac", "2", str(clean_wav),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            vo_dur = _ffprobe_duration(clean_wav, default=2.3)

            raw_words = [w for w in act["text"].split() if w.strip()]
            if len(words) < max(2, len(raw_words) // 2):
                step = vo_dur / max(1, len(raw_words))
                words = [{"word": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(raw_words)]
            else:
                max_end = max(w["end"] for w in words) or vo_dur
                sc = vo_dur / max_end
                for w in words:
                    w["start"] *= sc
                    w["end"] *= sc

            raw_dur = _ffprobe_duration(clip_path, default=4.0)
            low = clip_path.name.lower()
            trim_start = 1.35 if ("exhausted_engineer" in low or "6278db2f" in low) else 0.05
            avail = max(1.6, raw_dur - trim_start - 0.04)
            clip_dur = round(min(avail, max(1.85, vo_dur + 0.16)), 2)

            nc = tmp / f"act_{idx}.mp4"
            vf = (
                "scale=1160:2062:force_original_aspect_ratio=increase,"
                "crop=1080:1920:'(iw-ow)/2':'(ih-oh)/2',fps=30,"
                "eq=contrast=1.09:saturation=1.07,vignette=PI/5,format=yuv420p"
            )
            if _has_audio(clip_path):
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-t", f"{clip_dur:.2f}", "-vf", vf,
                    "-af", f"aresample={SR},volume=0.55", "-ac", "2", "-ar", str(SR),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-f", "lavfi", "-t", f"{clip_dur:.2f}", "-i", f"anullsrc=r={SR}:cl=stereo",
                    "-t", f"{clip_dur:.2f}", "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            norm_clips.append(nc)
            vo_tracks.append((clean_wav, cursor + 0.03))
            if idx > 0:
                sfx_offsets.append(max(0.0, cursor - 0.05))
            for w in words:
                timeline_words.append({
                    "word": w["word"], "start": cursor + 0.03 + w["start"],
                    "end": min(cursor + clip_dur - 0.02, cursor + 0.03 + w["end"]), "stage": stage,
                })
            cursor += clip_dur

        total_dur = cursor
        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        v_in, v_flt, v_lbl, idx_i = [], [], [], 0
        for vw, off in vo_tracks:
            ms = max(0, int(round(off * 1000)))
            v_in.extend(["-i", str(vw)])
            v_flt.append(f"[{idx_i}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f}[v{idx_i}]")
            v_lbl.append(f"[v{idx_i}]")
            idx_i += 1
        for off in sfx_offsets:
            ms = max(0, int(round(off * 1000)))
            v_in.extend(["-i", str(whoosh_wav)])
            v_flt.append(f"[{idx_i}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f}[s{idx_i}]")
            v_lbl.append(f"[s{idx_i}]")
            idx_i += 1

        vo_master = tmp / "vo_master.wav"
        subprocess.run([
            "ffmpeg", "-y", *v_in,
            "-filter_complex", ";".join(v_flt) + f";{''.join(v_lbl)}amix=inputs={len(v_lbl)}:duration=first:normalize=0,atrim=0:{total_dur:.3f}[vo]",
            "-map", "[vo]", "-ar", str(SR), "-ac", "2", str(vo_master),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        mus = _pick_music()
        final_wav = tmp / "final_audio.wav"
        if mus:
            subprocess.run([
                "ffmpeg", "-y", "-i", str(stitched), "-i", str(vo_master), "-stream_loop", "-1", "-i", str(mus),
                "-filter_complex", (
                    f"[0:a]atrim=0:{total_dur:.3f},volume=0.45[nat];[1:a]asplit=2[vo_m][vo_sc];"
                    f"[2:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume=0.35,"
                    f"afade=t=in:st=0:d=0.2,afade=t=out:st={max(0.3, total_dur - 0.5):.3f}:d=0.5[mus_raw];"
                    f"[mus_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=220[mus_duck];"
                    f"[vo_m]volume=1.30[vo_out];[nat][mus_duck][vo_out]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[aout]"
                ),
                "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(final_wav),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-i", str(stitched), "-i", str(vo_master),
                "-filter_complex", f"[0:a]atrim=0:{total_dur:.3f},volume=0.55[nat];[1:a]volume=1.30[vo_out];[nat][vo_out]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[aout]",
                "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(final_wav),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        ass_file = _build_ass(timeline_words, tmp / "apex_subs.ass")
        ass_escaped = ass_file.as_posix().replace(":", r"\:")
        subprocess.run([
            "ffmpeg", "-y", "-i", str(stitched), "-i", str(final_wav),
            "-vf", f"ass='{ass_escaped}'", "-map", "0:v:0", "-map", "1:a:0",
            "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_mp4),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def _human_times(base_hours: list[int]) -> list[str]:
    return [f"{h:02d}:{random.randint(4, 54):02d}" for h in base_hours]


def run_full_daily_factory(reels_count: int = 3, posts_count: int = 2, stories_count: int = 8) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")

    mem = _load_memory()
    trends = fetch_live_trends()
    day_dir = DAILY_ROOT / f"{datetime.now().strftime('%Y-%m-%d_%H%M')}_UniquePack"
    day_dir.mkdir(parents=True, exist_ok=True)

    schedule_lines = [f"VELRIX AI GUNLUK SIFIR-TEKRAR PAYLASIM PLANI ({datetime.now().strftime('%d.%m.%Y')})\n"]
    reel_times = _human_times([10, 14, 19])
    post_times = _human_times([12, 18])
    story_times = _human_times([9, 11, 13, 15, 16, 18, 20, 22])

    # 1) 3 Benzersiz Reels Videosu
    bps: list[dict[str, Any]] = []
    for i in range(reels_count):
        ep_num = int(mem.get("episode", 0)) + 1
        picked = _pick_unique_clips(mem.get("used_combos") or [], mem)
        bp = _generate_unique_script(ep_num, trends, mem.get("used_titles") or [])
        out_mp4 = day_dir / f"REEL_{i+1}_Bolum_{ep_num:03d}.mp4"
        _render_single_reel(ep_num, bp, picked, out_mp4)
        mem["episode"] = ep_num
        mem["used_combos"] = (mem.get("used_combos") or [])[-50:] + ["|".join(p.name for _, p in picked)]
        mem["used_titles"] = (mem.get("used_titles") or [])[-50:] + [bp["title"]]
        schedule_lines.append(f"[{reel_times[i % len(reel_times)]}] REEL -> {out_mp4.name} | {bp['title']}\n  Aciklama: {bp['caption']}\n  Ilk Yorum: {bp['first_comment']}\n")
        bps.append(bp)

    # 2) 2 Tamamen Farkli HD Post (Farkli metin + farkli Pixabay foto + farkli tasarim stili)
    for i in range(posts_count):
        bp_i = bps[i % len(bps)]
        bg = fetch_stock_photo(PHOTO_QUERIES[(mem["episode"] + i) % len(PHOTO_QUERIES)], mem)
        out_p = day_dir / f"POST_{i+1}.png"
        _render_hd_card(
            (1080, 1350), bp_i["hook_stat"], bp_i["post_headline"], bp_i["post_sub"],
            "Ücretsiz Demo: DM'den 'VELRIX' yaz", bg, out_p, style_idx=i,
        )
        schedule_lines.append(f"[{post_times[i % len(post_times)]}] POST -> {out_p.name} ({bp_i['title']})")

    # 3) 8 Tamamen Farkli HD Story (Canli gundem + farkli foto + farkli tasarim)
    story_pool = [
        ("GÜNÜN ANKETİ", bps[0]["story_poll"], "Yeni bölüm yayında! Mesai arkadaşını etiketle.", "ANKET: EVET / KESİNLİKLE"),
        ("VERİMLİLİK", "Günde 2 saat PDF/Excel aramak yılda 500 saat kayıp demek.", "Velrix AI tüm dökümanları 2 saniyede tarar.", "DM'den 'VELRIX' yaz"),
        ("SANAYİ & ÜRETİM", "WhatsApp gruplarında kaybolan onaylar üretimi durdurmasın.", "Yetki zincirinizi Velrix AI ile otomatize edin.", "Demo için 'VELRIX' yaz"),
        ("GÜNDEM ANALİZİ", trends[0] if trends else "Sanayide dijital dönüşüm hızlanıyor.", "Manuel süreçleri bırakan firmalar rakiplerine fark atıyor.", "Detaylar için DM at"),
        ("KURUMSAL AI", "14 tedarikçi teklifini insan 4 saatte, Velrix AI 8 saniyede kıyaslar.", "Gizli maliyetleri anında yakalayın.", "Ücretsiz Demo: DM 'VELRIX'"),
        ("EKİP KÜLTÜRÜ", "Cuma 17:55'te mesaiye kalmak kader değil.", "Tekrarlayan işleri yapay zekâya bırakın.", "DM'den bilgi al"),
        ("GÜNÜN ÖZETİ", f"Bugünün 3 yeni bölümü yayında: {bps[-1]['title']}", "Profildeki son Reels'e tıkla, 12 saniyede izle.", "REELS LİNKİ EKLE"),
        ("SON ÇAĞRI", "Bu hafta 3 yeni üretim firmasına ücretsiz kurulum demosu açtık.", "Sıraya girmek için hemen mesaj atın.", "DM'den 'VELRIX' yaz"),
    ]
    random.shuffle(story_pool)
    for i in range(stories_count):
        st = story_pool[i % len(story_pool)]
        bg = fetch_stock_photo(PHOTO_QUERIES[(mem["episode"] + i + 3) % len(PHOTO_QUERIES)], mem)
        out_s = day_dir / f"STORY_{i+1:02d}.png"
        _render_hd_card((1080, 1920), st[0], st[1], st[2], st[3], bg, out_s, style_idx=i)
        schedule_lines.append(f"[{story_times[i % len(story_times)]}] STORY -> {out_s.name} ({st[0]})")

    (day_dir / "00_PAYLASIM_PLANI.txt").write_text("\n".join(schedule_lines), encoding="utf-8")
    mem["trend_history"] = trends[:5]
    mem["last_run"] = datetime.now().isoformat(timespec="seconds")
    _save_memory(mem)

    print(f"[VelrixFullFactory] SIFIR-TEKRAR GUNLUK PAKET HAZIR: {day_dir.resolve()}")
    return day_dir


if __name__ == "__main__":
    run_full_daily_factory(reels_count=3, posts_count=2, stories_count=8)