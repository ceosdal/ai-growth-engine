from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
from datetime import datetime
from pathlib import Path

from core.analytics_optimizer import (
    TZ_TR,
    build_learning_context,
    choose_optimal_slot,
    choose_strategy,
    get_conn,
    get_duration_bucket,
    get_recent_topics,
    init_db,
    record_metric,
)
from core.brain import generate_b2b_video_package, generate_linkedin_post
from core.carousel_engine import render_carousel
from core.inbox_publisher import scan_and_report_inbox, mark_as_published, can_publish_now, build_platform_caption
from core.comment_responder import process_comments, send_telegram_alert
from core.publishers import get_enabled_publishers
from core.status_dashboard import write_status_dashboard
from core.trend_analyzer import fetch_rss_signals, get_viral_benchmark_summary, refresh_youtube_benchmarks
from core.video_engine import build_video
from core.weekly_digest import schedule_weekly_digest_if_due, send_weekly_telegram_summary_if_due

DAILY_VIDEO_TARGET = 4
DAILY_LINKEDIN_TARGET = 1
VIDEO_PLATFORM_ORDER = ["instagram", "youtube", "facebook"]
BANNED_PHRASES = [
    "devrim niteliğinde",
    "inanılmaz",
    "çığır açan",
    "görünmeyen maliyet",
    "gizli maliyet",
    "yapay zeka çağı",
    "mühendisler gününü",
]


def load_brand() -> dict:
    return json.loads(Path("brand_memory.json").read_text(encoding="utf-8"))


def _ensure_dirs() -> None:
    Path("cikti").mkdir(exist_ok=True)
    Path("data").mkdir(exist_ok=True)


def _shorten_words(text: str, max_words: int) -> str:
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    return " ".join(words[:max_words]).strip()


def _contains_banned(text: str) -> bool:
    low = (text or "").lower()
    return any(p in low for p in BANNED_PHRASES)


def _hook_bank(formula: str, topic: str) -> tuple[str, str, str]:
    topic_short = _shorten_words(topic or "operasyon kaybı", 8)
    bank = {
        "pattern_interrupt": ("Excel yine işi bozdu", "İnsan eliyle uzayan süreç", "Bugün bunu kırıyoruz."),
        "cost_comparison": ("1 onay = 17 dakika", "Manuel akış çok pahalı", "Dakikalar birikiyor."),
        "before_after": ("Önce kaos, sonra akış", "Eski hal yoruyor", "Yeni akış rahatlatır."),
        "myth_breaker": ("Daha çok eleman çözüm değil", "Sorun kapasite değil", "Sorun akış."),
        "diagnostic_question": ("Sizde de WhatsApp'ta mı?", "Karar dağınık ilerliyor", "Bunu tek yerde toplayın."),
        "contrarian_take": ("Toplantı değil, süreç çözülür", "Asıl darboğaz başka yerde", "Orayı keselim."),
        "curiosity_gap": ("Kimsenin fark etmediği kayıp", topic_short, "Bugün görünür oluyor."),
    }
    return bank.get(formula, (topic_short, "Günlük operasyon kaosu", "Bunu netleştirelim."))


def _sanitize_scene(scene: dict, *, is_hook: bool, is_final: bool, cta_kw: str, formula: str, topic: str) -> dict:
    safe = dict(scene or {})
    safe.setdefault("badge", "VELRIX AI")
    safe.setdefault("headline", "")
    safe.setdefault("subtext", "")
    safe.setdefault("voiceover", "")
    safe.setdefault("metric", "")
    safe.setdefault("cta_keyword", cta_kw)

    if is_hook:
        headline, subtext, voiceover = _hook_bank(formula, topic)
        safe["headline"] = headline
        safe["subtext"] = subtext
        safe["voiceover"] = voiceover
        safe["metric"] = safe.get("metric") or "DURAKLAT"
    elif is_final:
        safe["badge"] = "SON ADIM"
        safe["headline"] = f"Yoruma {cta_kw} yaz"
        safe["subtext"] = "1 dakikalık süreç analizi al"
        safe["voiceover"] = f"Yoruma {cta_kw} yaz, birlikte bakalım."
        safe["metric"] = ""
    else:
        safe["headline"] = _shorten_words(safe.get("headline") or topic, 8)
        safe["subtext"] = _shorten_words(safe.get("subtext") or safe.get("voiceover") or "", 12)
        safe["voiceover"] = _shorten_words(safe.get("voiceover") or safe["subtext"] or "", 12)
        safe["metric"] = _shorten_words(safe.get("metric") or "", 4)

    if _contains_banned(safe["headline"]):
        safe["headline"] = _shorten_words(topic, 7) or "Operasyon kaybı"
    if _contains_banned(safe["subtext"]):
        safe["subtext"] = "Süreç daha hızlı ilerleyebilir."
    if _contains_banned(safe["voiceover"]):
        safe["voiceover"] = "Bunu birlikte netleştirelim."
    return safe


