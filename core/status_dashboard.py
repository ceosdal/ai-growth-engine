from datetime import datetime, timedelta
from pathlib import Path
from core.analytics_optimizer import TZ_TR, get_conn


def write_status_dashboard(output_path: str = "data/status_dashboard.md") -> Path:
    now = datetime.now(TZ_TR)
    since = (now - timedelta(days=7)).isoformat()

    with get_conn() as conn:
        # Platform bazlı son 7 gün
        plat_rows = conn.execute(
            """
            SELECT platform,
                   SUM(CASE WHEN status = 'published' THEN 1 ELSE 0 END) AS pub_cnt,
                   SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt,
                   SUM(CASE WHEN status = 'queued' THEN 1 ELSE 0 END) AS q_cnt
            FROM posts
            WHERE scheduled_at >= ? OR published_at >= ?
            GROUP BY platform
            ORDER BY platform
            """,
            (since, since),
        ).fetchall()

        # Toplam lead ve metrikler (son 7 gün)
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

        # Sıradaki planlı gönderiler
        upcoming = conn.execute(
            """
            SELECT scheduled_at, platform, content_format, topic
            FROM posts
            WHERE status = 'queued'
            ORDER BY scheduled_at ASC
            LIMIT 10
            """
        ).fetchall()

        # Son hatalı gönderiler
        failed = conn.execute(
            """
            SELECT scheduled_at, platform, topic
            FROM posts
            WHERE status = 'failed'
            ORDER BY scheduled_at DESC
            LIMIT 5
            """
        ).fetchall()

    lines = [
        "# Velrix AI — Otopilot Sağlık Paneli",
        "",
        f"**Son Güncelleme:** {now.strftime('%Y-%m-%d %H:%M')} TR",
        "",
        "## Son 7 Gün Özeti",
        f"- **Görüntülenme:** {views}",
        f"- **Toplam Etkileşim:** {likes + comments + shares + saves} (❤️ {likes} | 💬 {comments} | 🔁 {shares} | 🔖 {saves})",
        f"- **Yakalanan Sıcak Talep (Lead):** {lead_count}",
        "",
        "## Platform Bazlı Başarı Oranı (Son 7 Gün)",
        "| Platform | Yayınlanan | Başarısız | Kuyrukta | Başarı % |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]

    if plat_rows:
        for r in plat_rows:
            pub, fail, q = r["pub_cnt"] or 0, r["fail_cnt"] or 0, r["q_cnt"] or 0
            total_done = pub + fail
            rate = f"{(pub / total_done * 100):.0f}%" if total_done > 0 else "—"
            lines.append(f"| {r['platform'].upper()} | {pub} | {fail} | {q} | {rate} |")
    else:
        lines.append("| — | 0 | 0 | 0 | — |")

    lines.extend(["", "## Sıradaki Planlı Gönderiler"])
    if upcoming:
        lines.append("| Tarih / Saat (TR) | Platform | Format | Konu |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for u in upcoming:
            dt_str = (u["scheduled_at"] or "")[:16].replace("T", " ")
            topic = (u["topic"] or "").replace("|", "/")
            lines.append(f"| {dt_str} | {u['platform'].upper()} | {u['content_format']} | {topic} |")
    else:
        lines.append("_Şu an kuyrukta bekleyen gönderi yok._")

    if failed:
        lines.extend(["", "## Son Başarısız Gönderiler"])
        for fl in failed:
            dt_str = (fl["scheduled_at"] or "")[:16].replace("T", " ")
            lines.append(f"- `{dt_str}` **{fl['platform'].upper()}** — {fl['topic']}")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[Sağlık Paneli] Güncellendi -> {out}")
    return out
