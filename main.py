import os
import argparse
import json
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
from core.comment_responder import process_comments, send_telegram_alert
from core.publishers import get_enabled_publishers
from core.status_dashboard import write_status_dashboard
from core.weekly_digest import schedule_weekly_digest_if_due, send_weekly_telegram_summary_if_due
from core.trend_analyzer import (
    fetch_rss_signals,
    get_viral_benchmark_summary,
    refresh_youtube_benchmarks,
)
from core.carousel_engine import render_carousel
from core.video_engine import build_video


def load_brand() -> dict:
    return json.loads(Path("brand_memory.json").read_text(encoding="utf-8"))


def plan_daily_posts(brand: dict, enabled_platforms: list[str], max_new_per_tick: int = 20) -> int:
    schedule_cfg = brand.get("posting_schedule", {})
    candidate_hours = schedule_cfg.get("candidate_hours_tr", [9, 12, 13, 17, 18, 20, 21])
    daily_limits = schedule_cfg.get("daily_limits", {})
    today_prefix = datetime.now(TZ_TR).strftime("%Y-%m-%d")

    refresh_youtube_benchmarks(brand)
    bench = get_viral_benchmark_summary()
    signals = fetch_rss_signals(brand) or brand.get("content_pillars", [])
    created = 0

    for platform in enabled_platforms:
        limit = int(daily_limits.get(platform, 1))
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT publish_hour_tr FROM posts
                WHERE platform = ? AND scheduled_at LIKE ? AND status NOT IN ('failed', 'expired', 'dry_run')
                """,
                (platform, f"{today_prefix}%"),
            ).fetchall()

        used_hours = {int(r["publish_hour_tr"]) for r in rows}
        missing = max(0, limit - len(rows))
        for _ in range(missing):
            if created >= max_new_per_tick:
                return created
            learnings = build_learning_context(platform)
            avoid = get_recent_topics(15)
            strategy = choose_strategy(brand, platform, bench)

            if platform == "linkedin":
                pkg = generate_linkedin_post(brand, learnings, signals, avoid, pillar=strategy["pillar"])
                content_format = "text_post"
                caption = pkg["text"]
            else:
                pkg = generate_b2b_video_package(
                    brand_memory=brand,
                    learning_context=learnings,
                    market_signals=signals,
                    platform=platform,
                    avoid_topics=avoid,
                    strategy=strategy,
                    viral_hooks=bench.get("top_viral_titles", []),
                )
                content_format = "short_video"
                caption = pkg["caption"]

            sched_dt, hour_tr = choose_optimal_slot(
                platform=platform,
                candidate_hours=candidate_hours,
                day_offset=0,
                exclude_hours=used_hours,
            )
            used_hours.add(hour_tr)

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
                        pkg.get("topic", strategy["pillar"]),
                        caption,
                        json.dumps(pkg.get("hashtags", []), ensure_ascii=False),
                        brand.get("cta_policy", {}).get("keyword", ""),
                        sched_dt.isoformat(),
                        hour_tr,
                        json.dumps(pkg, ensure_ascii=False),
                        strategy["target_duration_sec"] if content_format == "short_video" else None,
                        strategy["duration_bucket"] if content_format == "short_video" else None,
                        strategy["visual_theme"],
                        strategy["hook_formula"],
                        strategy["pillar"],
                    ),
                )
            created += 1
            print(
                f"[Plan] {platform} -> {sched_dt.strftime('%Y-%m-%d %H:%M')} TR | "
                f"Tema: {strategy['visual_theme']} | Kanca: {strategy['hook_formula']} | "
                f"Hedef: {strategy['target_duration_sec']}s ({strategy['duration_source']}) | "
                f"Konu: {pkg.get('topic')}"
            )
    return created


DISABLED_PLATFORMS = {x.strip().lower() for x in os.getenv('DISABLED_PLATFORMS', '').split(',') if x.strip()}

def publish_due_posts(brand: dict, publishers: dict) -> int:
    now = datetime.now(TZ_TR)
    published_count = 0

    with get_conn() as conn:
        queued = conn.execute(
            "SELECT * FROM posts WHERE status = 'queued' ORDER BY scheduled_at ASC"
        ).fetchall()

    for row in queued:
        platform = row["platform"]
        if (platform or "").strip().lower() in DISABLED_PLATFORMS:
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
            if row["content_format"] == "text_post":
                li_text = payload.get("text", row["caption"])
                if platform == "linkedin" and hasattr(pub, "publish_document"):
                    try:
                        raw_lines = [ln.strip() for ln in li_text.splitlines() if ln.strip()]
                        c_slides = [
                            {
                                "badge": "VELRIX AI ANALİZ",
                                "headline": row["topic"][:60],
                                "body": raw_lines[0][:180] if raw_lines else "Operasyonel süreçlerde zaman kaybını durdurun.",
                                "footer": "Kaydır →",
                            },
                            {
                                "badge": "GERÇEK DURUM",
                                "headline": "Süreçte Nerede Tıkanıyor?",
                                "body": " ".join(raw_lines[1:3])[:220] if len(raw_lines) > 1 else li_text[:200],
                                "footer": "Kaydır →",
                            },
                            {
                                "badge": "ÇÖZÜM",
                                "headline": "Otomatik ve İzlenebilir Akış",
                                "body": " ".join(raw_lines[3:5])[:220] if len(raw_lines) > 3 else "Onay, takip ve raporlama tek merkezde otomatik çalışır.",
                                "footer": "Kaydır →",
                            },
                            {
                                "badge": "SONRAKİ ADIM",
                                "headline": "Sürecinizi Birlikte İnceleyelim",
                                "body": "Hangi iş akışlarının otomatikleşebileceğini kısa bir analizle çıkaralım.",
                                "footer": f"Yoruma {row['cta_keyword'] or 'ANALİZ'} yaz",
                            },
                        ]
                        car_res = render_carousel(
                            c_slides,
                            work_dir / "carousel",
                            theme_name=row["visual_theme"] or "cyber_slate",
                            brand_name=brand.get("brand_name", "VELRIX AI"),
                            export_pdf=True,
                        )
                        external_id = pub.publish_document(car_res["pdf"], row["topic"], li_text, hashtags)
                    except Exception as car_exc:
                        print(f"[LinkedIn Carousel] PDF hatası, metin olarak devam ediliyor: {car_exc}")
                        external_id = pub.publish_text(li_text, hashtags)
                else:
                    external_id = pub.publish_text(li_text, hashtags)
            else:
                use_ig_carousel = (
                    platform == "instagram"
                    and hasattr(pub, "publish_carousel")
                    and (int(row["id"]) % 2 == 0)
                )
                external_id = None
                if use_ig_carousel:
                    try:
                        scenes = payload.get("scenes", [])
                        c_slides = []
                        for idx, sc in enumerate(scenes[:5], start=1):
                            if isinstance(sc, dict):
                                head = sc.get("headline") or sc.get("title") or row["topic"][:55]
                                body = sc.get("narration") or sc.get("text") or sc.get("subtitle") or ""
                            else:
                                head = row["topic"][:55]
                                body = str(sc)
                            c_slides.append(
                                {
                                    "badge": "VELRIX AI",
                                    "headline": str(head)[:60],
                                    "body": str(body)[:220],
                                    "footer": "Kaydır →" if idx < len(scenes[:5]) else f"Yoruma {row['cta_keyword'] or 'ANALİZ'} yaz",
                                }
                            )
                        if len(c_slides) >= 2:
                            car_res = render_carousel(
                                c_slides,
                                work_dir / "ig_carousel",
                                theme_name=row["visual_theme"] or "cyber_slate",
                                brand_name=brand.get("brand_name", "VELRIX AI"),
                                export_pdf=False,
                            )
                            external_id = pub.publish_carousel(car_res["images"], row["caption"], hashtags)
                            if hasattr(pub, "publish_story") and car_res.get("images"):
                                try:
                                    pub.publish_story(Path(car_res["images"][0]))
                                    print(f"[Story] {platform} carousel kapagi Story olarak paylasildi.")
                                except Exception as st_exc:
                                    print(f"[Story] {platform} carousel Story hatasi (atlandi): {st_exc}")
                    except Exception as ig_exc:
                        print(f"[Instagram Carousel] Hata, Reels olarak devam ediliyor: {ig_exc}")
                        external_id = None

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
                    cta_kw = row["cta_keyword"] or "OTOMASYON"
                    try:
                        from core.analytics_optimizer import pick_ab_cta_comment
                        ab_var, first_comment = pick_ab_cta_comment(row["id"], cta_kw)
                        print(f"[A/B CTA] Post #{row['id']} -> varyasyon {ab_var} secildi.")
                    except Exception:
                        first_comment = f"Sizin surecinizde en cok zaman alan manuel adim hangisi? Yoruma '{cta_kw}' yazin, ucretsiz 1 dakikalik surec analizini DM'den paylasalim."
                    pub.post_first_comment(str(external_id), first_comment)
                    print(f"[Ilk Yorum] {platform} -> {external_id} altina CTA yorumu birakildi.")
                except Exception as fc_exc:
                    print(f"[Ilk Yorum] {platform} hatasi (atlandi): {fc_exc}")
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


def run_dry_run(brand: dict) -> None:
    refresh_youtube_benchmarks(brand)
    bench = get_viral_benchmark_summary()
    signals = fetch_rss_signals(brand) or brand.get("content_pillars", [])
    strategy = choose_strategy(brand, "instagram", bench)
    avoid = get_recent_topics(15)

    print(
        f"[Strateji] Hedef: {strategy['target_duration_sec']}s ({strategy['duration_source']}) | "
        f"Tema: {strategy['visual_theme']} | Kanca: {strategy['hook_formula']}"
    )
    print(f"[Sütun] {strategy['pillar']}")
    if bench["sample_count"]:
        print(f"[Benchmark] {bench['sample_count']} viral video analiz edildi -> İdeal süre: {bench['optimal_duration_sec']}s")
    else:
        print("[Benchmark] YOUTUBE_API_KEY tanımlı değil -> Süre keşif/test modunda seçildi.")

    pkg = generate_b2b_video_package(
        brand_memory=brand,
        learning_context=build_learning_context("instagram"),
        market_signals=signals,
        platform="instagram",
        avoid_topics=avoid,
        strategy=strategy,
        viral_hooks=bench.get("top_viral_titles", []),
    )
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

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO posts
            (platform, content_format, hook_type, topic, caption, hashtags, cta_keyword,
             scheduled_at, publish_hour_tr, status, payload_json,
             duration_sec, duration_bucket, visual_theme, hook_formula, content_pillar)
            VALUES (?, 'short_video', ?, ?, ?, ?, ?, ?, ?, 'dry_run', ?, ?, ?, ?, ?, ?)
            """,
            (
                "instagram",
                pkg.get("hook_type", "mimari"),
                pkg.get("topic", strategy["pillar"]),
                pkg.get("caption", ""),
                json.dumps(pkg.get("hashtags", []), ensure_ascii=False),
                brand.get("cta_policy", {}).get("keyword", ""),
                datetime.now(TZ_TR).isoformat(),
                datetime.now(TZ_TR).hour,
                json.dumps(pkg, ensure_ascii=False),
                actual_dur,
                get_duration_bucket(actual_dur),
                strategy["visual_theme"],
                strategy["hook_formula"],
                strategy["pillar"],
            ),
        )

    write_status_report([])
    print(f"\n[Dry-Run] Video hazır ({actual_dur} sn): {out}")