def _refine_video_package(pkg: dict, brand: dict, platform: str, strategy: dict) -> dict:
    refined = dict(pkg)
    cta_kw = (brand.get("cta_policy") or {}).get("keyword") or "ANALİZ"
    topic = refined.get("topic") or strategy.get("pillar") or brand.get("brand_name", "Velrix AI")
    formula = strategy.get("hook_formula", "pattern_interrupt")

    scenes = refined.get("scenes") or []
    if isinstance(scenes, list) and scenes:
        cleaned = []
        for idx, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                scene = {"headline": str(scene)}
            cleaned.append(
                _sanitize_scene(
                    scene,
                    is_hook=idx == 0,
                    is_final=idx == len(scenes) - 1,
                    cta_kw=cta_kw,
                    formula=formula,
                    topic=topic,
                )
            )
        refined["scenes"] = cleaned

    title = _shorten_words(refined.get("title") or topic, 10)
    if _contains_banned(title):
        title = _shorten_words(topic, 10)
    refined["title"] = title[:88]

    caption_lines = []
    caption_lines.append(_shorten_words(refined.get("caption") or "", 18))
    if not caption_lines[0]:
        caption_lines[0] = _shorten_words(topic, 16)
    caption_lines.append(f"Yoruma {cta_kw} yaz.")
    contact_url = (brand.get("cta_policy") or {}).get("contact_url", "").strip()
    if contact_url:
        caption_lines.append(contact_url)
    refined["caption"] = "\n".join(line for line in caption_lines if line)

    hashtags = []
    for h in refined.get("hashtags") or []:
        tag = str(h).strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag.lstrip('#')}"
        if tag not in hashtags:
            hashtags.append(tag)
    if len(hashtags) < 4:
        hashtags.extend(["#VelrixAI", "#Sanayi", "#Otomasyon", "#Verimlilik"])
    refined["hashtags"] = hashtags[:5]

    refined["hook_type"] = refined.get("hook_type") or strategy.get("hook_formula") or "mimari"
    refined["content_pillar"] = strategy.get("pillar") or refined.get("content_pillar") or "Operasyonel süreç otomasyonu"
    refined["topic"] = topic

    return refined


def _refine_linkedin_post(pkg: dict, brand: dict, strategy: dict) -> dict:
    refined = dict(pkg)
    cta_kw = (brand.get("cta_policy") or {}).get("keyword") or "ANALİZ"
    text = refined.get("text") or refined.get("caption") or ""
    text = text.replace("görünmeyen maliyet", "operasyon kaybı")
    text = _shorten_words(text, 180)
    if cta_kw.lower() not in text.lower():
        text = f"{text}\n\nYoruma {cta_kw} yaz."
    refined["text"] = text
    refined["topic"] = _shorten_words(refined.get("topic") or strategy.get("pillar") or "Operasyon konusu", 10)
    hashtags = []
    for h in refined.get("hashtags") or []:
        tag = str(h).strip()
        if tag and not tag.startswith("#"):
            tag = f"#{tag.lstrip('#')}"
        if tag and tag not in hashtags:
            hashtags.append(tag)
    refined["hashtags"] = hashtags[:4] or ["#VelrixAI", "#Sanayi", "#Otomasyon"]
    return refined


