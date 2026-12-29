from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat, UnidentifiedImageError

_BANNED_TERMS = {
    "mesai savaşları",
    "mesai savaslari",
    "kenan",
    "selin",
    "fatura nerede",
    "şaka",
    "saka",
    "espri",
    "mizah",
    "ironi",
    "skeç",
    "skec",
    "sokak ağzı",
    "sokak agzi",
    "bağır",
    "bagir",
}


@dataclass(slots=True)
class QualityIssue:
    severity: str
    message: str


@dataclass(slots=True)
class QualityReport:
    path: Path
    asset_type: str
    ok: bool
    issues: list[QualityIssue] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def add(self, severity: str, message: str) -> None:
        self.issues.append(QualityIssue(severity=severity, message=message))
        if severity == "error":
            self.ok = False


class QualityGateError(RuntimeError):
    pass


def _ffprobe_json(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels",
            "-show_entries",
            "format=duration,size",
            "-of",
            "json",
            str(path),
        ],
        text=True,
        stderr=subprocess.DEVNULL,
    )
    return json.loads(out)


def _sample_frame_mean(path: Path, offset: float) -> float | None:
    tmp = path.with_suffix(f".{int(offset * 1000)}.png")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{offset:.3f}", "-i", str(path), "-vframes", "1", str(tmp)],
            capture_output=True,
            text=True,
            check=True,
        )
        with Image.open(tmp) as img:
            stat = ImageStat.Stat(img.convert("L"))
            return float(stat.mean[0])
    except Exception:
        return None
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass


def _contains_banned_text(text: str) -> str | None:
    hay = re.sub(r"\s+", " ", (text or "").lower())
    for term in _BANNED_TERMS:
        if term in hay:
            return term
    return None


class QualityGate:
    def validate_image(self, path: Path, expected: tuple[int, int]) -> QualityReport:
        report = QualityReport(path=path, asset_type="image", ok=True)
        if not path.exists():
            report.add("error", "file_missing")
            return report
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img2:
                report.details["size"] = img2.size
                if img2.size != expected:
                    report.add("error", f"unexpected_size:{img2.size}")
        except (UnidentifiedImageError, Exception) as exc:
            report.add("error", f"image_error:{exc}")
        return report

    def validate_video(self, path: Path, min_seconds: float = 18.0, max_seconds: float = 45.0) -> QualityReport:
        report = QualityReport(path=path, asset_type="video", ok=True)
        if not path.exists():
            report.add("error", "file_missing")
            return report
        try:
            probe = _ffprobe_json(path)
        except Exception as exc:
            report.add("error", f"ffprobe_failed:{exc}")
            return report

        streams = probe.get("streams") or []
        vs = next((s for s in streams if s.get("codec_type") == "video"), None)
        aus = next((s for s in streams if s.get("codec_type") == "audio"), None)
        dur = float((probe.get("format") or {}).get("duration") or 0.0)
        report.details["duration"] = round(dur, 2)
        if dur < min_seconds or dur > max_seconds:
            report.add("error", f"duration_out_of_range:{dur:.2f}")
        if not vs:
            report.add("error", "missing_video_stream")
        else:
            if (int(vs.get("width") or 0), int(vs.get("height") or 0)) != (1080, 1920):
                report.add("error", "unexpected_resolution")
            if vs.get("codec_name") != "h264":
                report.add("error", f"unexpected_codec:{vs.get('codec_name')}")
            if vs.get("pix_fmt") != "yuv420p":
                report.add("error", f"unexpected_pix_fmt:{vs.get('pix_fmt')}")
        if not aus or aus.get("codec_name") != "aac":
            report.add("error", "invalid_or_missing_audio")
        first_mean = _sample_frame_mean(path, 0.25)
        last_mean = _sample_frame_mean(path, max(0.25, dur - 0.35)) if dur else None
        if first_mean is not None:
            report.details["first_frame_mean"] = first_mean
            if first_mean < 5:
                report.add("error", "black_first_frame")
        if last_mean is not None:
            report.details["last_frame_mean"] = last_mean
            if last_mean < 5:
                report.add("error", "black_last_frame")
        return report

    def _validate_text(self, text: str, label: str, report: QualityReport) -> None:
        term = _contains_banned_text(text)
        if term:
            report.add("error", f"banned_term:{label}:{term}")

    def validate_bundle(
        self,
        bundle: dict[str, Path],
        *,
        package: Any | None = None,
        memory: Any | None = None,
    ) -> dict[str, QualityReport]:
        reports = {
            "video": self.validate_video(bundle["video"]),
            "post": self.validate_image(bundle["post"], (1080, 1350)),
            "story": self.validate_image(bundle["story"], (1080, 1920)),
        }
        if package is not None:
            for field_name in ("topic", "pillar", "format", "hook", "problem", "solution", "metric", "roi", "cta", "title", "narration"):
                self._validate_text(str(getattr(package, field_name, "") or ""), field_name, reports["video"])
            for scene in getattr(package, "scenes", []) or []:
                for field_name in ("headline", "subtext", "voiceover", "kpi_badge", "notification_toast"):
                    self._validate_text(str(getattr(scene, field_name, "") or ""), f"scene.{field_name}", reports["video"])
        if memory is not None and package is not None:
            sig = getattr(memory, "package_signature", lambda x: "")(
                package.to_dict() if hasattr(package, "to_dict") else {}
            )
            blacklist = getattr(memory, "topic_blacklist", lambda limit=50: set())(50)
            if str(getattr(package, "topic", "")).strip().lower() in blacklist:
                reports["video"].add("error", "duplicate_topic")
            if str(getattr(package, "hook", "")).strip().lower() in blacklist:
                reports["video"].add("error", "duplicate_hook")
            published_map = getattr(memory, "data", {}).get("published_map", {}) if hasattr(memory, "data") else {}
            if sig and sig in published_map:
                reports["video"].add("error", "duplicate_signature")
            used_videos = set(getattr(memory, "data", {}).get("used_stock_video_ids", []) or []) if hasattr(memory, "data") else set()
            video_sources = []
            try:
                meta_path = bundle.get("metadata")
                if meta_path and Path(meta_path).exists():
                    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
                    video_sources = list(meta.get("video_sources") or [])
            except Exception:
                video_sources = []
            for src in video_sources:
                if src in used_videos:
                    reports["video"].add("error", f"duplicate_video_source:{src}")
        for name, rep in reports.items():
            if not rep.ok:
                errs = "; ".join(f"{i.severity}:{i.message}" for i in rep.issues)
                raise QualityGateError(f"{name} QA basarisiz: {errs}")
        return reports
