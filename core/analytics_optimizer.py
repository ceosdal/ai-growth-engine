import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    TZ_TR = ZoneInfo("Europe/Istanbul")
except Exception:
    TZ_TR = timezone(timedelta(hours=3))

DB_PATH = Path("data/state.db")

DURATION_BUCKETS = {
    "15-22s": 19,
    "23-32s": 27,
    "33-45s": 38,
    "46-58s": 50,
}
HOOK_FORMULAS = [
    "pattern_interrupt",
    "cost_comparison",
    "before_after",
    "myth_breaker",
    "diagnostic_question",
]
VISUAL_THEMES = [
    "cyber_slate",
    "industrial_amber",
    "executive_emerald",
    "crimson_alert",
]


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_duration_bucket(seconds: float) -> str:
    if seconds < 23:
        return "15-22s"
    if seconds < 33:
        return "23-32s"
    if seconds < 46:
        return "33-45s"
    return "46-58s"


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                external_id TEXT,
                content_format TEXT NOT NULL,
                hook_type TEXT NOT NULL,
                topic TEXT NOT NULL,
                caption TEXT NOT NULL,
                hashtags TEXT NOT NULL,
                cta_keyword TEXT,
                scheduled_at TEXT NOT NULL,
                published_at TEXT,
                publish_hour_tr INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                payload_json TEXT,
                retry_count INTEGER DEFAULT 0,
                error_message TEXT,
                duration_sec REAL,
                duration_bucket TEXT,
                visual_theme TEXT,
                hook_formula TEXT,
                content_pillar TEXT
            );

            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                captured_at TEXT NOT NULL,
                hours_after_publish REAL NOT NULL,
                views INTEGER DEFAULT 0,
                likes INTEGER DEFAULT 0,
                comments INTEGER DEFAULT 0,
                shares INTEGER DEFAULT 0,
                saves INTEGER DEFAULT 0,
                engagement_score REAL DEFAULT 0,
                FOREIGN KEY (post_id) REFERENCES posts(id)
            );

            CREATE TABLE IF NOT EXISTS replied_comments (
                comment_id TEXT PRIMARY KEY,
                platform TEXT NOT NULL,
                post_external_id TEXT NOT NULL,
                category TEXT NOT NULL,
                reply_text TEXT,
                replied_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS market_benchmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fetched_at TEXT NOT NULL,
                query TEXT NOT NULL,
                video_id TEXT UNIQUE,
                title TEXT NOT NULL,
                duration_sec INTEGER NOT NULL,
                duration_bucket TEXT NOT NULL,
                views INTEGER DEFAULT 0,
                likes INTEGER DEFAULT 0,
                comments INTEGER DEFAULT 0
            );
        """)
        existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(posts)").fetchall()}
        migrations = [
            ("payload_json", "TEXT"),
            ("retry_count", "INTEGER DEFAULT 0"),
            ("error_message", "TEXT"),
            ("duration_sec", "REAL"),
            ("duration_bucket", "TEXT"),
            ("visual_theme", "TEXT"),
            ("hook_formula", "TEXT"),
            ("content_pillar", "TEXT"),
        ]
        for col_name, col_def in migrations:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE posts ADD COLUMN {col_name} {col_def}")


def calculate_score(views: int, likes: int, comments: int, shares: int, saves: int) -> float:
    return round(views * 0.05 + likes * 1.0 + comments * 8.0 + shares * 7.0 + saves * 7.0, 2)


def record_metric(
    post_id: int,
    views: int,
    likes: int,
    comments: int,
    shares: int = 0,
    saves: int = 0,
) -> None:
    now = datetime.now(TZ_TR)
    with get_conn() as conn:
        row = conn.execute("SELECT published_at FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not row or not row["published_at"]:
            return
        pub_dt = datetime.fromisoformat(row["published_at"])
        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=TZ_TR)
        hours_diff = round((now - pub_dt).total_seconds() / 3600, 2)
        score = calculate_score(views, likes, comments, shares, saves)

        conn.execute(
            """
            INSERT INTO metrics (post_id, captured_at, hours_after_publish, views, likes, comments, shares, saves, engagement_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (post_id, now.isoformat(), hours_diff, views, likes, comments, shares, saves, score),
        )


