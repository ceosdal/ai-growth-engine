from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from core.analytics_optimizer import TZ_TR, get_conn


def _safe_json(text: Any) -> dict[str, Any]:
    try:
        if not text:
            return {}
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _fmt_pct(part: int, total: int) -> str:
    if total <= 0:
        return "—"
    return f"{(part / total) * 100:.0f}%"


def _extract_quality(payload: dict[str, Any]) -> dict[str, Any]:
    director = payload.get("director_gate") or {}
    novelty = payload.get("novelty_gate") or {}
    quality = payload.get("quality_gate") or {}
    creative = payload.get("creative_director") or {}
    render = payload.get("render_directives") or {}
    selected = payload.get("selected_hook_variant") or {}
    cover = payload.get("cover") or {}

    return {
        "director_score": int(director.get("score", 0) or 0),
        "novelty_score": int(novelty.get("score", 0) or 0),
        "hook_score": int(selected.get("score", 0) or 0),
        "hook_type": _clean(payload.get("hook_type") or selected.get("angle") or ""),
        "theme": _clean(creative.get("color_grade") or creative.get("style") or payload.get("visual_theme") or ""),
        "style": _clean(creative.get("style") or ""),
        "cta": _clean(quality.get("cta_keyword") or render.get("cta_keyword") or ""),
        "scene_count": len(payload.get("scenes") or []),
        "cover_title": _clean(cover.get("title") or ""),
        "ai_bg": render.get("use_ai_background"),
    }


