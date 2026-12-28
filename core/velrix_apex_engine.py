from __future__ import annotations

import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

VAULT_DIR = Path("flow_vault")
MUSIC_DIR = VAULT_DIR / "music"
MEMORY_FILE = Path("data/apex_memory.json")
OUT_DIR = Path("output/apex_ready")
STAGES = ["01_kriz", "02_kaos", "03_velrix", "04_final"]
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
SR = 48000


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


def _load_memory() -> dict[str, Any]:
    if MEMORY_FILE.exists():
        try:
            return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"episode": 0, "used_combos": [], "used_titles": [], "trend_history": []}


def _save_memory(mem: dict[str, Any]) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_live_trends() -> list[str]:
    """Canli Turkiye gundem ve teknoloji/is dunyasi basliklarini ceker."""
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
                for item in root.findall(".//item/title")[:6]:
                    if item.text:
                        clean = re.sub(r"\s*-\s*[^-]+$", "", item.text).strip()
                        if clean and clean not in titles:
                            titles.append(clean)
        except Exception:
            continue
    return titles[:8]


def _pick_unique_clips(used_combos: list[str]) -> list[tuple[str, Path]]:
    pools: dict[str, list[Path]] = {}
    for st in STAGES:
        folder = VAULT_DIR / st
        clips = sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS]) if folder.exists() else []
        if not clips:
            raise RuntimeError(f"flow_vault/{st} klasoru bos! En az 1 .mp4 gerekli.")
        pools[st] = clips

    for _ in range(24):
        picked = [(st, random.choice(pools[st])) for st in STAGES]
        sig = "|".join(p.name for _, p in picked)
        if sig not in used_combos[-24:]:
            return picked
    return [(st, random.choice(pools[st])) for st in STAGES]


def _pick_music() -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    tracks = sorted([p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS])
    return random.choice(tracks) if tracks else None


def _generate_episode_script(ep_num: int, trends: list[str], used_titles: list[str]) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        prompt = f"""
Turkiye TikTok/Reels/Shorts kesfetini patlatacak 'MESAI SAVASLARI' dizisi Bolum {ep_num} senaryosu yaz.
Canli gundem ilhami: {trends[:4]}
Daha once kullanilan basliklar (BUNLARI TEKRAR ETME): {used_titles[-10:]}

Kurallar:
- Ilk 0.4 saniyede izleyiciyi kilitleyen gercek bir Turk ofis/fabrika krizi olsun.
- Reklam dili KESINLIKLE YASAK. Dogal, samimi, hafif kara mizah dili kullan.
- 4 kisa sahne, her biri 6-9 kelime (toplam ~11 saniye):
  1) PATRON: Imkansiz acil is
  2) CAN: Yorgun/komik ic ses
  3) CAN: Gizlice Velrix AI ile 8 saniyede cozmesi
  4) PATRON: Sok ve erken cikis

Sadece JSON don:
{{
  "title": "Kisa merak basligi",
  "caption": "2 satirlik dogal Reels/TikTok aciklamasi + hashtagler",
  "first_comment": "Arkadas etiketleten soru + Demo icin VELRIX yazin",
  "acts": [
    {{"speaker": "PATRON", "text": "..."}},
    {{"speaker": "CAN", "text": "..."}},
    {{"speaker": "CAN", "text": "..."}},
    {{"speaker": "PATRON", "text": "..."}}
  ]
}}
"""
        try:
            resp = requests.post(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.95},
                },
                timeout=25,
            )
            if resp.status_code == 200:
                parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                if parsed.get("acts") and len(parsed["acts"]) == 4:
                    return parsed
        except Exception:
            pass

    bank = [
        {
            "title": "Cuma 17:55'te Gelen 14 Tedarikci PDF'i",
            "caption": "Cuma 17:55'te gelen o acil is... 😅 Sizin ofiste de boyle mi?\n#mesaisavaslari #ofishayati #yapayzeka #velrixai #reels",
            "first_comment": "Cuma 17:55'te sana bunu atan mudurunu/arkadasini etiketle 😅 Kurumsal demo icin 'VELRIX' yazin.",
            "acts": [
                {"speaker": "PATRON", "text": "On dört tedarikçi teklifini on dakikaya kıyasla, yoksa çıkış yok!"},
                {"speaker": "CAN", "text": "Dört saatlik Excel işi bu, çayım bile soğudu..."},
                {"speaker": "CAN", "text": "Sakin ol, Velrix AI'a attım. Sekiz saniyede en kârlısı hazır."},
                {"speaker": "PATRON", "text": "Sekiz saniye mi? Çayını tazele, erken çıkıyorsun!"},
            ],
        },
        {
            "title": "WhatsApp'ta Kaybolan Acil Fabrika Onayi",
            "caption": "63 gunaydin mesaji arasinda kaybolan o kritik onay... 🚨\n#fabrika #muhendis #ofiskomedi #yapayzeka #velrixai",
            "first_comment": "Sizin sirket WhatsApp grubu da boyle mi? 😅 Demo icin 'VELRIX' yazin.",
            "acts": [
                {"speaker": "PATRON", "text": "Üretim bir saattir duruyor! Onay mesajımı görmedin mi sen?"},
                {"speaker": "CAN", "text": "Gruba altmış üç günaydın çiçeği atmışlar, onay arada kaybolmuş..."},
                {"speaker": "CAN", "text": "Velrix AI yetki zincirini sekiz saniyede onayladı, hat çalışıyor."},
                {"speaker": "PATRON", "text": "Vay be! WhatsApp grubunu hemen sessize alıyorum."},
            ],
        },
        {
            "title": "Toplantiya 5 Dakika Kala Kaybolan Sozlesme",
            "caption": "Eski calisanin bilgisayarinda 400 klasor arayanlar burada mi? 😅\n#kurumsalhayat #plaza #yapayzeka #velrixai #shorts",
            "first_comment": "Dosya ararken omrunuzden kac saat gitti? 😅 Demo icin 'VELRIX' yazin.",
            "acts": [
                {"speaker": "PATRON", "text": "Toplantıya beş dakika var, geçen yılın sözleşmesi nerede?"},
                {"speaker": "CAN", "text": "Eski mühendis işten ayrılmış, dört yüz klasörün hangisinde bu?"},
                {"speaker": "CAN", "text": "Velrix AI tüm arşivi iki saniyede taradı, madde madde ekranda."},
                {"speaker": "PATRON", "text": "İki saniyede mi buldun? Bu sistemi tüm şirkete kuruyoruz."},
            ],
        },
    ]
    return bank[(ep_num - 1) % len(bank)]