def choose_optimal_slot(
    platform: str,
    candidate_hours: list[int],
    day_offset: int = 0,
    epsilon: float = 0.25,
    exclude_hours: set[int] | None = None,
) -> tuple[datetime, int]:
    now = datetime.now(TZ_TR)
    excluded = exclude_hours or set()
    pool = [h for h in candidate_hours if h not in excluded] or list(candidate_hours)

    if day_offset == 0:
        upcoming = [h for h in pool if h >= now.hour]
        if not upcoming:
            day_offset = 1
        else:
            pool = upcoming

    since = (now - timedelta(days=30)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.publish_hour_tr, AVG(m.engagement_score) AS avg_score, COUNT(*) AS n
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.published_at >= ?
            GROUP BY p.publish_hour_tr
            HAVING n >= 2
            ORDER BY avg_score DESC
            """,
            (platform, since),
        ).fetchall()

    best_candidates = [int(r["publish_hour_tr"]) for r in rows if int(r["publish_hour_tr"]) in pool]
    if not best_candidates or random.random() < epsilon:
        selected_hour = random.choice(pool)
    else:
        selected_hour = best_candidates[0]

    target_date = (now + timedelta(days=day_offset)).date()
    min_minute = now.minute + 1 if (day_offset == 0 and selected_hour == now.hour and now.minute < 50) else 4
    jitter_minute = random.randint(min(min_minute, 54), 54)

    scheduled_dt = datetime(
        target_date.year,
        target_date.month,
        target_date.day,
        selected_hour,
        jitter_minute,
        tzinfo=TZ_TR,
    )
    return scheduled_dt, selected_hour


def get_recent_topics(limit: int = 15) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT topic FROM posts WHERE topic IS NOT NULL ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    seen = []
    for r in rows:
        if r["topic"] not in seen:
            seen.append(r["topic"])
    return seen


def _best_dimension(platform: str, col_name: str, default_pool: list[str], recent_used: list[str], epsilon: float = 0.25) -> str:
    since = (datetime.now(TZ_TR) - timedelta(days=45)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT p.{col_name} AS val, AVG(m.engagement_score) AS avg_score, COUNT(*) AS n
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.published_at >= ? AND p.{col_name} IS NOT NULL
            GROUP BY p.{col_name}
            HAVING n >= 2
            ORDER BY avg_score DESC
            """,
            (platform, since),
        ).fetchall()

    fresh = [x for x in default_pool if x not in recent_used[:2]] or list(default_pool)
    if rows and random.random() >= epsilon:
        winner = rows[0]["val"]
        if winner in fresh or len(default_pool) <= 2:
            return winner
    return random.choice(fresh)