def write_status_dashboard(output_path: str = "data/status_dashboard.md") -> Path:
    now = datetime.now(TZ_TR)
    since_7 = (now - timedelta(days=7)).isoformat()
    since_14 = (now - timedelta(days=14)).isoformat()

    with get_conn() as conn:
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
            (since_7, since_7),
        ).fetchall()

        lead_count = conn.execute(
            "SELECT COUNT(*) FROM replied_comments WHERE category = 'lead' AND replied_at >= ?",
            (since_7,),
        ).fetchone()[0]

        metrics_row = conn.execute(
            """
            SELECT COALESCE(SUM(views), 0), COALESCE(SUM(likes), 0),
                   COALESCE(SUM(comments), 0), COALESCE(SUM(shares), 0),
                   COALESCE(SUM(saves), 0)
            FROM metrics
            WHERE captured_at >= ?
            """,
            (since_7,),
        ).fetchone()
        views, likes, comments, shares, saves = metrics_row

        upcoming = conn.execute(
            """
            SELECT id, scheduled_at, platform, content_format, topic, payload_json
            FROM posts
            WHERE status = 'queued'
            ORDER BY scheduled_at ASC
            LIMIT 10
            """
        ).fetchall()

        failed = conn.execute(
            """
            SELECT scheduled_at, platform, topic, error_message
            FROM posts
            WHERE status = 'failed'
            ORDER BY scheduled_at DESC
            LIMIT 5
            """
        ).fetchall()

        recent = conn.execute(
            """
            SELECT id, platform, content_format, topic, status, scheduled_at, published_at,
                   visual_theme, hook_formula, duration_bucket, payload_json
            FROM posts
            ORDER BY COALESCE(published_at, scheduled_at) DESC, id DESC
            LIMIT 12
            """
        ).fetchall()

        repetition = conn.execute(
            """
            SELECT topic, COUNT(*) AS cnt
            FROM posts
            WHERE topic IS NOT NULL AND TRIM(topic) != '' AND scheduled_at >= ?
            GROUP BY topic
            HAVING cnt > 1
            ORDER BY cnt DESC, topic ASC
            LIMIT 5
            """,
            (since_14,),
        ).fetchall()

        hook_repeats = conn.execute(
            """
            SELECT hook_formula, COUNT(*) AS cnt
            FROM posts
            WHERE hook_formula IS NOT NULL AND TRIM(hook_formula) != '' AND scheduled_at >= ?
            GROUP BY hook_formula
            HAVING cnt > 1
            ORDER BY cnt DESC, hook_formula ASC
            LIMIT 5
            """,
            (since_14,),
        ).fetchall()

    quality_rows: list[dict[str, Any]] = []
    for row in recent:
        payload = _safe_json(row["payload_json"])
        quality = _extract_quality(payload)
        quality_rows.append(
            {
                "id": row["id"],
                "platform": row["platform"],
                "status": row["status"],
                "scheduled_at": row["scheduled_at"],
                "published_at": row["published_at"],
                "topic": row["topic"],
                "duration_bucket": row["duration_bucket"],
                "hook_formula": row["hook_formula"] or quality.get("hook_type") or "",
                "visual_theme": row["visual_theme"] or quality.get("theme") or "",
                "director_score": quality.get("director_score", 0),
                "novelty_score": quality.get("novelty_score", 0),
                "hook_score": quality.get("hook_score", 0),
                "scene_count": quality.get("scene_count", 0),
                "cta": quality.get("cta", ""),
                "style": quality.get("style", ""),
                "cover_title": quality.get("cover_title", ""),
                "ai_bg": quality.get("ai_bg"),
            }
        )

    published_quality = [r for r in quality_rows if r["status"] == "published"]
    avg_director = round(sum(r["director_score"] for r in published_quality) / len(published_quality), 1) if published_quality else 0.0
    avg_novelty = round(sum(r["novelty_score"] for r in published_quality) / len(published_quality), 1) if published_quality else 0.0
    avg_hook = round(sum(r["hook_score"] for r in published_quality) / len(published_quality), 1) if published_quality else 0.0

    top_quality = sorted(
        quality_rows,
        key=lambda r: (r["director_score"] * 2 + r["novelty_score"] + r["hook_score"], r["id"]),
        reverse=True,
    )[:5]

    lines = [
        "# Velrix AI — Otopilot Sağlık Paneli",
        "",
        f"**Son Güncelleme:** {now.strftime('%Y-%m-%d %H:%M')} TR",
        "",
        "## Son 7 Gün Özeti",
        f"- **Görüntülenme:** {views}",
        f"- **Toplam Etkileşim:** {likes + comments + shares + saves} (❤️ {likes} | 💬 {comments} | 🔁 {shares} | 🔖 {saves})",
        f"- **Yakalanan Sıcak Talep (Lead):** {lead_count}",
        f"- **Ortalama Director Skoru:** {avg_director}/10",
        f"- **Ortalama Novelty Skoru:** {avg_novelty}/10",
        f"- **Ortalama Hook Skoru:** {avg_hook}/10",
        "",
        "## Platform Bazlı Başarı Oranı (Son 7 Gün)",
        "| Platform | Yayınlanan | Başarısız | Kuyrukta | Başarı % |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]

    if plat_rows:
        for r in plat_rows:
            pub = int(r["pub_cnt"] or 0)
            fail = int(r["fail_cnt"] or 0)
            q = int(r["q_cnt"] or 0)
            total_done = pub + fail
            lines.append(f"| {r['platform'].upper()} | {pub} | {fail} | {q} | {_fmt_pct(pub, total_done)} |")
    else:
        lines.append("| — | 0 | 0 | 0 | — |")

    lines.extend(["", "## Kalite Lider Tablosu (Son 12 Gönderi)", "| Zaman | Platform | Durum | Konu | Director | Novelty | Hook | Tema |", "| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :--- |"])
    if quality_rows:
        for r in quality_rows:
            time_val = r["published_at"] or r["scheduled_at"] or ""
            time_short = time_val[:16].replace("T", " ")
            lines.append(
                f"| {time_short} | {r['platform'].upper()} | {r['status']} | {(_clean(r['topic'])[:45] or '—')} | {r['director_score']} | {r['novelty_score']} | {r['hook_score']} | {(_clean(r['visual_theme'])[:22] or '—')} |"
            )
    else:
        lines.append("| — | — | — | — | — | — | — | — |")

    lines.extend(["", "## En Güçlü Son Çıktılar"])
    if top_quality:
        for r in top_quality:
            lines.append(
                f"- **{r['platform'].upper()}** — {r['topic']}  \n  Director {r['director_score']}/10 | Novelty {r['novelty_score']}/10 | Hook {r['hook_score']}/10 | {r['style'] or r['cover_title'] or r['hook_formula']}"
            )
    else:
        lines.append("_Henüz değerlendirecek yayınlanmış kalite paketi yok._")

    lines.extend(["", "## Sıradaki Planlı Gönderiler"])
    if upcoming:
        lines.append("| Tarih / Saat (TR) | Platform | Format | Konu |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for u in upcoming:
            dt_str = (u["scheduled_at"] or "")[:16].replace("T", " ")
            topic = _clean(u["topic"]).replace("|", "/")
            lines.append(f"| {dt_str} | {u['platform'].upper()} | {u['content_format']} | {topic} |")
    else:
        lines.append("_Şu an kuyrukta bekleyen gönderi yok._")

    if failed:
        lines.extend(["", "## Son Başarısız Gönderiler"])
        for fl in failed:
            dt_str = (fl["scheduled_at"] or "")[:16].replace("T", " ")
            err = _clean(fl["error_message"] or "")
            lines.append(f"- `{dt_str}` **{fl['platform'].upper()}** — {fl['topic']}  \\n  {err[:160] or 'Hata detayı yok.'}")

    lines.extend(["", "## Tekrar Risk Sinyalleri (Son 14 Gün)"])
    if repetition:
        lines.append("**Tekrarlayan konular:**")
        for r in repetition:
            lines.append(f"- {r['topic']} — {r['cnt']} kez")
    else:
        lines.append("- Aynı konu tekrarına dair belirgin sinyal yok.")

    if hook_repeats:
        lines.append("")
        lines.append("**Tekrarlayan hook formülleri:**")
        for r in hook_repeats:
            lines.append(f"- {r['hook_formula']} — {r['cnt']} kez")
    else:
        lines.append("- Aynı hook formülüne dair belirgin tekrar yok.")

    lines.extend(
        [
            "",
            "## Operasyon Notu",
            "- Public-ready varsayılanlar aktif olmalı.",
            "- AI background kapalı kaldığında görsel kalite daha tutarlı olur.",
            "- Director gate + novelty gate + readiness check birlikte en iyi sonuç verir.",
        ]
    )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[Sağlık Paneli] Güncellendi -> {out}")
    return out
