from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .config import load_config
from .content_brain import ContentBrain
from .media_factory import MediaFactory
from .memory_store import ApexMemory
from .qa_gate import QualityGate, QualityGateError
from .trend_competitor_radar import TrendCompetitorRadar


def _quality_dict(reports: dict[str, Any]) -> dict[str, Any]:
    return {
        k: {"ok": r.ok, "issues": [i.__dict__ for i in r.issues], "details": r.details}
        for k, r in reports.items()
    }


def build_package(*, dry_run: bool = False) -> dict[str, Any]:
    cfg = load_config()
    memory = ApexMemory.load(cfg.paths.memory_path)
    radar_brief = TrendCompetitorRadar(memory).collect()
    print(f"[VelrixRadar] Kaynaklar: {radar_brief.source_notes} | Skor: {radar_brief.radar_score}")

    brain = ContentBrain(memory)
    factory = MediaFactory()
    gate = QualityGate()

    for attempt in range(1, 4):
        package = (
            brain.build_with_gemini(radar_brief=radar_brief)
            if cfg.brain.use_gemini and cfg.brain.gemini_api_key
            else brain.build_package(radar_brief=radar_brief)
        )
        pack_dir = cfg.paths.pack_dir / package.package_id
        pack_dir.mkdir(parents=True, exist_ok=True)
        try:
            bundle = factory.render_package(package, pack_dir)
            quality = gate.validate_bundle(bundle)
            signature = memory.record_generated(package.to_dict())

            ep_num = int((package.metadata or {}).get("episode_number") or 0)
            if ep_num > int(memory.data.get("episode_counter") or 0):
                memory.data["episode_counter"] = ep_num
                memory.save()

            meta_path = bundle["metadata"]
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["signature"] = signature
            meta["quality"] = _quality_dict(quality)
            meta["dry_run"] = dry_run
            meta["attempt"] = attempt
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

            memory.mark_run(package.package_id)
            factory.cleanup_temp(pack_dir)
            return {
                "package_id": package.package_id,
                "signature": signature,
                "topic": package.topic,
                "out_dir": str(pack_dir),
                "bundle": {k: str(v) for k, v in bundle.items()},
                "quality": _quality_dict(quality),
            }
        except QualityGateError as exc:
            memory.record_note(f"qa_retry_{attempt}:{package.package_id}:{exc}")
            factory.cleanup_temp(pack_dir)
            if attempt >= 3:
                raise
        except Exception:
            factory.cleanup_temp(pack_dir)
            raise
    raise RuntimeError("Paket uretimi tamamlanamadi.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m core.velrix_autonomous_suite")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        res = build_package(dry_run=args.dry_run)
    except QualityGateError as exc:
        print(f"[VelrixSuite] QUALITY_GATE_ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[VelrixSuite] ERROR: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"[VelrixSuite] HAZIR: {res['package_id']} | {res['topic']}")
        print(f"[VelrixSuite] KLASOR: {res['out_dir']}")
        for k, v in res["quality"].items():
            print(f"[VelrixSuite] QA {k}: {'OK' if v['ok'] else 'HATA'} {v['details']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())