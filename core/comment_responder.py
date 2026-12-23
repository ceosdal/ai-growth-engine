import os
from datetime import datetime, timedelta
import requests
from core.analytics_optimizer import TZ_TR, get_conn
from core.brain import classify_and_draft_comment_reply


def _build_dm_draft(topic: str, comment_text: str) -> tuple[str, str]:
    """Yorumun niyetine göre (niyet_etiketi, hazır_DM_taslağı) döndürür."""
    low = f"{topic} {comment_text}".lower()
    short_topic = (topic or "içeriğimiz")[:45]

    if any(k in low for k in ("demo", "görüşme", "toplantı", "sunum", "konuşalım", "randevu", "arama")):
        return (
            "DEMO / GÖRÜŞME TALEBİ",
            f"Merhaba, '{short_topic}' gönderimize bıraktığınız yorum için teşekkürler. "
            f"Mevcut iş akışınıza özel 15 dakikalık kısa bir canlı demo planlayabiliriz. "
            f"Bu hafta hangi gün/saat aralığı sizin için uygun olur?",
        )

    if any(k in low for k in ("fiyat", "ücret", "maliyet", "bütçe", "teklif", "ne kadar", "paket")):
        return (
            "FİYAT / TEKLİF TALEBİ",
            f"Merhaba, '{short_topic}' gönderimize ilginiz için teşekkürler. "
            f"Otomasyon maliyeti, bağlanacak sistem ve evrak/onay hacmine göre netleşiyor. "
            f"Kısaca kullandığınız araçları veya aylık işlem hacmini paylaşırsanız size net bir aralık ve kazanım hesabı çıkarabilirim.",
        )

    if any(k in low for k in ("evrak", "fatura", "pdf", "doküman", "onay", "rapor", "arşiv", "form")):
        return (
            "EVRAK / ONAY OTOMASYONU",
            f"Merhaba, '{short_topic}' gönderimize yorumunuz için teşekkürler. "
            f"Evrak okuma, doğrulama ve onay akışlarında şirketlerin haftalık ciddi zaman kaybını sıfırlayabiliyoruz. "
            f"Şu an en çok manuel ilerleyen evrak veya onay adımınız hangisi?",
        )

    if any(k in low for k in ("otomasyon", "analiz", "demo", "bilgi", "detay", "nas?l")):
        return (
            "SICAK LEAD (DEMO / ANAL?Z)",
            f"Selamlar, '{short_topic}' g?nderisine b?rakt???n?z yorumu g?rd?m. "
            f"Ekibinizin belge, onay ve raporlama taraf?nda haftada ka? saat kaybetti?ini g?steren "
            f"?cretsiz 1 dakikal?k s?re? analizini hemen ??karabiliriz. "
            f"Hangi s?re? ?u an en ?ok manuel ilerliyor?",
        )

    if any(k in low for k in ("fiyat", "?cret", "maliyet", "teklif", "b?t?e", "paket")):
        return (
            "SATI? / F?YAT TALEB?",
            f"Merhaba, ilginiz i?in te?ekk?rler. Velrix AI'da sabit paket yerine do?rudan "
            f"kurumunuzun i? y?k?ne g?re net bir maliyet/kazan? hesab? ??kar?yoruz. "
            f"10 dakikal?k k?sa bir g?r??me i?in bu hafta hangi g?n uygun olur?",
        )

    return (
        "GENEL ?LK TEMAS",
        f"Merhaba, '{short_topic}' g?nderimize b?rakt???n?z yorum i?in te?ekk?rler. "
        f"Mevcut s?recinizde en ?ok zaman alan ad?m? k?saca payla??rsan?z, size ?zel ?cretsiz "
        f"bir otomasyon de?erlendirmesi ??karabilirim.",
    )


