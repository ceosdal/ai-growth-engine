from __future__ import annotations

import contextlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from .config import load_config
from .memory_store import ApexMemory


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _ffmpeg(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Video FFmpeg hatasi: {err[-1000:]}")


# Konusmadaki somut kavram -> Pixabay/Pexels'te yuksek isabetli gorsel sorgular
SEMANTIC_RULES: list[tuple[tuple[str, ...], list[str]]] = [
    (("excel", "tablo", "satır", "kopyala", "veri girişi", "rapor"), ["spreadsheet computer", "typing laptop", "data analytics"]),
    (("tl", "maliyet", "zarar", "para", "bütçe", "kâr", "ciro", "tasarruf", "fatura"), ["finance calculator", "money business", "financial chart"]),
    (("sözleşme", "madde", "ceza", "hukuk", "imza", "belge", "pdf", "evrak"), ["signing contract", "business documents", "reading paper"]),
    (("fabrika", "üretim", "hat", "makine", "cnc", "vardiya", "sanayi"), ["factory robot", "manufacturing machine", "industrial plant"]),
    (("depo", "palet", "irsaliye", "sevkiyat", "lojistik", "kargo", "stok"), ["warehouse forklift", "logistics warehouse", "shipping boxes"]),
    (("kriz", "stres", "gecik", "hata", "yetiş", "cuma", "mesai", "bekle"), ["stressed office", "working late night", "clock time"]),
    (("yapay zeka", "velrix", "otomasyon", "otonom", "algoritma", "sistem"), ["artificial intelligence", "digital network", "futuristic data"]),
    (("hız", "saniye", "anında", "dakika", "otomatik"), ["fast technology", "fiber optic", "data stream"]),
    (("onay", "yönetici", "patron", "ekip", "toplantı", "müdür"), ["business meeting", "executive office", "team discussion"]),
    (("pilot", "test", "demo", "yorum", "başla", "ücretsiz", "iletişim"), ["business handshake", "confident executive", "modern office building"]),
]


@dataclass(slots=True)
class SceneVideoAsset:
    scene_index: int
    clip_path: Path
    source: str
    video_id: str
    query: str


class PexelsVideoEngine:
    def __init__(self, memory: ApexMemory | None = None) -> None:
        self.cfg = load_config()
        self.memory = memory or ApexMemory.load(self.cfg.paths.memory_path)
        self.pexels_key = _env("PEXELS_API_KEY")
        self.pixabay_key = _env("PIXABAY_API_KEY")
        self._session_used: set[str] = set()

    def _used_ids(self) -> set[str]:
        raw = self.memory.data.get("used_stock_video_ids") or []
        return {str(x) for x in raw if str(x).strip()} | self._session_used

    def _remember_id(self, vid: str) -> None:
        if not vid:
            return
        self._session_used.add(vid)
        arr = list(self.memory.data.get("used_stock_video_ids") or [])
        if vid not in arr:
            arr.append(vid)
        self.memory.data["used_stock_video_ids"] = arr[-500:]
        self.memory.save()

    def _queries_for_scene(self, prompt: str, mood: str, scene_index: int) -> list[str]:
        low = (prompt or "").lower()
        queries: list[str] = []

        for keywords, mapped in SEMANTIC_RULES:
            if any(k in low for k in keywords):
                for q in mapped:
                    if q not in queries:
                        queries.append(q)

        # Mood'a gore destekleyici sorgular
        mood_pool = {
            "crisis": ["stressed office", "working late night", "busy desk"],
            "tension": ["financial chart", "business documents", "typing laptop"],
            "solution": ["artificial intelligence", "data analytics", "modern glass office"],
            "cta": ["business handshake", "modern skyline", "confident executive"],
        }
        for q in mood_pool.get(mood, ["data analytics", "modern office"]):
            if q not in queries:
                queries.append(q)

        # Sahne indeksine gore hafif rotasyon (ayni video icinde farkli acilar)
        if len(queries) > 2 and scene_index > 1:
            shift = (scene_index - 1) % min(3, len(queries))
            queries = queries[shift:] + queries[:shift]
        return queries[:6]

    def _score_tags(self, query: str, tags_str: str) -> int:
        q_words = {w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2}
        t_words = {w for w in re.findall(r"[a-z]+", (tags_str or "").lower()) if len(w) > 2}
        return len(q_words & t_words)

    def _search_pexels(self, query: str, used: set[str]) -> tuple[str, str] | None:
        if not self.pexels_key:
            return None
        for page in (1, 2):
            try:
                r = requests.get(
                    "https://api.pexels.com/videos/search",
                    headers={"Authorization": self.pexels_key},
                    params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 15, "page": page},
                    timeout=15,
                )
                if not r.ok:
                    return None
                for v in (r.json().get("videos") or []):
                    vid = f"px_{v.get('id', '')}"
                    if not vid or vid in used:
                        continue
                    best_url, best_score = "", -1
                    for f in (v.get("video_files") or []):
                        w, h = int(f.get("width") or 0), int(f.get("height") or 0)
                        link = str(f.get("link") or "").strip()
                        if not link or h <= w or w < 540:
                            continue
                        score = min(h, 1920)
                        if score > best_score:
                            best_score, best_url = score, link
                    if best_url:
                        return vid, best_url
            except Exception:
                return None
        return None

    def _search_pixabay(self, query: str, used: set[str]) -> tuple[str, str] | None:
        if not self.pixabay_key:
            return None
        for page in (1, 2, 3):
            try:
                r = requests.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": self.pixabay_key, "q": query, "video_type": "film", "per_page": 20, "page": page, "safesearch": "true"},
                    timeout=15,
                )
                if not r.ok:
                    return None
                hits = r.json().get("hits") or []
                if not hits:
                    break
                scored: list[tuple[int, str, str]] = []
                for hit in hits:
                    vid = f"pb_{hit.get('id', '')}"
                    if not vid or vid in used:
                        continue
                    tags_l = str(hit.get("tags") or "").lower()
                    if any(bad in tags_l for bad in ("piggy", "cartoon", "animation", "3d", "illustration", "abstract", "dollar", "bitcoin", "crypto", "happy", "celebrat", "party", "dance", "funny", "meme", "neon", "fractal", "confetti", "emoji")):
                        continue
                    rel = self._score_tags(query, tags_l)
                    vids = hit.get("videos") or {}
                    for tier in ("large", "medium", "small"):
                        item = vids.get(tier) or {}
                        url = str(item.get("url") or "").strip()
                        w = int(item.get("width") or 0)
                        if url and w >= 720:
                            scored.append((rel * 1000 + min(w, 1920), vid, url))
                            break
                if scored:
                    scored.sort(key=lambda x: x[0], reverse=True)
                    return scored[0][1], scored[0][2]
            except Exception:
                return None
        return None

    def _download(self, url: str, dest: Path) -> bool:
        try:
            with requests.get(url, stream=True, timeout=45, headers={"User-Agent": "VelrixCinema/3.2"}) as r:
                if not r.ok:
                    return False
                dest.parent.mkdir(parents=True, exist_ok=True)
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(chunk_size=262144):
                        if chunk:
                            f.write(chunk)
            return dest.exists() and dest.stat().st_size > 20_000
        except Exception:
            return False

    def _grade_clip(self, raw_mp4: Path, out_mp4: Path, seconds: float) -> None:
        _ffmpeg([
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_mp4),
            "-t", f"{seconds:.3f}",
            "-vf", (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                "eq=contrast=1.09:brightness=-0.04:saturation=0.92,"
                "colorbalance=bs=0.04:bm=0.02:rs=-0.02,"
                "vignette=PI/5,format=yuv420p"
            ),
            "-r", "30", "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", "-an",
            str(out_mp4),
        ])

    def _fallback_obsidian_clip(self, out_mp4: Path, seconds: float, mood: str, idx: int) -> None:
        w, h = 1080, 1920
        palettes = {
            "crisis": ("#1B0712", "#050816", "#F43F5E"),
            "tension": ("#120922", "#050816", "#8B5CF6"),
            "solution": ("#061A28", "#050816", "#22D3EE"),
            "cta": ("#0D0A24", "#050816", "#8B5CF6"),
        }
        top_c, bot_c, glow_c = palettes.get(mood, palettes["solution"])
        img = Image.new("RGBA", (w, h), bot_c)
        gl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl)
        cx = int(w * (0.28 if idx % 2 else 0.72))
        gd.ellipse((cx - 420, 320, cx + 420, 1160), fill=glow_c + "55")
        gd.ellipse((w - cx - 320, 980, w - cx + 320, 1620), fill=top_c + "AA")
        img = Image.alpha_composite(img, gl.filter(ImageFilter.GaussianBlur(120))).convert("RGB")
        png = out_mp4.with_suffix(".png")
        img.save(png, format="PNG")
        frames = max(30, int(round(seconds * 30)))
        try:
            _ffmpeg([
                "ffmpeg", "-y", "-loop", "1", "-i", str(png),
                "-vf", f"scale=1200:2134,zoompan=z='min(zoom+0.0006,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,format=yuv420p",
                "-t", f"{seconds:.3f}", "-r", "30", "-c:v", "libx264", "-crf", "19", "-preset", "fast", "-pix_fmt", "yuv420p", "-an",
                str(out_mp4),
            ])
        finally:
            with contextlib.suppress(Exception):
                png.unlink()

    def get_scene_clip(self, scene_index: int, prompt: str, mood: str, seconds: float, work_dir: Path) -> SceneVideoAsset:
        work_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = work_dir / f"bg_{scene_index:02d}.mp4"
        raw_mp4 = work_dir / f"bg_{scene_index:02d}_raw.mp4"
        used = self._used_ids()

        for q in self._queries_for_scene(prompt, mood, scene_index):
            for src_name, finder in (("pexels_video", self._search_pexels), ("pixabay_video", self._search_pixabay)):
                found = finder(q, used)
                if not found:
                    continue
                vid, url = found
                if self._download(url, raw_mp4):
                    try:
                        self._grade_clip(raw_mp4, out_mp4, seconds)
                        self._remember_id(vid)
                        with contextlib.suppress(Exception):
                            raw_mp4.unlink()
                        return SceneVideoAsset(scene_index, out_mp4, src_name, vid, q)
                    except Exception:
                        with contextlib.suppress(Exception):
                            raw_mp4.unlink()

        raise RuntimeError(f"Kalite Kilidi: Sahne {scene_index} icin gercek HD film klibi bulunamadi; bos ekranla yayin engellendi.")