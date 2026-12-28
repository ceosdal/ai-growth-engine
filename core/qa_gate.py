from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError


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


def _faststart_ok(path: Path) -> bool:
    try:
        head = path.read_bytes()[:2_000_000]
        moov = head.find(b"moov")
        mdat = head.find(b"mdat")
        return moov != -1 and mdat != -1 and moov < mdat
    except Exception:
        return False


def _ffprobe_json(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels",
            "-show_entries", "format=duration,size",
            "-of", "json", str(path),
        ],
        text=True, stderr=subprocess.DEVNULL,
    )
    return json.loads(out)


def _max_volume_db(path: Path) -> float | None:
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        text=True, capture_output=True, check=False,
    )
    for line in (proc.stderr or "").splitlines():
        if "max_volume:" in line:
            try:
                return float(line.split("max_volume:")[-1].split(" dB")[0].strip())
            except Exception:
                return None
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

    def validate_video(self, path: Path, min_seconds: float = 15.0, max_seconds: float = 45.0) -> QualityReport:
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
        if not _faststart_ok(path):
            report.add("warning", "moov_not_faststart")
        max_db = _max_volume_db(path)
        if max_db is not None:
            report.details["max_volume_db"] = max_db
            if max_db < -40.0:
                report.add("warning", f"audio_quiet:{max_db}dB")
        return report

    def validate_bundle(self, bundle: dict[str, Path]) -> dict[str, QualityReport]:
        reports = {
            "video": self.validate_video(bundle["video"]),
            "post": self.validate_image(bundle["post"], (1080, 1350)),
            "story": self.validate_image(bundle["story"], (1080, 1920)),
        }
        for name, rep in reports.items():
            if not rep.ok:
                errs = "; ".join(f"{i.severity}:{i.message}" for i in rep.issues)
                raise QualityGateError(f"{name} QA basarisiz: {errs}")
        return reports