def choose_strategy(brand_memory: dict, platform: str, benchmark_summary: dict) -> dict:
    pillars = brand_memory.get("content_pillars") or brand_memory.get("core_problems_solved", [])
    with get_conn() as conn:
        recent_rows = conn.execute(
            "SELECT content_pillar, hook_formula, visual_theme, duration_bucket FROM posts ORDER BY id DESC LIMIT 6"
        ).fetchall()
        own_dur = conn.execute(
            """
            SELECT p.duration_bucket, AVG(m.engagement_score) AS avg_score, COUNT(*) AS n
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.duration_bucket IS NOT NULL
            GROUP BY p.duration_bucket
            HAVING n >= 2
            ORDER BY avg_score DESC
            LIMIT 1
            """,
            (platform,),
        ).fetchone()

    recent_pillars = [r["content_pillar"] for r in recent_rows if r["content_pillar"]]
    recent_hooks = [r["hook_formula"] for r in recent_rows if r["hook_formula"]]
    recent_themes = [r["visual_theme"] for r in recent_rows if r["visual_theme"]]
    recent_buckets = [r["duration_bucket"] for r in recent_rows if r["duration_bucket"]]

    pillar_pool = [p for p in pillars if p not in recent_pillars[:4]] or list(pillars)
    chosen_pillar = random.choice(pillar_pool) if pillar_pool else "Operasyonel süreç otomasyonu"
    chosen_hook = _best_dimension(platform, "hook_formula", HOOK_FORMULAS, recent_hooks, epsilon=0.20)
    chosen_theme = _best_dimension(platform, "visual_theme", VISUAL_THEMES, recent_themes, epsilon=0.20)

    # Süre seçimi: Önce kendi hesabında kanıtlanmış veri varsa %70 onu kullan;
    # yoksa YouTube dış viral benchmark süresine yaslan; hiçbiri yoksa rotasyonlu test et.
    if own_dur and random.random() < 0.70:
        bucket = own_dur["duration_bucket"]
        target_sec = DURATION_BUCKETS.get(bucket, 28)
        dur_source = "own_analytics"
    elif benchmark_summary.get("sample_count", 0) >= 3 and random.random() < 0.75:
        target_sec = int(benchmark_summary["optimal_duration_sec"])
        bucket = get_duration_bucket(target_sec)
        dur_source = "youtube_viral_benchmark"
    else:
        bucket_pool = [b for b in ("15-22s", "23-32s", "33-45s") if b not in recent_buckets[:1]] or ["23-32s"]
        bucket = random.choice(bucket_pool)
        target_sec = DURATION_BUCKETS[bucket]
        dur_source = "exploration_test"

    return {
        "pillar": chosen_pillar,
        "hook_formula": chosen_hook,
        "visual_theme": chosen_theme,
        "target_duration_sec": target_sec,
        "duration_bucket": bucket,
        "duration_source": dur_source,
    }


def build_learning_context(platform: str) -> dict:
    since = (datetime.now(TZ_TR) - timedelta(days=30)).isoformat()
    with get_conn() as conn:
        best_hooks = conn.execute(
            """
            SELECT p.hook_formula, ROUND(AVG(m.engagement_score), 2) AS avg_score, COUNT(*) AS n
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.published_at >= ?
            GROUP BY p.hook_formula
            ORDER BY avg_score DESC
            LIMIT 3
            """,
            (platform, since),
        ).fetchall()

        best_durations = conn.execute(
            """
            SELECT p.duration_bucket, ROUND(AVG(m.views), 1) AS avg_views, ROUND(AVG(m.engagement_score), 2) AS avg_score, COUNT(*) AS n
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.published_at >= ? AND p.duration_bucket IS NOT NULL
            GROUP BY p.duration_bucket
            ORDER BY avg_score DESC
            LIMIT 3
            """,
            (platform, since),
        ).fetchall()

        top_topics = conn.execute(
            """
            SELECT p.topic, MAX(m.views) AS peak_views, MAX(m.engagement_score) AS best_score
            FROM posts p
            JOIN metrics m ON m.post_id = p.id
            WHERE p.platform = ? AND p.status = 'published' AND p.published_at >= ?
            GROUP BY p.id
            ORDER BY best_score DESC
            LIMIT 3
            """,
            (platform, since),
        ).fetchall()

    return {
        "top_hook_formulas": [dict(r) for r in best_hooks],
        "top_duration_buckets": [dict(r) for r in best_durations],
        "top_topics": [dict(r) for r in top_topics],
    }


