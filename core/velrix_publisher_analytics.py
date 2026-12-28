from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import load_config
from .content_brain import ContentPackage, PlatformCopy, SceneSpec
from .instagram import InstagramPublisher
from .publishers import FacebookPublisher
from .linkedin import LinkedInPublisher
from .memory_store import ApexMemory
from .notifier import TelegramNotifier
from .tiktok import TikTokPublisher
from .velrix_autonomous_suite import build_package
from .x_twitter import XTwitterPublisher
from .youtube import YouTubePublisher


@dataclass(slots=True)
class PackageBundle:
    package: ContentPackage
    root: Path
    video: Path
    post: Path
    story: Path
    signature: str


def _package_from_dict(d: dict[str, Any]) -> ContentPackage:
    scenes = [
        SceneSpec(
            index=int(s.get("index", i + 1)),
            stage=str(s.get("stage", "SAHNE")),
            headline=str(s.get("headline", "")),
            subtext=str(s.get("subtext", "")),
            voiceover=str(s.get("voiceover", "")),
            seconds=float(s.get("seconds", 4.5)),
        )
        for i, s in enumerate(d.get("scenes") or [])
    ]
    pt = {
        k: PlatformCopy(
            title=str(v.get("title", "")),
            caption=str(v.get("caption", "")),
            hashtags=list(v.get("hashtags") or []),
            first_comment=str(v.get("first_comment", "")),
        )
        for k, v in (d.get("platform_texts") or {}).items()
    }
    return ContentPackage(
        package_id=str(d.get("package_id", "")),
        created_at=str(d.get("created_at", "")),
        topic=str(d.get("topic", "")),
        pillar=str(d.get("pillar", "")),
        format=str(d.get("format", "reel")),
        hook=str(d.get("hook", "")),
        problem=str(d.get("problem", "")),
        solution=str(d.get("solution", "")),
        metric=str(d.get("metric", "")),
        roi=str(d.get("roi", "")),
        cta=str(d.get("cta", "")),
        scenes=scenes,
        title=str(d.get("title", "")),
        narration=str(d.get("narration", "")),
        platform_texts=pt,
        hashtags=list(d.get("hashtags") or []),
        metadata=dict(d.get("metadata") or {}),
        file_name=str(d.get("file_name", "")),
    )


def _latest_pack_dir(base: Path) -> Path | None:
    if not base.exists():
        return None
    dirs = [p for p in base.iterdir() if p.is_dir() and (p / "metadata.json").exists()]
    if not dirs:
        return None
    dirs.sort(key=lambda p: (p / "metadata.json").stat().st_mtime, reverse=True)
    return dirs[0]


def _load_bundle(pack_dir: Path) -> PackageBundle:
    meta = json.loads((pack_dir / "metadata.json").read_text(encoding="utf-8"))
    pkg = _package_from_dict(meta)
    sig = str(meta.get("signature") or ApexMemory.load().package_signature(pkg.to_dict()))
    vid = next(pack_dir.glob("REEL_*.mp4"), None)
    post = next(pack_dir.glob("POST_*.png"), None)
    story = next(pack_dir.glob("STORY_*.png"), None)
    if not (vid and post and story):
        raise FileNotFoundError(f"Paket dosyalari eksik: {pack_dir}")
    return PackageBundle(pkg, pack_dir, vid, post, story, sig)