def _already_scheduled_today(platform: str) -> int:
    today_prefix = datetime.now(TZ_TR).strftime("%Y-%m-%d")
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM posts
            WHERE platform = ? AND scheduled_at LIKE ? AND status NOT IN ('failed', 'expired', 'dry_run')
            """,
            (platform, f"{today_prefix}%"),
        ).fetchone()
    return int(row["cnt"] or 0)


def _insert_post(platform: str, content_format: str, pkg: dict, strategy: dict, scheduled_at: str, publish_hour_tr: int) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO posts
            (platform, content_format, hook_type, topic, caption, hashtags, cta_keyword,
             scheduled_at, publish_hour_tr, status, payload_json,
             duration_sec, duration_bucket, visual_theme, hook_formula, content_pillar)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?)
            """,
            (
                platform,
                content_format,
                pkg.get("hook_type", "mimari"),
                pkg.get("topic", strategy.get("pillar", "Operasyonel süreç otomasyonu")),
                pkg.get("caption", pkg.get("text", "")),
                json.dumps(pkg.get("hashtags", []), ensure_ascii=False),
                (pkg.get("cta_keyword") or "ANALİZ"),
                scheduled_at,
                publish_hour_tr,
                json.dumps(pkg, ensure_ascii=False),
                strategy.get("target_duration_sec") if content_format == "short_video" else None,
                strategy.get("duration_bucket") if content_format == "short_video" else None,
                strategy.get("visual_theme"),
                strategy.get("hook_formula"),
                strategy.get("pillar"),
            ),
        )


def plan_daily_posts(brand: dict, publishers: dict, max_new_per_tick: int = 20) -> int:
    schedule_cfg = brand.get("posting_schedule", {})
    candidate_hours = schedule_cfg.get("candidate_hours_tr", [8, 11, 13, 17, 19, 21])
    created = 0
    used_hours: set[int] = set()

    refresh_youtube_benchmarks(brand)
    bench = get_viral_benchmark_summary()
    signals = fetch_rss_signals(brand) or brand.get("content_pillars", [])
    avoid = get_recent_topics(20)

    video_platforms = [p for p in VIDEO_PLATFORM_ORDER if p in publishers]
    if video_platforms:
        for slot in range(DAILY_VIDEO_TARGET):
            if created >= max_new_per_tick:
                break
            platform = video_platforms[slot % len(video_platforms)]
            if _already_scheduled_today(platform) >= 1 and len(video_platforms) >= DAILY_VIDEO_TARGET:
                continue

            learnings = build_learning_context(platform)
            strategy = choose_strategy(brand, platform, bench)
            pkg = generate_b2b_video_package(
                brand_memory=brand,
                learning_context=learnings,
                market_signals=signals,
                platform=platform,
                avoid_topics=avoid,
                strategy=strategy,
                viral_hooks=bench.get("top_viral_titles", []),
            )
            pkg = _refine_video_package(pkg, brand, platform, strategy)
            sched_dt, hour_tr = choose_optimal_slot(
                platform=platform,
                candidate_hours=candidate_hours,
                day_offset=0,
                exclude_hours=used_hours,
            )
            used_hours.add(hour_tr)
            _insert_post(platform, "short_video", pkg, strategy, sched_dt.isoformat(), hour_tr)
            created += 1
            print(f"[Plan] {platform} -> {sched_dt.strftime('%Y-%m-%d %H:%M')} TR | {pkg.get('title')}")

    if "linkedin" in publishers and created < max_new_per_tick and _already_scheduled_today("linkedin") < DAILY_LINKEDIN_TARGET:
        learnings = build_learning_context("linkedin")
        strategy = choose_strategy(brand, "linkedin", bench)
        pkg = generate_linkedin_post(
            brand_memory=brand,
            learning_context=learnings,
            market_signals=signals,
            avoid_topics=avoid,
            pillar=strategy.get("pillar"),
        )
        pkg = _refine_linkedin_post(pkg, brand, strategy)
        sched_dt, hour_tr = choose_optimal_slot(
            platform="linkedin",
            candidate_hours=candidate_hours,
            day_offset=0,
        )
        _insert_post("linkedin", "text_post", pkg, strategy, sched_dt.isoformat(), hour_tr)
        created += 1
        print(f"[Plan] linkedin -> {sched_dt.strftime('%Y-%m-%d %H:%M')} TR | {pkg.get('topic')}")

    return created


DISABLED_PLATFORMS = {x.strip().lower() for x in os.getenv("DISABLED_PLATFORMS", "").split(",") if x.strip()}


