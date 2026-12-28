from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo


def _root_default() -> Path:
    return Path(__file__).resolve().parents[1]


def env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def env_bool(name: str, default: bool = False) -> bool:
    raw = env(name)
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "y", "on"}


def env_int(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        value = int(env(name, str(default)))
    except Exception:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def env_list(name: str, default: Iterable[str]) -> tuple[str, ...]:
    raw = env(name)
    if not raw:
        return tuple(default)
    items = [part.strip() for part in raw.split(",")]
    return tuple(item for item in items if item)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


try:
    TZ_TR = ZoneInfo("Europe/Istanbul")
except Exception:
    TZ_TR = timezone(timedelta(hours=3))


@dataclass(slots=True)
class PathConfig:
    root: Path = field(default_factory=_root_default)
    data_dir: Path = field(init=False)
    output_dir: Path = field(init=False)
    pack_dir: Path = field(init=False)
    temp_dir: Path = field(init=False)
    memory_path: Path = field(init=False)
    fonts_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(env("VELRIX_ROOT", str(self.root))).expanduser().resolve())
        object.__setattr__(self, "data_dir", self.root / "data")
        object.__setattr__(self, "output_dir", self.root / "output")
        object.__setattr__(self, "pack_dir", self.output_dir / "daily_pack")
        object.__setattr__(self, "temp_dir", self.output_dir / "tmp")
        object.__setattr__(self, "memory_path", self.data_dir / "apex_memory.json")
        object.__setattr__(self, "fonts_dir", self.root / "assets" / "fonts")


@dataclass(slots=True)
class BrandConfig:
    brand_name: str = "Velrix AI"
    brand_tagline: str = "Kurumsal süreçleri saniyelere indir."
    brand_url: str = field(default_factory=lambda: env("VELRIX_BRAND_URL", "velrix.ai"))
    brand_handle: str = field(default_factory=lambda: env("VELRIX_HANDLE", "@velrix_ai"))
    cta_keyword: str = field(default_factory=lambda: env("VELRIX_CTA_KEYWORD", "VELRIX"))
    logo_text: str = field(default_factory=lambda: env("VELRIX_LOGO_TEXT", "VELRIX AI"))
    accent_color: str = field(default_factory=lambda: env("VELRIX_ACCENT", "#8B5CF6"))
    accent_color_2: str = field(default_factory=lambda: env("VELRIX_ACCENT_2", "#22D3EE"))
    bg_color: str = field(default_factory=lambda: env("VELRIX_BG", "#050816"))
    text_color: str = field(default_factory=lambda: env("VELRIX_TEXT", "#F8FAFC"))
    muted_color: str = field(default_factory=lambda: env("VELRIX_MUTED", "#CBD5E1"))
    voice_name: str = field(default_factory=lambda: env("VELRIX_TTS_VOICE", "tr-TR-AhmetNeural"))


@dataclass(slots=True)
class RenderConfig:
    video_w: int = 1080
    video_h: int = 1920
    post_w: int = 1080
    post_h: int = 1350
    story_w: int = 1080
    story_h: int = 1920
    video_fps: int = 30
    video_min_seconds: float = 18.0
    video_max_seconds: float = 38.0
    video_quality_crf: int = 19
    video_preset: str = "medium"
    safe_zone_top_video: int = 220
    safe_zone_bottom_video: int = 360
    safe_zone_right_video: int = 140
    safe_zone_top_story: int = 260
    safe_zone_bottom_story: int = 320


@dataclass(slots=True)
class BrainConfig:
    gemini_api_key: str = field(default_factory=lambda: env("GEMINI_API_KEY"))
    use_gemini: bool = field(default_factory=lambda: env_bool("VELRIX_USE_GEMINI", bool(env("GEMINI_API_KEY"))))
    gemini_model: str = field(default_factory=lambda: env("GEMINI_MODEL", "gemini-2.5-flash"))
    recent_context_limit: int = field(default_factory=lambda: env_int("VELRIX_RECENT_CONTEXT_LIMIT", 50, 10, 200))
    publish_slots: tuple[str, ...] = field(default_factory=lambda: env_list("VELRIX_PUBLISH_SLOTS", ("10:00", "14:00", "18:00", "21:00")))


@dataclass(slots=True)
class AppConfig:
    paths: PathConfig
    brand: BrandConfig
    render: RenderConfig
    brain: BrainConfig
    platforms: tuple[str, ...] = ("instagram", "tiktok", "youtube", "linkedin", "x")

    def ensure_dirs(self) -> None:
        ensure_dir(self.paths.data_dir)
        ensure_dir(self.paths.output_dir)
        ensure_dir(self.paths.pack_dir)
        ensure_dir(self.paths.temp_dir)


@lru_cache(maxsize=1)
def load_config() -> AppConfig:
    cfg = AppConfig(
        paths=PathConfig(),
        brand=BrandConfig(),
        render=RenderConfig(),
        brain=BrainConfig(),
    )
    cfg.ensure_dirs()
    return cfg