def record_lead_crm(comment_id: str, platform: str, topic: str, comment_text: str, intent_label: str, dm_draft: str) -> None:
    """Yakalanan sicak lead'i hem SQLite leads tablosuna hem de data/leads.csv dosyasina kaydeder."""
    import csv
    from datetime import datetime, timezone
    from pathlib import Path

    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    comment_id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    topic TEXT,
                    comment_text TEXT,
                    intent_label TEXT,
                    dm_draft TEXT,
                    status TEXT DEFAULT 'new',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO leads
                (comment_id, platform, topic, comment_text, intent_label, dm_draft, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'new', ?)
                """,
                (comment_id, platform, topic, comment_text, intent_label, dm_draft, now_iso),
            )
    except Exception as db_exc:
        print(f"[Lead CRM] SQLite kayit hatasi: {db_exc}")

    try:
        csv_path = Path("data/leads.csv")
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not csv_path.exists()
        with csv_path.open("a", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            if write_header:
                writer.writerow(["created_at", "platform", "intent_label", "status", "topic", "comment_text", "dm_draft", "comment_id"])
            writer.writerow([now_iso, platform, intent_label, "new", topic, comment_text, dm_draft, comment_id])
    except Exception as csv_exc:
        print(f"[Lead CRM] CSV kayit hatasi: {csv_exc}")


def send_telegram_alert(message: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message[:3900], "disable_web_page_preview": True},
            timeout=15,
        )
    except Exception as exc:
        print(f"[Telegram] Bildirim gönderilemedi: {exc}")


def process_comments(brand_memory: dict, publishers: dict, max_replies_per_run: int = 12) -> int:
    since = (datetime.now(TZ_TR) - timedelta(days=7)).isoformat()
    sent_count = 0

    with get_conn() as conn:
        recent_posts = conn.execute(
            """
            SELECT platform, external_id, topic
            FROM posts
            WHERE status = 'published' AND external_id IS NOT NULL AND published_at >= ?
            ORDER BY published_at DESC
            LIMIT 25
            """,
            (since,),
        ).fetchall()

    for row in recent_posts:
        if sent_count >= max_replies_per_run:
            break
        pub = publishers.get(row["platform"])
        if not pub or not getattr(pub, "supports_comments", False):
            continue

        try:
            comments = pub.fetch_comments(row["external_id"])
        except Exception as exc:
            print(f"[Yorum] {row['platform']} yorumları alınamadı ({row['external_id']}): {exc}")
            continue

        for comment in comments:
            if sent_count >= max_replies_per_run:
                break
            comment_id = str(comment["id"])
            comment_text = (comment.get("text") or "").strip()
            if not comment_text:
                continue

            with get_conn() as conn:
                seen = conn.execute(
                    "SELECT 1 FROM replied_comments WHERE comment_id = ?",
                    (comment_id,),
                ).fetchone()
            if seen:
                continue

            try:
                decision = classify_and_draft_comment_reply(
                    brand_memory=brand_memory,
                    post_topic=row["topic"],
                    comment_text=comment_text,
                )
                action = decision.get("action", "ignore")
                category = decision.get("category", "spam")
                reply_text = (decision.get("reply") or "").strip()

                low_c = comment_text.lower()
                if (not reply_text) and any(k in low_c for k in ("otomasyon", "analiz", "demo", "bilgi", "fiyat", "teklif")):
                    action = "reply"
                    category = "lead"
                    reply_text = "?lginiz i?in te?ekk?rler, ?cretsiz s?re? analizi detaylar?n? DM'den payla??yorum. ??"

                if action == "reply" and reply_text:
                    pub.reply_to_comment(comment_id, reply_text)
                    sent_count += 1
                    print(f"[Yorum] Yan?tland? ({row['platform']} / {category}): {comment_text[:60]}")

                if category == "lead":
                    cta_kw = (brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ"
                    intent_label, dm_draft = _build_dm_draft(row["topic"], comment_text)
                    record_lead_crm(
                        str(comment_id),
                        str(row["platform"]),
                        str(row["topic"]),
                        str(comment_text),
                        str(intent_label),
                        str(dm_draft),
                    )
                    send_telegram_alert(
                        f"🔥 YENİ LEAD ({row['platform'].upper()}) | {intent_label}\n"
                        f"📌 Konu: {row['topic']}\n"
                        f"💬 Yorum: {comment_text}\n"
                        f"🤖 Otomatik Yanıt: {reply_text or '-'}\n"
                        f"🔑 CTA: {cta_kw}\n\n"
                        f"📩 Hazır DM Taslağı (kopyala-yapıştır):\n{dm_draft}"
                    )

                with get_conn() as conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO replied_comments
                        (comment_id, platform, post_external_id, category, reply_text, replied_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            comment_id,
                            row["platform"],
                            row["external_id"],
                            category,
                            reply_text if action == "reply" else "",
                            datetime.now(TZ_TR).isoformat(),
                        ),
                    )
            except Exception as exc:
                print(f"[Yorum] İşleme hatası ({row['platform']} / {comment_id}): {exc}")

    return sent_count


def follow_up_pending_leads(hours: int = 24, limit: int = 3) -> int:
    """24 saattir 'new' durumunda bekleyen sicak leadler icin Telegram takip hatirlatmasi ve hazir DM metni gonderir."""
    from datetime import datetime, timedelta, timezone

    sent = 0
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    comment_id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    topic TEXT,
                    comment_text TEXT,
                    intent_label TEXT,
                    dm_draft TEXT,
                    status TEXT DEFAULT 'new',
                    created_at TEXT NOT NULL
                )
                """
            )
            rows = conn.execute(
                """
                SELECT comment_id, platform, topic, comment_text, intent_label, dm_draft, created_at
                FROM leads
                WHERE status = 'new' AND created_at <= ?
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (cutoff, limit),
            ).fetchall()

            for r in rows:
                short_topic = (r["topic"] or "surec otomasyonu")[:60]
                follow_dm = (
                    f"Selamlar, dun '{short_topic}' konusundaki yorumunuz uzerine yazmistim. "
                    f"Ekibinizde en cok zaman alan manuel isi 10 dakikalik kisa bir gorusmede "
                    f"netlestirip size ozel bir otomasyon plani cikarabiliriz. Uygun oldugunuz bir saat var mi?"
                )
                msg = (
                    f"? LEAD TAKIP HATIRLATMASI ({str(r['platform']).upper()})" + chr(10)
                    + f"?? Konu: {r['topic']}" + chr(10)
                    + f"?? Yorum: {r['comment_text']}" + chr(10)
                    + f"??? Niyet: {r['intent_label']}" + chr(10) + chr(10)
                    + f"?? Hazir Takip DM:" + chr(10)
                    + follow_dm
                )
                try:
                    send_telegram_alert(msg)
                except Exception:
                    pass
                conn.execute(
                    "UPDATE leads SET status = 'followed_up_1' WHERE comment_id = ?",
                    (r["comment_id"],),
                )
                sent += 1
                print(f"[Lead Follow-Up] {r['platform']} lead ({r['comment_id']}) takip hatirlatmasi gonderildi.")
    except Exception as exc:
        print(f"[Lead Follow-Up] Hata: {exc}")
    return sent