def get_winning_formula_block(limit: int = 3) -> str:
    """En yuksek engagement/views alan kanca tiplerini, temalari ve sureleri ozetler."""
    try:
        with get_conn() as conn:
            hook_rows = conn.execute(
                """
                SELECT p.hook_type, COUNT(DISTINCT p.id) AS cnt,
                       AVG(COALESCE(m.engagement_score, 0)) AS avg_eng,
                       AVG(COALESCE(m.views, 0)) AS avg_views
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                WHERE p.status = 'published' AND p.hook_type IS NOT NULL
                GROUP BY p.hook_type
                ORDER BY avg_eng DESC, avg_views DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            theme_row = conn.execute(
                """
                SELECT p.visual_theme, AVG(COALESCE(m.engagement_score, 0)) AS avg_eng
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                WHERE p.status = 'published' AND p.visual_theme IS NOT NULL
                GROUP BY p.visual_theme
                ORDER BY avg_eng DESC
                LIMIT 1
                """
            ).fetchone()

            dur_row = conn.execute(
                """
                SELECT AVG(p.duration_sec) AS ideal_dur
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                WHERE p.status = 'published' AND p.duration_sec IS NOT NULL AND m.engagement_score > 0
                """
            ).fetchone()
    except Exception:
        return ""

    if not hook_rows:
        return ""

    lines = ["PERFORMANS OGRENME (Kendi hesabinda en cok tutan formuller - bunlara agirlik ver):"]
    top_hooks = ", ".join(
        f"{r['hook_type']} (ort. skor {r['avg_eng']:.1f}, {int(r['avg_views'])} izlenme)"
        for r in hook_rows
    )
    lines.append(f"- En iyi kanca tipleri: {top_hooks}")
    if theme_row and theme_row["visual_theme"]:
        lines.append(f"- En iyi gorsel tema: {theme_row['visual_theme']}")
    if dur_row and dur_row["ideal_dur"]:
        lines.append(f"- Ideal ortalama video suresi: {int(round(dur_row['ideal_dur']))} sn")
    return chr(10).join(lines)


def amplify_winning_posts(multiplier: float = 1.6, max_per_run: int = 1) -> int:
    """Ortalamanin ustunde performans gosteren (tutan) gonderileri otomatik olarak farkli format/aciyla tekrar kuyruga alir."""
    from datetime import datetime, timedelta, timezone
    import json

    amplified = 0
    try:
        with get_conn() as conn:
            # Duplicate engellemek icin log tablosu
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS amplified_posts (
                    source_post_id INTEGER PRIMARY KEY,
                    new_post_id INTEGER,
                    created_at TEXT NOT NULL
                )
                """
            )

            avg_row = conn.execute(
                """
                SELECT AVG(COALESCE(m.engagement_score, 0)) AS avg_eng,
                       AVG(COALESCE(m.views, 0)) AS avg_views,
                       COUNT(DISTINCT p.id) AS cnt
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                WHERE p.status = 'published'
                """
            ).fetchone()

            if not avg_row or (avg_row["cnt"] or 0) < 3:
                return 0

            avg_eng = float(avg_row["avg_eng"] or 0)
            avg_views = float(avg_row["avg_views"] or 0)
            if avg_eng <= 0 and avg_views <= 0:
                return 0

            winners = conn.execute(
                """
                SELECT p.id, p.platform, p.topic, p.hook_type, p.visual_theme,
                       p.cta_keyword, MAX(COALESCE(m.engagement_score, 0)) AS max_eng,
                       MAX(COALESCE(m.views, 0)) AS max_views
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                LEFT JOIN amplified_posts a ON a.source_post_id = p.id
                WHERE p.status = 'published' AND a.source_post_id IS NULL
                GROUP BY p.id
                HAVING max_eng >= ? OR max_views >= ?
                ORDER BY max_eng DESC, max_views DESC
                LIMIT ?
                """,
                (max(avg_eng * multiplier, 5.0), max(avg_views * multiplier, 50.0), max_per_run),
            ).fetchall()

            now = datetime.now(timezone.utc)
            next_slot = (now + timedelta(hours=3)).isoformat()
            now_iso = now.isoformat()

            for w in winners:
                # Ayni konuyu baska bir platform/aciyla yeniden paketle
                alt_platform = "instagram" if w["platform"] == "youtube" else "youtube"
                new_topic = f"{w['topic']} (Farkli Aci / Vaka Analizi)"
                cur = conn.execute(
                    """
                    INSERT INTO posts (platform, topic, scheduled_at, status, hook_type, visual_theme, cta_keyword, retry_count)
                    VALUES (?, ?, ?, 'queued', ?, ?, ?, 0)
                    """,
                    (
                        alt_platform,
                        new_topic,
                        next_slot,
                        w["hook_type"] or "curiosity",
                        w["visual_theme"] or "dark_modern",
                        w["cta_keyword"] or "OTOMASYON",
                    ),
                )
                new_id = cur.lastrowid
                conn.execute(
                    "INSERT OR IGNORE INTO amplified_posts (source_post_id, new_post_id, created_at) VALUES (?, ?, ?)",
                    (w["id"], new_id, now_iso),
                )
                amplified += 1
                print(f"[Winner Amplifier] #{w['id']} ({w['platform']}) tuttu -> #{new_id} ({alt_platform}) olarak cogaltildi!")
                try:
                    from core.comment_responder import send_telegram_alert
                    send_telegram_alert(
                        f"?? WINNER AMPLIFIER" + chr(10)
                        + f"Tutan gonderi #{w['id']} ({w['platform']}): {w['topic']}" + chr(10)
                        + f"Yeni uretim #{new_id} ({alt_platform}) otomatik kuyruga alindi!"
                    )
                except Exception:
                    pass
    except Exception as exc:
        print(f"[Winner Amplifier] Hata: {exc}")
    return amplified