class PublisherHub:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.ig = InstagramPublisher() if (os.getenv("META_ACCESS_TOKEN", "").strip() and os.getenv("IG_BUSINESS_ID", "").strip()) else None
        self.fb = FacebookPublisher() if (os.getenv("FB_PAGE_ID", "").strip() and (os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip() or os.getenv("META_ACCESS_TOKEN", "").strip())) else None
        self.tt = TikTokPublisher() if (os.getenv("TIKTOK_ACCESS_TOKEN", "").strip() or (os.getenv("TIKTOK_CLIENT_KEY", "").strip() and os.getenv("TIKTOK_REFRESH_TOKEN", "").strip())) else None
        self.yt = YouTubePublisher() if (os.getenv("YOUTUBE_CLIENT_ID", "").strip() and os.getenv("YOUTUBE_CLIENT_SECRET", "").strip() and os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()) else None
        self.li = LinkedInPublisher() if (os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip() and os.getenv("LINKEDIN_PERSON_URN", "").strip()) else None
        self.x = XTwitterPublisher() if (os.getenv("X_ACCESS_TOKEN", "").strip() or (os.getenv("X_CLIENT_ID", "").strip() and os.getenv("X_CLIENT_SECRET", "").strip() and os.getenv("X_REFRESH_TOKEN", "").strip())) else None

    def sync_insights(self, memory: ApexMemory) -> None:
        if not self.ig:
            return
        try:
            top = self.ig.fetch_top_media(limit=5)
            if top:
                memory.save_top_insights(top)
                print(f"[Instagram-Analytics] En iyi {len(top)} icerik hafizaya islendi.")
        except Exception as exc:
            print(f"[Instagram-Analytics] Atlandi: {exc}")

    def _run_channel(self, memory: ApexMemory, sig: str, key: str, fn) -> str:
        if memory.is_published(sig, key):
            return f"{key}: ZATEN_YAYINLI"
        try:
            res = fn()
            ext_id, url = res if isinstance(res, tuple) else (str(res), "")
            memory.record_platform_result(sig, key, status="published", external_id=ext_id, url=url)
            out = f"{key}: OK" + (f" ({url})" if url else f" (id={ext_id})")
            print(f"[Orkestrator] {out}")
            return out
        except Exception as exc:
            err = str(exc).replace("\n", " ")[:180]
            memory.record_platform_result(sig, key, status="failed", error=err)
            out = f"{key}: HATA -> {err}"
            print(f"[Orkestrator] {out}")
            return out

    def publish_bundle(self, bundle: PackageBundle) -> list[str]:
        memory = ApexMemory.load(self.cfg.paths.memory_path)
        self.sync_insights(memory)
        p = bundle.package
        sig = bundle.signature
        lines: list[str] = [f"Velrix Bulut Raporu", f"Paket: {p.package_id}", f"Konu: {p.topic}", ""]

        ig_copy = p.platform_texts.get("instagram")
        tt_copy = p.platform_texts.get("tiktok")
        yt_copy = p.platform_texts.get("youtube")
        li_copy = p.platform_texts.get("linkedin")
        x_copy = p.platform_texts.get("x")

        if self.ig and ig_copy:
            lines.append(self._run_channel(memory, sig, "IG-Reel", lambda: self.ig.publish_video(bundle.video, ig_copy.caption, ig_copy.hashtags)))
            lines.append(self._run_channel(memory, sig, "IG-Post", lambda: self.ig.publish_image(bundle.post, ig_copy.caption, ig_copy.hashtags)))
            lines.append(self._run_channel(memory, sig, "IG-Story", lambda: self.ig.publish_story(bundle.story)))
        else:
            lines.append("IG: SECRET_EKSIK")

        if self.fb and ig_copy:
            lines.append(self._run_channel(memory, sig, "FB-Video", lambda: self.fb.publish_video(bundle.video, ig_copy.title, ig_copy.caption, ig_copy.hashtags)))
            lines.append(self._run_channel(memory, sig, "FB-Story", lambda: self.fb.publish_story(getattr(bundle, "story", None) or bundle.post)))
        else:
            lines.append("FB: SECRET_EKSIK")

        if self.tt and tt_copy:
            lines.append(self._run_channel(memory, sig, "TikTok", lambda: self.tt.publish_video(bundle.video, tt_copy.title, tt_copy.caption, tt_copy.hashtags)))
        else:
            lines.append("TikTok: SECRET_EKSIK")

        if self.yt and yt_copy:
            lines.append(self._run_channel(memory, sig, "YouTube", lambda: self.yt.publish_video(bundle.video, yt_copy.title, yt_copy.caption, yt_copy.hashtags)))
        else:
            lines.append("YouTube: SECRET_EKSIK")

        if self.li and li_copy:
            lines.append(self._run_channel(memory, sig, "LinkedIn", lambda: self.li.publish_post(li_copy.caption, li_copy.hashtags, image_path=bundle.post)))
        else:
            lines.append("LinkedIn: SECRET_EKSIK")

        if self.x and x_copy:
            lines.append(self._run_channel(memory, sig, "X", lambda: self.x.publish_text(x_copy.caption, x_copy.hashtags)))
        else:
            lines.append("X: SECRET_EKSIK")

        memory.mark_run(p.package_id)
        TelegramNotifier().send("\n".join(lines))
        return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m core.velrix_publisher_analytics")
    parser.add_argument("--mode", choices=["full", "generate_only", "publish_only", "dry_run"], default="full")
    parser.add_argument("--bundle", default="")
    args = parser.parse_args(argv)

    cfg = load_config()
    try:
        if args.mode == "dry_run":
            res = build_package(dry_run=True)
            print(f"[VelrixAnalytics] DRY-RUN OK: {res['package_id']} -> {res['out_dir']}")
            return 0

        if args.mode in {"full", "generate_only"}:
            res = build_package(dry_run=False)
            pack_dir = Path(res["out_dir"])
            if args.mode == "generate_only":
                print(f"[VelrixAnalytics] GENERATE-ONLY OK: {pack_dir}")
                return 0
        else:
            pack_dir = Path(args.bundle) if args.bundle else _latest_pack_dir(cfg.paths.pack_dir)
            if not pack_dir:
                res = build_package(dry_run=False)
                pack_dir = Path(res["out_dir"])

        bundle = _load_bundle(pack_dir)
        PublisherHub().publish_bundle(bundle)
        return 0
    except Exception as exc:
        print(f"[VelrixAnalytics] KRITIK HATA: {exc}", file=sys.stderr)
        TelegramNotifier().send(f"Velrix Bulut KRITIK HATA:\n{str(exc)[:500]}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())