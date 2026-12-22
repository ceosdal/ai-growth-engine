import json
from datetime import datetime, timedelta
from core.analytics_optimizer import TZ_TR, get_conn


def build_weekly_digest_post(brand_memory: dict) -> dict | None:
    now = datetime.now(TZ_TR)
    week_key = now.strftime("%Y-W%W")
    topic_marker = f"Haftalık Otomasyon Raporu ({week_key})"

    with get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM posts WHERE topic = ? AND status NOT IN ('failed', 'expired')",
            (topic_marker,),
        ).fetchone()
        if exists:
            return None

        since = (now - timedelta(days=7)).isoformat()
        pub_count = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE status = 'published' AND published_at >= ?",
            (since,),
        ).fetchone()[0]

        if pub_count < 2:
            return None

        lead_count = conn.execute(
            "SELECT COUNT(*) FROM replied_comments WHERE category = 'lead' AND replied_at >= ?",
            (since,),
        ).fetchone()[0]

        metrics_row = conn.execute(
            """
            SELECT COALESCE(SUM(views), 0), COALESCE(SUM(likes), 0),
                   COALESCE(SUM(comments), 0), COALESCE(SUM(shares), 0),
                   COALESCE(SUM(saves), 0)
            FROM metrics
            WHERE captured_at >= ?
            """,
            (since,),
        ).fetchone()
        views, likes, comments, shares, saves = metrics_row

        top_post = conn.execute(
            """
            SELECT p.topic, p.platform, COALESCE(MAX(m.views), 0) AS max_views
            FROM posts p
            LEFT JOIN metrics m ON m.post_id = p.id
            WHERE p.status = 'published' AND p.published_at >= ?
            GROUP BY p.id
            ORDER BY max_views DESC, p.published_at DESC
            LIMIT 1
            """,
            (since,),
        ).fetchone()

    top_topic = top_post["topic"] if top_post else "Endüstriyel AI Otomasyonu"
    top_platform = top_post["platform"].upper() if top_post else "LINKEDIN"
    cta_kw = (brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ"

    text = (
        f"Son 7 günde Velrix AI otopilotumuzdan çıkan gerçek veriler:\n\n"
        f"📊 Yayınlanan içerik: {pub_count} gönderi\n"
        f"👀 Toplam görüntülenme: {views:,}\n"
        f"💬 Etkileşim (beğeni + yorum + paylaşım/kaydetme): {likes + comments + shares + saves:,}\n"
        f"🔥 Yakalanan sıcak talep (lead): {lead_count}\n\n"
        f"Bu hafta en çok ilgi gören konu ({top_platform}):\n"
        f"→ \"{top_topic}\"\n\n"
        f"Çıkarım net: Sanayi ve üretim şirketlerinde genel yapay zeka sohbetlerinden çok, "
        f"doğrudan evrak, onay ve operasyon darboğazlarını çözen somut iş akışları karşılık buluyor.\n\n"
        f"Kendi sürecinizde hangi adımın otomatikleşebileceğini görmek için yoruma {cta_kw} yazabilirsiniz."
    ).replace(",", ".")

    return {
        "topic": topic_marker,
        "text": text,
        "hook_type": "veri_kaniti",
        "hashtags": ["#VelrixAI", "#SanayiOtomasyonu", "#YapayZeka", "#B2B", "#Verimlilik"],
    }


def schedule_weekly_digest_if_due(brand_memory: dict, enabled_platforms: list[str]) -> bool:
    if "linkedin" not in enabled_platforms:
        return False

    now = datetime.now(TZ_TR)
    if now.weekday() != 0:
        return False

    pkg = build_weekly_digest_post(brand_memory)
    if not pkg:
        return False

    sched_dt = now.replace(hour=10, minute=15, second=0, microsecond=0)
    if sched_dt < now:
        sched_dt = now + timedelta(minutes=15)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO posts
            (platform, content_format, hook_type, topic, caption, hashtags, cta_keyword,
             scheduled_at, publish_hour_tr, status, payload_json,
             visual_theme, hook_formula, content_pillar)
            VALUES (?, 'text_post', ?, ?, ?, ?, ?, ?, ?, 'queued', ?, 'cyber_slate', 'data_proof', 'Haftalık Veri Analizi')
            """,
            (
                "linkedin",
                pkg["hook_type"],
                pkg["topic"],
                pkg["text"],
                json.dumps(pkg["hashtags"], ensure_ascii=False),
                (brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ",
                sched_dt.isoformat(),
                sched_dt.hour,
                json.dumps(pkg, ensure_ascii=False),
            ),
        )
    print(f"[Haftalık Rapor] Planlandı -> {sched_dt.strftime('%Y-%m-%d %H:%M')} TR | {pkg['topic']}")
    return True


def send_weekly_telegram_summary_if_due() -> bool:
    """Pazar akşamları (haftada 1 kez) Telegram'a sistem ve performans özeti atar."""
    import os
    from pathlib import Path
    from core.comment_responder import send_telegram_alert

    now = datetime.now(TZ_TR)
    if now.weekday() != 6 or now.hour < 19:  # 6 = Pazar, 19:00+
        return False

    marker_file = Path("data/.last_weekly_tg_summary")
    week_key = now.strftime("%Y-W%W")
    if marker_file.exists() and marker_file.read_text(encoding="utf-8").strip() == week_key:
        return False

    since = (now - timedelta(days=7)).isoformat()
    with get_conn() as conn:
        pub_count = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE status = 'published' AND published_at >= ?",
            (since,),
        ).fetchone()[0]
        fail_count = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE status = 'failed' AND scheduled_at >= ?",
            (since,),
        ).fetchone()[0]
        lead_count = conn.execute(
            "SELECT COUNT(*) FROM replied_comments WHERE category = 'lead' AND replied_at >= ?",
            (since,),
        ).fetchone()[0]
        m = conn.execute(
            """
            SELECT COALESCE(SUM(views), 0), COALESCE(SUM(likes), 0),
                   COALESCE(SUM(comments), 0), COALESCE(SUM(shares), 0),
                   COALESCE(SUM(saves), 0)
            FROM metrics WHERE captured_at >= ?
            """,
            (since,),
        ).fetchone()
        views, likes, comments, shares, saves = m
        top = conn.execute(
            """
            SELECT p.platform, p.topic, COALESCE(MAX(mt.views), 0) AS mv
            FROM posts p
            LEFT JOIN metrics mt ON mt.post_id = p.id
            WHERE p.status = 'published' AND p.published_at >= ?
            GROUP BY p.id
            ORDER BY mv DESC, p.published_at DESC
            LIMIT 1
            """,
            (since,),
        ).fetchone()

    top_str = f"{top['platform'].upper()} — {top['topic']}" if top else "Henüz veri yok"
    msg = (
        f"📈 HAFTALIK YÖNETİCİ ÖZETİ ({week_key})\n\n"
        f"✅ Yayınlanan: {pub_count} gönderi\n"
        f"⚠️ Başarısız (failed): {fail_count}\n"
        f"👀 Görüntülenme: {views}\n"
        f"💬 Toplam Etkileşim: {likes + comments + shares + saves}\n"
        f"🔥 Sıcak Talep (Lead): {lead_count}\n\n"
        f"🏆 Haftanın Öne Çıkanı:\n{top_str}"
    )
    send_telegram_alert(msg)
    marker_file.parent.mkdir(parents=True, exist_ok=True)
    marker_file.write_text(week_key, encoding="utf-8")
    print(f"[Telegram Özet] Haftalık yönetici özeti gönderildi ({week_key}).")
    return True