async def _synth_clean_voice(text: str, speaker: str, out_mp3: Path) -> list[dict[str, Any]]:
    """Sifir pitch bozmasi, dogal hizda temiz Turkce ses ve kelime zamanlamasi."""
    import edge_tts
    # Pitch degistirmeden dogal sesler: Patron -> Ahmet, Can -> Emel veya Ahmet (farkli tempo)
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


def _fmt_ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _build_ass_subtitles(all_words: list[dict[str, Any]], out_ass: Path) -> Path:
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: ApexPop,Arial,74,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,4,2,70,70,380,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for ci in range(0, len(all_words), 3):
        grp = all_words[ci:ci + 3]
        for wi, w_obj in enumerate(grp):
            t0 = w_obj["start"]
            t1 = grp[wi + 1]["start"] if wi + 1 < len(grp) else w_obj["end"] + 0.08
            stage = w_obj.get("stage", "")
            hi_col = r"\c&H00FC84C0&" if stage == "03_velrix" else r"\c&H0047E0FD&"
            parts = []
            for j, gw in enumerate(grp):
                txt = gw["word"].upper()
                if j == wi:
                    parts.append("{" + hi_col + r"\fscx112\fscy112\t(0,85,\fscx100\fscy100)}" + txt + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parts.append(txt)
            lines.append(f"Dialogue: 0,{_fmt_ass_time(t0)},{_fmt_ass_time(max(t0 + 0.08, t1))},ApexPop,,0,0,0,,{' '.join(parts)}")
    out_ass.write_text("\n".join(lines), encoding="utf-8")
    return out_ass


def run_apex_episode() -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")

    mem = _load_memory()
    ep_num = int(mem.get("episode", 0)) + 1
    trends = fetch_live_trends()
    picked = _pick_unique_clips(mem.get("used_combos") or [])
    script = _generate_episode_script(ep_num, trends, mem.get("used_titles") or [])
    acts = script["acts"]

    with tempfile.TemporaryDirectory(prefix="velrix_apex_") as td:
        tmp = Path(td)
        norm_clips: list[Path] = []
        vo_tracks: list[tuple[Path, float]] = []
        timeline_words: list[dict[str, Any]] = []
        cursor = 0.0

        for idx, ((stage, clip_path), act) in enumerate(zip(picked, acts)):
            raw_mp3 = tmp / f"vo_{idx}.mp3"
            clean_wav = tmp / f"vo_{idx}.wav"
            words = asyncio.run(_synth_clean_voice(act["text"], act["speaker"], raw_mp3))

            subprocess.run([
                "ffmpeg", "-y", "-i", str(raw_mp3),
                "-af", (
                    "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-40dB,"
                    "areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB,areverse,"
                    "highpass=f=80,equalizer=f=200:t=q:w=1.2:g=2.0"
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
            # Ilk 0.4 sn kanca zoom + temiz sinema rengi (sert kesme, sifir yapay gecis)
            vf = (
                "scale=1134:2016:force_original_aspect_ratio=increase,"
                "crop=1080:1920:'(iw-ow)/2':'(ih-oh)/2',fps=30,"
                "eq=contrast=1.08:saturation=1.06,vignette=PI/5,format=yuv420p"
            )
            if _has_audio(clip_path):
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-t", f"{clip_dur:.2f}", "-vf", vf,
                    "-af", f"aresample={SR},volume=0.55", "-ac", "2", "-ar", str(SR),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-ss", f"{trim_start:.2f}", "-i", str(clip_path),
                    "-f", "lavfi", "-t", f"{clip_dur:.2f}", "-i", f"anullsrc=r={SR}:cl=stereo",
                    "-t", f"{clip_dur:.2f}", "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-c:a", "aac", "-b:a", "192k", str(nc),
                ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            norm_clips.append(nc)
            vo_tracks.append((clean_wav, cursor + 0.03))

            for w in words:
                timeline_words.append({
                    "word": w["word"],
                    "start": cursor + 0.03 + w["start"],
                    "end": min(cursor + clip_dur - 0.02, cursor + 0.03 + w["end"]),
                    "stage": stage,
                })
            cursor += clip_dur

        total_dur = cursor
        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips) + "\n", encoding="utf-8")
        stitched = tmp / "stitched.mp4"
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(stitched)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        # Ana diyalog kanali
        v_in, v_flt, v_lbl = [], [], []
        for i, (vw, off) in enumerate(vo_tracks):
            ms = max(0, int(round(off * 1000)))
            v_in.extend(["-i", str(vw)])
            v_flt.append(f"[{i}:a]adelay={ms}|{ms},apad=whole_dur={total_dur:.3f}[v{i}]")
            v_lbl.append(f"[v{i}]")
        vo_master = tmp / "vo_master.wav"
        subprocess.run([
            "ffmpeg", "-y", *v_in,
            "-filter_complex", ";".join(v_flt) + f";{''.join(v_lbl)}amix=inputs={len(v_lbl)}:duration=first:normalize=0,atrim=0:{total_dur:.3f}[vo]",
            "-map", "[vo]", "-ar", str(SR), "-ac", "2", str(vo_master),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        # Broadcast ses miksi (-14 LUFS + varsa gercek .mp3 muzikle sidechain ducking)
        mus = _pick_music()
        final_wav = tmp / "final_audio.wav"
        if mus:
            subprocess.run([
                "ffmpeg", "-y", "-i", str(stitched), "-i", str(vo_master), "-stream_loop", "-1", "-i", str(mus),
                "-filter_complex", (
                    f"[0:a]atrim=0:{total_dur:.3f},volume=0.45[nat];"
                    f"[1:a]asplit=2[vo_m][vo_sc];"
                    f"[2:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume=0.35,"
                    f"afade=t=in:st=0:d=0.2,afade=t=out:st={max(0.3, total_dur - 0.5):.3f}:d=0.5[mus_raw];"
                    f"[mus_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=220[mus_duck];"
                    f"[vo_m]volume=1.30[vo_out];"
                    f"[nat][mus_duck][vo_out]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[aout]"
                ),
                "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(final_wav),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-i", str(stitched), "-i", str(vo_master),
                "-filter_complex", (
                    f"[0:a]atrim=0:{total_dur:.3f},volume=0.55[nat];"
                    f"[1:a]volume=1.30[vo_out];"
                    f"[nat][vo_out]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[aout]"
                ),
                "-map", "[aout]", "-ar", str(SR), "-ac", "2", str(final_wav),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        ass_file = _build_ass_subtitles(timeline_words, tmp / "apex_subs.ass")
        # Windows FFmpeg ass filtresi icin yol kacisi
        ass_escaped = ass_file.as_posix().replace(":", r"\:")

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_mp4 = OUT_DIR / f"Velrix_Apex_Bolum_{ep_num:03d}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-i", str(stitched), "-i", str(final_wav),
            "-vf", f"ass='{ass_escaped}'",
            "-map", "0:v:0", "-map", "1:a:0",
            "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    # Hafizayi guncelle ve sosyal medya paketini kaydet
    mem["episode"] = ep_num
    mem["used_combos"] = (mem.get("used_combos") or [])[-40:] + ["|".join(p.name for _, p in picked)]
    mem["used_titles"] = (mem.get("used_titles") or [])[-40:] + [script["title"]]
    mem["trend_history"] = trends[:5]
    mem["last_run"] = datetime.now().isoformat(timespec="seconds")
    _save_memory(mem)

    pkg_txt = OUT_DIR / f"Velrix_Apex_Bolum_{ep_num:03d}_Paylasim.txt"
    pkg_txt.write_text(
        f"BASLIK: {script['title']}\n\nACIKLAMA:\n{script.get('caption', '')}\n\nILK YORUM (SABITLE):\n{script.get('first_comment', '')}\n",
        encoding="utf-8",
    )
    print(f"[ApexEngine] HAZIR | Bolum {ep_num} | {out_mp4.resolve()}")
    print(f"[ApexEngine] Paylasim Metni: {pkg_txt.resolve()}")
    return out_mp4


if __name__ == "__main__":
    vid = run_apex_episode()