def _render_linkedin_document(pub, brand: dict, row: dict, text: str, hashtags: list[str], work_dir: Path) -> str:
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    slides = [
        {
            "badge": "VELRIX AI ANALİZ",
            "headline": row["topic"][:60],
            "body": raw_lines[0][:180] if raw_lines else "Operasyonel süreçlerde zaman kaybını durdurun.",
            "footer": "Kaydır →",
        },
        {
            "badge": "GERÇEK DURUM",
            "headline": "Süreçte nerede tıkanıyor?",
            "body": " ".join(raw_lines[1:3])[:220] if len(raw_lines) > 1 else text[:200],
            "footer": "Kaydır →",
        },
        {
            "badge": "ÇÖZÜM",
            "headline": "Tek merkezde izlenebilir akış",
            "body": " ".join(raw_lines[3:5])[:220] if len(raw_lines) > 3 else "Onay, takip ve raporlama tek merkezde otomatik çalışır.",
            "footer": "Kaydır →",
        },
        {
            "badge": "SONRAKİ ADIM",
            "headline": "Sürecinizi birlikte inceleyelim",
            "body": "Hangi akışların otomatikleşebileceğini kısa bir analizle çıkaralım.",
            "footer": f"Yoruma {row['cta_keyword'] or 'ANALİZ'} yaz",
        },
    ]
    car_res = render_carousel(
        slides,
        work_dir / "carousel",
        theme_name=row["visual_theme"] or "cyber_slate",
        brand_name=brand.get("brand_name", "VELRIX AI"),
        export_pdf=True,
    )
    return pub.publish_document(car_res["pdf"], row["topic"], text, hashtags)


def _render_instagram_carousel(pub, brand: dict, row: dict, payload: dict, hashtags: list[str], work_dir: Path) -> str:
    scenes = payload.get("scenes", [])
    slides = []
    for idx, sc in enumerate((scenes or [])[:5], start=1):
        if isinstance(sc, dict):
            head = sc.get("headline") or sc.get("title") or row["topic"][:55]
            body = sc.get("narration") or sc.get("text") or sc.get("subtext") or ""
        else:
            head = row["topic"][:55]
            body = str(sc)
        slides.append(
            {
                "badge": "VELRIX AI",
                "headline": str(head)[:60],
                "body": str(body)[:220],
                "footer": "Kaydır →" if idx < len((scenes or [])[:5]) else f"Yoruma {row['cta_keyword'] or 'ANALİZ'} yaz",
            }
        )
    if len(slides) < 2:
        raise RuntimeError("Instagram carousel için yeterli sahne yok.")
    car_res = render_carousel(
        slides,
        work_dir / "ig_carousel",
        theme_name=row["visual_theme"] or "cyber_slate",
        brand_name=brand.get("brand_name", "VELRIX AI"),
        export_pdf=False,
    )
    return pub.publish_carousel(car_res["images"], row["caption"], hashtags)



