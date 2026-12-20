import os
import random
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import requests

from core.analytics_optimizer import TZ_TR, get_conn, get_duration_bucket


def _parse_iso_duration(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mi * 60 + s


def fetch_rss_signals(brand_memory: dict, max_items: int = 8) -> list[str]:
    signals = []
    for feed_url in brand_memory.get("rss_feeds", []):
        try:
            resp = requests.get(feed_url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
            if not resp.ok:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:4]:
                title_el = item.find("title")
                if title_el is not None and title_el.text:
                    clean = title_el.text.split(" - ")[0].strip()
                    if clean and clean not in signals:
                        signals.append(clean)
        except Exception:
            continue
    return signals[:max_items]


def refresh_youtube_benchmarks(brand_memory: dict, max_age_hours: int = 24) -> int:
    api_key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    if not api_key:
        return 0

    with get_conn() as conn:
        last = conn.execute("SELECT MAX(fetched_at) AS ts FROM market_benchmarks").fetchone()
        if last and last["ts"]:
            last_dt = datetime.fromisoformat(last["ts"])
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=TZ_TR)
            if (datetime.now(TZ_TR) - last_dt).total_seconds() < max_age_hours * 3600:
                return 0

    queries = brand_memory.get("trend_queries") or ["yapay zeka otomasyon", "AI workflow automation"]
    chosen_queries = random.sample(queries, k=min(2, len(queries)))
    published_after = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat().replace("+00:00", "Z")
    inserted = 0

    for query in chosen_queries:
        try:
            search_resp = requests.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "id",
                    "type": "video",
                    "videoDuration": "short",
                    "order": "viewCount",
                    "maxResults": 12,
                    "publishedAfter": published_after,
                    "q": query,
                    "key": api_key,
                },
                timeout=20,
            )
            if not search_resp.ok:
                print(f"[Trend] YouTube arama atlandı ({search_resp.status_code})")
                continue
            video_ids = [it["id"]["videoId"] for it in search_resp.json().get("items", []) if it.get("id", {}).get("videoId")]
            if not video_ids:
                continue

            vid_resp = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={
                    "part": "snippet,contentDetails,statistics",
                    "id": ",".join(video_ids),
                    "key": api_key,
                },
                timeout=20,
            )
            if not vid_resp.ok:
                continue

            now_iso = datetime.now(TZ_TR).isoformat()
            with get_conn() as conn:
                for item in vid_resp.json().get("items", []):
                    dur = _parse_iso_duration(item.get("contentDetails", {}).get("duration", ""))
                    if dur < 12 or dur > 65:
                        continue
                    stats = item.get("statistics", {})
                    views = int(stats.get("viewCount", 0))
                    likes = int(stats.get("likeCount", 0))
                    comments = int(stats.get("commentCount", 0))
                    title = (item.get("snippet", {}).get("title") or "").strip()
                    if not title:
                        continue
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO market_benchmarks
                        (fetched_at, query, video_id, title, duration_sec, duration_bucket, views, likes, comments)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (now_iso, query, item["id"], title, dur, get_duration_bucket(dur), views, likes, comments),
                    )
                    inserted += 1
        except Exception as exc:
            print(f"[Trend] Analiz hatası ({query}): {exc}")

    if inserted:
        print(f"[Trend] YouTube Shorts'tan {inserted} güncel viral örnek analiz edildi.")
    return inserted


def get_viral_benchmark_summary() -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT title, duration_sec, duration_bucket, views
            FROM market_benchmarks
            WHERE duration_sec BETWEEN 12 AND 62
            ORDER BY views DESC
            LIMIT 40
            """
        ).fetchall()

    if not rows:
        return {
            "sample_count": 0,
            "optimal_duration_sec": 28,
            "optimal_bucket": "23-32s",
            "top_viral_titles": [],
            "bucket_breakdown": {},
        }

    total_weight = 0
    weighted_sec = 0.0
    buckets: dict[str, int] = {}
    for r in rows:
        w = max(1, int(r["views"] or 1))
        weighted_sec += float(r["duration_sec"]) * w
        total_weight += w
        b = r["duration_bucket"]
        buckets[b] = buckets.get(b, 0) + w

    optimal_sec = int(round(max(18.0, min(50.0, weighted_sec / total_weight))))
    top_bucket = max(buckets.items(), key=lambda kv: kv[1])[0]
    return {
        "sample_count": len(rows),
        "optimal_duration_sec": optimal_sec,
        "optimal_bucket": top_bucket,
        "top_viral_titles": [r["title"] for r in rows[:5]],
        "bucket_breakdown": buckets,
    }