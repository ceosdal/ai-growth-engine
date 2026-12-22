import os
from datetime import datetime, timedelta
import requests
from core.analytics_optimizer import TZ_TR, get_conn
from core.brain import classify_and_draft_comment_reply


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

                if action == "reply" and reply_text:
                    pub.reply_to_comment(comment_id, reply_text)
                    sent_count += 1
                    print(f"[Yorum] Yanıtlandı ({row['platform']} / {category}): {comment_text[:60]}")

                if category == "lead":
                    cta_kw = (brand_memory.get("cta_policy") or {}).get("keyword") or "ANALİZ"
                    dm_draft = (
                        f"Merhaba, '{row['topic'][:45]}' gönderimize bıraktığınız yorum için teşekkürler. "
                        f"Mevcut sürecinizde en çok zaman alan adımı kısaca paylaşırsanız, size özel ücretsiz "
                        f"bir otomasyon değerlendirmesi çıkarabilirim."
                    )
                    send_telegram_alert(
                        f"🔥 YENİ LEAD ({row['platform'].upper()})\n"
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