def publish_inbox_files(brand: dict, publishers: dict) -> int:
    """content_inbox/ icindeki video ve gorselleri ayni dakikada 5 platforma + Story + Ilk Yorum olarak yayinlar."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import subprocess
    from core.analytics_loop import record_published_drop, run_analytics_and_lead_scan

    force_env = os.getenv("FORCE_INBOX_PUBLISH", "").strip().lower() in {"1", "true", "yes"}
    ok, reason = can_publish_now(force=force_env)
    if not ok:
        print(f"[Inbox Slot] Beklemede: {reason}")
        try:
            a_res = run_analytics_and_lead_scan(publishers)
            if a_res.get("polled") or a_res.get("new_leads"):
                print(f"[Analytics] polled={a_res['polled']} | new_leads={a_res['new_leads']}")
        except Exception as a_exc:
            print(f"[Analytics] Atlandi: {a_exc}")
        return 0

    print(f"[Inbox Slot] Yayin penceresi acik: {reason}")
    report = scan_and_report_inbox(single_item_only=True)
    items = report.get("items", [])
    if not items:
        return 0

    published_total = 0
    for item in items:
        media_path = Path(item["file"])
        kind = item["kind"]
        title = item["title"]
        assets_dir = media_path.parent / "_assets"

        # Sidecar meta/kapak/LinkedIn PDF dosyalarini oku
        meta: dict = {}
        meta_path = assets_dir / f"{media_path.stem}.meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}

        meta_caps = meta.get("captions") or {}
        meta_tags = meta.get("hashtags") or []
        first_comment = str(meta.get("first_comment") or "").strip()
        meta_title = str(meta.get("title") or title).strip() or title
        linkedin_pdf = assets_dir / f"{media_path.stem}.linkedin.pdf"
        cover_916 = assets_dir / f"{media_path.stem}.cover_9x16.png"

        active_pubs = [
            (plat, pub)
            for plat, pub in publishers.items()
            if plat.lower() not in DISABLED_PLATFORMS and pub
        ]
        platform_ids: dict[str, str] = {}

        def _drop_one(platform: str, pub) -> tuple[str, str | None]:
            p_low = platform.lower()
            base_cap, base_tags = build_platform_caption(meta_title, kind, platform)
            cap = str(meta_caps.get(p_low) or base_cap)
            tags = list(meta_tags or base_tags)
            ext_id = None
            try:
                if kind == "video":
                    if p_low == "linkedin":
                        if linkedin_pdf.exists() and hasattr(pub, "publish_document"):
                            ext_id = pub.publish_document(linkedin_pdf, meta_title, cap, tags)
                            print(f"[Inbox LinkedIn PDF] Yayinlandi -> {platform} ({linkedin_pdf.name}): {ext_id}")
                        elif hasattr(pub, "publish_text"):
                            ext_id = pub.publish_text(cap, tags)
                            print(f"[Inbox LinkedIn Metin] Yayinlandi -> {platform} ({media_path.name}): {ext_id}")
                    elif hasattr(pub, "publish_video"):
                        ext_id = pub.publish_video(
                            video_path=media_path,
                            title=meta_title,
                            caption=cap,
                            hashtags=tags,
                        )
                        print(f"[Inbox Video] Yayinlandi -> {platform} ({media_path.name}): {ext_id}")
                elif kind == "image":
                    if p_low == "instagram" and hasattr(pub, "publish_carousel"):
                        ext_id = pub.publish_carousel([media_path], cap, tags)
                        print(f"[Inbox Gorsel] Yayinlandi -> {platform} ({media_path.name}): {ext_id}")
                    elif hasattr(pub, "publish_image"):
                        ext_id = pub.publish_image(media_path, cap, tags)
                        print(f"[Inbox Gorsel] Yayinlandi -> {platform} ({media_path.name}): {ext_id}")
                    elif p_low == "linkedin" and hasattr(pub, "publish_text"):
                        ext_id = pub.publish_text(cap, tags)
                        print(f"[Inbox Metin] Yayinlandi -> {platform} ({media_path.name}): {ext_id}")

                if ext_id and first_comment and hasattr(pub, "post_first_comment"):
                    try:
                        pub.post_first_comment(str(ext_id), first_comment)
                        print(f"[FirstComment] {platform} ilk yorum eklendi.")
                    except Exception as c_exc:
                        print(f"[FirstComment] {platform} atlandi: {c_exc}")
            except Exception as exc:
                print(f"[Inbox Hata] {platform} ({media_path.name}): {exc}")
            return p_low, (str(ext_id) if ext_id else None)

        # Tum aktif platformlarda AYNI DAKIKADA eszamanli yayin
        with ThreadPoolExecutor(max_workers=max(1, len(active_pubs))) as pool:
            futs = [pool.submit(_drop_one, plat, pub) for plat, pub in active_pubs]
            for fut in as_completed(futs):
                plat_name, eid = fut.result()
                if eid:
                    platform_ids[plat_name] = eid

        if platform_ids:
            # Markali 9:16 kapak varsa dogrudan onu, yoksa 1. sn karesini IG/FB Story olarak paylas
            story_tmp_jpg = None
            target_story_img = cover_916 if cover_916.exists() else None
            if target_story_img is None:
                if kind == "video":
                    story_tmp_jpg = media_path.with_name(f"story_{media_path.stem}.jpg")
                    subprocess.run(
                        ["ffmpeg", "-y", "-ss", "00:00:01", "-i", str(media_path), "-frames:v", "1", "-q:v", "2", str(story_tmp_jpg)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                    )
                    if story_tmp_jpg.exists():
                        target_story_img = story_tmp_jpg
                else:
                    target_story_img = media_path

            if target_story_img and target_story_img.exists():
                for st_plat in ("instagram", "facebook"):
                    st_pub = publishers.get(st_plat)
                    if st_pub and st_plat not in DISABLED_PLATFORMS and hasattr(st_pub, "publish_story"):
                        try:
                            st_pub.publish_story(target_story_img)
                            print(f"[Story] {st_plat} markali Story paylasildi ({target_story_img.name}).")
                        except Exception as st_exc:
                            print(f"[Story] {st_plat} Story hatasi (atlandi): {st_exc}")
            if story_tmp_jpg and story_tmp_jpg.exists():
                story_tmp_jpg.unlink(missing_ok=True)

            try:
                record_published_drop(media_path.name, meta, platform_ids)
            except Exception as rec_exc:
                print(f"[Analytics] Kayit atlandi: {rec_exc}")

            moved = mark_as_published(media_path)
            print(f"[Inbox] Arsivlendi -> {moved} | Platformlar: {sorted(platform_ids.keys())}")
            published_total += 1

    try:
        a_res = run_analytics_and_lead_scan(publishers)
        print(f"[Analytics] polled={a_res['polled']} | new_leads={a_res['new_leads']}")
    except Exception as a_exc:
        print(f"[Analytics] Atlandi: {a_exc}")

    return published_total

def publish_due_posts(brand: dict, publishers: dict) -> int:
    now = datetime.now(TZ_TR)
    published_count = publish_inbox_files(brand, publishers)

    with get_conn() as conn:
        queued = conn.execute(
            "SELECT * FROM posts WHERE status = 'queued' ORDER BY scheduled_at ASC"
        ).fetchall()

    for row in queued:
        platform = row["platform"]
        if platform.lower() in DISABLED_PLATFORMS:
            continue
        pub = publishers.get(platform)
        if not pub:
            continue

        sched_dt = datetime.fromisoformat(row["scheduled_at"])
        if sched_dt.tzinfo is None:
            sched_dt = sched_dt.replace(tzinfo=TZ_TR)
        if now < sched_dt:
            continue

        if (now - sched_dt).total_seconds() > 12 * 3600:
            with get_conn() as conn:
                conn.execute("UPDATE posts SET status = 'expired' WHERE id = ?", (row["id"],))
            print(f"[Yayın] Süresi geçti, atlandı (#{row['id']} - {platform})")
            continue

        payload = json.loads(row["payload_json"] or "{}")
        hashtags = json.loads(row["hashtags"] or "[]")
        work_dir = Path(f"cikti/run_{row['id']}")
        output_mp4 = Path(f"cikti/video_{row['id']}.mp4")

        try:
            actual_dur = None
            external_id = None

            if row["content_format"] == "text_post":
                li_text = payload.get("text", row["caption"])
                if platform == "linkedin" and hasattr(pub, "publish_document"):
                    try:
                        external_id = _render_linkedin_document(pub, brand, row, li_text, hashtags, work_dir)
                    except Exception as car_exc:
                        print(f"[LinkedIn Carousel] PDF hatası, metin olarak devam ediliyor: {car_exc}")
                        external_id = pub.publish_text(li_text, hashtags)
                else:
                    external_id = pub.publish_text(li_text, hashtags)
            else:
                use_ig_carousel = (
                    platform == "instagram"
                    and hasattr(pub, "publish_carousel")
                    and len(payload.get("scenes", [])) >= 2
                    and int(row["id"]) % 3 == 0
                )
                if use_ig_carousel:
                    try:
                        external_id = _render_instagram_carousel(pub, brand, row, payload, hashtags, work_dir)
                    except Exception as ig_exc:
                        print(f"[Instagram Carousel] Hata, Reels olarak devam ediliyor: {ig_exc}")

                if not external_id:
                    _, actual_dur = build_video(
                        brand_name=brand["brand_name"],
                        scenes=payload["scenes"],
                        output_mp4=output_mp4,
                        work_dir=work_dir,
                        theme_name=row["visual_theme"] or "cyber_slate",
                    )
                    external_id = pub.publish_video(
                        video_path=output_mp4,
                        title=payload.get("title", row["topic"]),
                        caption=row["caption"],
                        hashtags=hashtags,
                    )
                    if platform in ("instagram", "facebook") and hasattr(pub, "publish_story"):
                        try:
                            import subprocess

                            story_jpg = Path(output_mp4).with_name(f"story_{row['id']}.jpg")
                            subprocess.run(
                                ["ffmpeg", "-y", "-ss", "00:00:01", "-i", str(output_mp4), "-frames:v", "1", "-q:v", "2", str(story_jpg)],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                timeout=20,
                            )
                            if story_jpg.exists():
                                pub.publish_story(story_jpg)
                                print(f"[Story] {platform} video kapagi Story olarak paylasildi.")
                        except Exception as st_exc:
                            print(f"[Story] {platform} video Story hatasi (atlandi): {st_exc}")

            with get_conn() as conn:
                conn.execute(
                    """
                    UPDATE posts
                    SET status = 'published', external_id = ?, published_at = ?, error_message = NULL,
                        duration_sec = COALESCE(?, duration_sec),
                        duration_bucket = COALESCE(?, duration_bucket)
                    WHERE id = ?
                    """,
                    (
                        str(external_id),
                        now.isoformat(),
                        actual_dur,
                        get_duration_bucket(actual_dur) if actual_dur else None,
                        row["id"],
                    ),
                )
            published_count += 1

            if hasattr(pub, "post_first_comment") and external_id:
                try:
                    cta_kw = row["cta_keyword"] or "ANALİZ"
                    first_comment = f"Sizin sürecinizde en çok zaman alan manuel adım hangisi? Yoruma '{cta_kw}' yazın, kısa analiz paylaşayım."
                    pub.post_first_comment(str(external_id), first_comment)
                    print(f"[İlk Yorum] {platform} -> {external_id} altına CTA yorumu bırakıldı.")
                except Exception as fc_exc:
                    print(f"[İlk Yorum] {platform} hatası (atlandı): {fc_exc}")

            print(f"[Yayın] Başarılı (#{row['id']} - {platform}) -> ID: {external_id}")

        except Exception as exc:
            retries = int(row["retry_count"] or 0) + 1
            new_status = "failed" if retries >= 2 else "queued"
            with get_conn() as conn:
                conn.execute(
                    "UPDATE posts SET status = ?, retry_count = ?, error_message = ? WHERE id = ?",
                    (new_status, retries, str(exc)[:400], row["id"]),
                )
            print(f"[Yayın] Hata (#{row['id']} - {platform}, deneme {retries}): {exc}")
            if new_status == "failed":
                send_telegram_alert(
                    f"⚠️ YAYIN HATASI ({platform.upper()})\n"
                    f"Gönderi #{row['id']}: {row['topic']}\n"
                    f"Deneme: {retries} (Durum: failed)\n"
                    f"Hata: {str(exc)[:280]}"
                )
        finally:
            if output_mp4.exists():
                output_mp4.unlink(missing_ok=True)
            if work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)

    return published_count


def collect_stats(publishers: dict) -> int:
    now = datetime.now(TZ_TR)
    updated = 0
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.platform, p.external_id, p.published_at,
                   (SELECT MAX(captured_at) FROM metrics m WHERE m.post_id = p.id) AS last_capture
            FROM posts p
            WHERE p.status = 'published' AND p.external_id IS NOT NULL
            ORDER BY p.published_at DESC
            LIMIT 30
            """
        ).fetchall()

    for row in rows:
        pub = publishers.get(row["platform"])
        if not pub:
            continue
        pub_dt = datetime.fromisoformat(row["published_at"])
        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=TZ_TR)
        age_hours = (now - pub_dt).total_seconds() / 3600
        if age_hours < 0.5 or age_hours > 14 * 24:
            continue
        if row["last_capture"]:
            last_dt = datetime.fromisoformat(row["last_capture"])
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=TZ_TR)
            if (now - last_dt).total_seconds() < 3 * 3600:
                continue
        try:
            m = pub.fetch_metrics(row["external_id"])
            if m:
                record_metric(
                    post_id=row["id"],
                    views=m.get("views", 0),
                    likes=m.get("likes", 0),
                    comments=m.get("comments", 0),
                    shares=m.get("shares", 0),
                    saves=m.get("saves", 0),
                )
                updated += 1
        except Exception as exc:
            print(f"[Analiz] Metrik hatası ({row['platform']} #{row['id']}): {exc}")
    return updated