def pick_ab_cta_comment(post_id: int, cta_kw: str = "OTOMASYON") -> tuple[str, str]:
    """A/B/C ilk yorum (CTA) varyasyonlarindan en yuksek performansli olani epsilon-greedy ile secer."""
    import random
    from datetime import datetime, timezone

    variants = {
        "A_pain": (
            f"Sizin surecinizde en cok zaman alan manuel adim hangisi? "
            f"Yoruma '{cta_kw}' yazin, ucretsiz 1 dakikalik surec analizini DM'den paylasalim."
        ),
        "B_quick_1": (
            f"Haftada en az 5 saat kazandiracak ornek otomasyon akisini gormek ister misiniz? "
            f"Sadece '1' yazin, hemen DM'den atalim."
        ),
        "C_audit": (
            f"Bu adimi manuel yapmayi birakmak isteyenler icin kisa bir kontrol listesi hazirladik. "
            f"Yoruma '{cta_kw}' yazin, dogrudan gonderelim."
        ),
    }

    chosen_key = random.choice(list(variants.keys()))
    try:
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cta_ab_tests (
                    post_id INTEGER PRIMARY KEY,
                    variant TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            stats = conn.execute(
                """
                SELECT a.variant,
                       COUNT(DISTINCT a.post_id) AS cnt,
                       AVG(COALESCE(m.comments, 0) + COALESCE(m.engagement_score, 0)) AS avg_score
                FROM cta_ab_tests a
                LEFT JOIN metrics m ON m.post_id = a.post_id
                GROUP BY a.variant
                ORDER BY avg_score DESC
                """
            ).fetchall()

            if stats and len(stats) >= 2 and random.random() < 0.70:
                best = stats[0]["variant"]
                if best in variants:
                    chosen_key = best

            conn.execute(
                "INSERT OR REPLACE INTO cta_ab_tests (post_id, variant, created_at) VALUES (?, ?, ?)",
                (int(post_id), chosen_key, datetime.now(timezone.utc).isoformat()),
            )
    except Exception as exc:
        print(f"[A/B CTA] Secim hatasi (varsayilan kullaniliyor): {exc}")

    return chosen_key, variants[chosen_key]


def get_best_post_hour(platform: str, default_hour: int = 18) -> int:
    """Platforma ozel en yuksek etkilesim/izlenme getiren yayin saatini (UTC) dondurur."""
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT CAST(strftime('%H', p.scheduled_at) AS INTEGER) AS hr,
                       AVG(COALESCE(m.engagement_score, 0) + COALESCE(m.views, 0) * 0.05) AS avg_perf,
                       COUNT(DISTINCT p.id) AS cnt
                FROM posts p
                JOIN metrics m ON m.post_id = p.id
                WHERE p.platform = ? AND p.status = 'published' AND p.scheduled_at IS NOT NULL
                GROUP BY hr
                HAVING cnt >= 1
                ORDER BY avg_perf DESC
                LIMIT 1
                """,
                (platform,),
            ).fetchone()
            if row and row["hr"] is not None:
                return int(row["hr"])
    except Exception as exc:
        print(f"[Best Hour] Hesaplama hatasi ({platform}): {exc}")
    return default_hour