def recover_failed_posts(max_total_retries: int = 4, limit: int = 2) -> int:
    """Gecici API/ag hatasindan failed olan gonderileri otomatik tekrar queued yapar."""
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
            print(f"[Kurtarma] #{r['id']} ({r['platform']}) tekrar kuyruga alindi (onceki deneme: {r['retry_count']}).")
            try:
                send_telegram_alert(
                    f"?? OTO-KURTARMA ({str(r['platform']).upper()})" + chr(10)
                    + f"G?nderi #{r['id']}: {r['topic']}" + chr(10)
                    + f"Durum: failed -> queued (tekrar denenecek)"
                )
            except Exception:
                pass
    return recovered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=["tick", "dry-run", "plan", "publish", "stats", "comments"],
        default="tick",
    )
    args = parser.parse_args()

    init_db()
    brand = load_brand()

    if args.mode == "dry-run":
        run_dry_run(brand)
        return

    publishers = get_enabled_publishers()
    enabled = list(publishers.keys())
    print(f"[Otopilot] Aktif platformlar: {enabled or 'Hiçbiri (önce GitHub Secrets eklenmeli)'}")

    if not enabled:
        write_status_report(enabled)
        return

    if args.mode in ("tick", "plan"):
        schedule_weekly_digest_if_due(brand, enabled)
        send_weekly_telegram_summary_if_due()
        write_status_dashboard()
        recover_failed_posts()
    try:
        from core.analytics_optimizer import amplify_winning_posts
        amplify_winning_posts()
    except Exception:
        pass
    try:
        from core.comment_responder import follow_up_pending_leads
        follow_up_pending_leads()
    except Exception:
        pass
        plan_daily_posts(brand, enabled)
    if args.mode in ("tick", "publish"):
        publish_due_posts(brand, publishers)
    if args.mode in ("tick", "stats"):
        collect_stats(publishers)
    if args.mode in ("tick", "comments"):
        process_comments(brand, publishers)

    write_status_report(enabled)


if __name__ == "__main__":
    main()