def recover_failed_posts(max_total_retries: int = 4, limit: int = 2) -> int:
    recovered = 0
    now_iso = datetime.now(TZ_TR).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, platform, topic, retry_count, error_message
            FROM posts
            WHERE status = 'failed' AND COALESCE(retry_count, 0) < ?
            ORDER BY scheduled_at ASC
            LIMIT ?
            """,
            (max_total_retries, limit),
        ).fetchall()
        for r in rows:
            conn.execute(
                """
                UPDATE posts
                SET status = 'queued', scheduled_at = ?, error_message = NULL
                WHERE id = ?
                """,
                (now_iso, r["id"]),
            )
            recovered += 1
            print(f"[Kurtarma] #{r['id']} ({r['platform']}) tekrar kuyruga alindi (önceki deneme: {r['retry_count']}).")
    return recovered


def write_status_report(enabled_platforms: list[str]) -> None:
    now_str = datetime.now(TZ_TR).strftime("%Y-%m-%d %H:%M TR")
    bench = get_viral_benchmark_summary()
    with get_conn() as conn:
        counts = dict(conn.execute("SELECT status, COUNT(*) FROM posts GROUP BY status").fetchall())
        leads = conn.execute("SELECT COUNT(*) FROM replied_comments WHERE category = 'lead'").fetchone()[0]
        latest = conn.execute(
            """
            SELECT platform, status, scheduled_at, topic, duration_sec, visual_theme, hook_formula
            FROM posts ORDER BY id DESC LIMIT 10
            """
        ).fetchall()

    lines = [
        "# Velrix AI Otopilot Raporu",
        f"- Son çalışma: **{now_str}**",
        f"- Aktif platformlar: **{', '.join(enabled_platforms) if enabled_platforms else 'Yok (token eklenmedi)'}**",
        f"- Yayınlanan: **{counts.get('published', 0)}** | Kuyrukta: **{counts.get('queued', 0)}** | Hatalı: **{counts.get('failed', 0)}** | Lead yorum: **{leads}**",
        f"- YouTube Viral Benchmark: **{bench['sample_count']} video** (İdeal süre: **{bench['optimal_duration_sec']} sn / {bench['optimal_bucket']}**)",
        "",
        "## Son 10 Gönderi",
        "| Platform | Durum | Süre | Tema | Kanca | Konu |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in latest:
        dur_txt = f"{r['duration_sec']:.0f}s" if r["duration_sec"] else "-"
        lines.append(f"| {r['platform']} | {r['status']} | {dur_txt} | {r['visual_theme'] or '-'} | {r['hook_formula'] or '-'} | {r['topic']} |")
    Path("data/status_report.md").write_text("\n".join(lines), encoding="utf-8")


def run_tick(brand: dict, publishers: dict) -> None:
    schedule_weekly_digest_if_due(brand, list(publishers.keys()))
    send_weekly_telegram_summary_if_due()
    write_status_dashboard()
    # SAFETY: Kendi kendine video uretimi ve eski kuyruk tekrari kapatildi.
    # Sadece content_inbox/ icindeki SHA256-kilitli gercek dosyalar yayinlanir.
    publish_inbox_files(brand, publishers)
    collect_stats(publishers)
    process_comments(brand, publishers)
    write_status_report(list(publishers.keys()))


def run_dry_run(brand: dict, publishers: dict) -> None:
    refresh_youtube_benchmarks(brand)
    bench = get_viral_benchmark_summary()
    signals = fetch_rss_signals(brand) or brand.get("content_pillars", [])
    platform = "instagram" if "instagram" in publishers else (next(iter(publishers.keys())) if publishers else "instagram")
    strategy = choose_strategy(brand, platform, bench)
    learnings = build_learning_context(platform)
    avoid = get_recent_topics(15)
    pkg = generate_b2b_video_package(
        brand_memory=brand,
        learning_context=learnings,
        market_signals=signals,
        platform=platform,
        avoid_topics=avoid,
        strategy=strategy,
        viral_hooks=bench.get("top_viral_titles", []),
    )
    pkg = _refine_video_package(pkg, brand, platform, strategy)
    print("Başlık:", pkg["title"])
    print("Konu:", pkg["topic"])
    print("Hashtagler:", " ".join(pkg.get("hashtags", [])))

    ts = datetime.now(TZ_TR).strftime("%H%M%S")
    out_file = Path(f"cikti/pro_{strategy['visual_theme']}_{ts}.mp4")
    work_dir = Path(f"cikti/gecici_{ts}")
    out, actual_dur = build_video(
        brand_name=brand["brand_name"],
        scenes=pkg["scenes"],
        output_mp4=out_file,
        work_dir=work_dir,
        theme_name=strategy["visual_theme"],
    )
    shutil.rmtree(work_dir, ignore_errors=True)
    print(f"\n[Dry-Run] Video hazır ({actual_dur} sn): {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["tick", "dry-run", "plan", "publish", "stats", "comments"], default="tick")
    args = parser.parse_args()

    _ensure_dirs()
    init_db()
    brand = load_brand()

    publishers = get_enabled_publishers()
    enabled = list(publishers.keys())
    print(f"[Otopilot] Aktif platformlar: {enabled or 'Hiçbiri (önce GitHub Secrets eklenmeli)'}")

    if args.mode == "dry-run":
        run_dry_run(brand, publishers)
        return

    if not enabled:
        write_status_report(enabled)
        return

    if args.mode in ("tick", "plan"):
        run_tick(brand, publishers)
    elif args.mode == "publish":
        publish_inbox_files(brand, publishers)  # SAFETY: legacy queue disabled
    elif args.mode == "stats":
        collect_stats(publishers)
        write_status_report(enabled)
    elif args.mode == "comments":
        process_comments(brand, publishers)
        write_status_report(enabled)


if __name__ == "__main__":
    main()
