from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from .config import TZ_TR, load_config
from .memory_store import ApexMemory


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _now() -> str:
    return datetime.now(TZ_TR).isoformat()


def _cut(text: str, limit: int = 160) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(val)) if val is not None else default
    except Exception:
        return default


def _safe_json(resp: requests.Response) -> dict[str, Any]:
    try:
        d = resp.json()
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


@dataclass(slots=True)
class TrendItem:
    title: str
    source: str
    score: int = 0
    url: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class CompetitorGap:
    competitor: str
    weakness: str
    velrix_angle: str


@dataclass(slots=True)
class RadarBrief:
    generated_at: str
    google_trends_tr: list[TrendItem]
    youtube_shorts: list[TrendItem]
    instagram_winners: list[dict[str, Any]]
    winning_hooks: list[str]
    avoid_patterns: list[str]
    competitor_gaps: list[CompetitorGap]
    source_notes: list[str]
    radar_score: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "google_trends_tr": [asdict(x) for x in self.google_trends_tr],
            "youtube_shorts": [asdict(x) for x in self.youtube_shorts],
            "instagram_winners": list(self.instagram_winners),
            "winning_hooks": list(self.winning_hooks),
            "avoid_patterns": list(self.avoid_patterns),
            "competitor_gaps": [asdict(x) for x in self.competitor_gaps],
            "source_notes": list(self.source_notes),
            "radar_score": self.radar_score,
        }


class TrendCompetitorRadar:
    def __init__(self, memory: ApexMemory | None = None) -> None:
        self.cfg = load_config()
        self.memory = memory or ApexMemory.load(self.cfg.paths.memory_path)

    def _get(self, url: str, params: dict[str, Any] | None = None) -> requests.Response | None:
        try:
            return requests.get(
                url,
                params=params,
                headers={"User-Agent": "VelrixRadar/2.0"},
                timeout=12,
            )
        except Exception:
            return None

    def _collect_google_trends_tr(self) -> list[TrendItem]:
        resp = self._get("https://trends.google.com/trending/rss?geo=TR")
        if resp is None or not resp.ok:
            return []
        try:
            root = ET.fromstring(resp.text)
        except Exception:
            return []
        out: list[TrendItem] = []
        for idx, item in enumerate(root.findall(".//item")[:12], start=1):
            title = _cut(item.findtext("title", default=""), 100)
            if not title:
                continue
            out.append(
                TrendItem(
                    title=title,
                    source="google_trends_tr",
                    score=max(1, 20 - idx),
                    url=item.findtext("link", default=""),
                )
            )
        return out

    def _collect_instagram_performance(self) -> list[dict[str, Any]]:
        token = _env("META_ACCESS_TOKEN")
        ig_id = _env("IG_BUSINESS_ID")
        ver = _env("META_GRAPH_VERSION", "v22.0") or "v22.0"
        if not (token and ig_id):
            return []
        resp = self._get(
            f"https://graph.facebook.com/{ver}/{ig_id}/media",
            params={
                "fields": "id,caption,like_count,comments_count,media_type,permalink,timestamp",
                "limit": 15,
                "access_token": token,
            },
        )
        if resp is None or not resp.ok:
            return []
        rows: list[dict[str, Any]] = []
        for row in (_safe_json(resp).get("data") or [])[:15]:
            mid = str(row.get("id") or "").strip()
            if not mid:
                continue
            likes = _to_int(row.get("like_count"))
            comments = _to_int(row.get("comments_count"))
            views = shares = saved = 0
            ins = self._get(
                f"https://graph.facebook.com/{ver}/{mid}/insights",
                params={"metric": "views,shares,saved", "access_token": token},
            )
            if ins is not None and ins.ok:
                for m in (_safe_json(ins).get("data") or []):
                    name = str(m.get("name") or "")
                    vals = m.get("values") or [{}]
                    v = _to_int((vals[0] or {}).get("value"))
                    if name == "views":
                        views = v
                    elif name == "shares":
                        shares = v
                    elif name == "saved":
                        saved = v
            viral_score = (shares * 5) + (saved * 3) + (comments * 2) + likes
            caption = str(row.get("caption") or "")
            hook = _cut(caption.splitlines()[0] if caption.splitlines() else caption, 110)
            rows.append(
                {
                    "id": mid,
                    "hook": hook,
                    "media_type": row.get("media_type", ""),
                    "views": views,
                    "likes": likes,
                    "comments": comments,
                    "shares": shares,
                    "saved": saved,
                    "score": viral_score,
                }
            )
        rows.sort(key=lambda x: x["score"], reverse=True)
        return rows

    def _collect_youtube_shorts(self) -> list[TrendItem]:
        api_key = _env("YOUTUBE_API_KEY")
        if not api_key:
            return []
        since_utc = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        queries = ["yapay zeka otomasyon", "ofis mizah", "AI workflow business", "şirket verimlilik"]
        items: list[TrendItem] = []
        seen_ids: set[str] = set()
        for q in queries:
            sr = self._get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "q": q,
                    "type": "video",
                    "videoDuration": "short",
                    "order": "viewCount",
                    "maxResults": 5,
                    "publishedAfter": since_utc,
                    "key": api_key,
                },
            )
            if sr is None or not sr.ok:
                continue
            s_items = _safe_json(sr).get("items") or []
            vids = [str((r.get("id") or {}).get("videoId") or "") for r in s_items]
            vids = [v for v in vids if v and v not in seen_ids]
            seen_ids.update(vids)
            stats_map: dict[str, dict[str, Any]] = {}
            if vids:
                vr = self._get(
                    "https://www.googleapis.com/youtube/v3/videos",
                    params={"part": "statistics", "id": ",".join(vids), "key": api_key},
                )
                if vr is not None and vr.ok:
                    for vrow in (_safe_json(vr).get("items") or []):
                        stats_map[str(vrow.get("id") or "")] = vrow.get("statistics") or {}
            for r in s_items:
                vid = str((r.get("id") or {}).get("videoId") or "")
                title = _cut((r.get("snippet") or {}).get("title", ""), 110)
                if not title:
                    continue
                views = _to_int((stats_map.get(vid) or {}).get("viewCount"))
                items.append(
                    TrendItem(
                        title=title,
                        source="youtube_shorts",
                        score=views,
                        url=f"https://youtube.com/shorts/{vid}" if vid else "",
                        meta={"query": q, "views": views},
                    )
                )
        items.sort(key=lambda x: x.score, reverse=True)
        return items[:10]

    def _competitor_gaps(self) -> list[CompetitorGap]:
        return [
            CompetitorGap("n8n / Make / Zapier", "Aşırı teknik düğüm ekranları, İngilizce jargon", "Sıfır jargon + gerçek Türk ofis/fabrika draması"),
            CompetitorGap("MechSoft / CBOT / Knowhy", "Sıkıcı kurumsal bülten, sıfır sosyal medya enerjisi", "0.4 sn kanca + bölümlü AI mini-dizi hikaye anlatımı"),
            CompetitorGap("Yerel WhatsApp Bot Ajansları", "Birbirinin kopyası ekran kayıtları, sadece basit bot", "Fatura, sözleşme, irsaliye ve onay otomasyonu + TL ROI"),
        ]

    def collect(self) -> RadarBrief:
        notes: list[str] = []
        ig_rows = self._collect_instagram_performance()
        g_trends = self._collect_google_trends_tr()
        yt_shorts = self._collect_youtube_shorts()

        if ig_rows:
            notes.append(f"ig={len(ig_rows)}")
        if g_trends:
            notes.append(f"gtrends_tr={len(g_trends)}")
        if yt_shorts:
            notes.append(f"yt_shorts={len(yt_shorts)}")

        if ig_rows:
            winning_hooks = [r["hook"] for r in ig_rows[:3] if r.get("hook")]
            avoid_patterns = [r["hook"] for r in ig_rows[-2:] if r.get("hook")]
        else:
            winning_hooks = [
                "Cuma 17:55'te 147 fatura masada kaldı!",
                "Aylık 185.000 TL'yi Excel kopyalamaya yakıyorsunuz.",
                "Bir sözleşmeyi bulmak neden 27 dakika sürüyor?",
            ]
            avoid_patterns = ["Uzun kurumsal girişler", "Teknik yazılım terimleri", "Statik slayt anlatımı"]

        radar_score = sum(r["score"] for r in ig_rows[:5]) + len(g_trends) * 3 + len(yt_shorts) * 5
        brief = RadarBrief(
            generated_at=_now(),
            google_trends_tr=g_trends[:8],
            youtube_shorts=yt_shorts[:8],
            instagram_winners=ig_rows[:5],
            winning_hooks=winning_hooks,
            avoid_patterns=avoid_patterns,
            competitor_gaps=self._competitor_gaps(),
            source_notes=notes or ["fallback_only"],
            radar_score=radar_score,
        )
        self._persist(brief)
        return brief

    def _persist(self, brief: RadarBrief) -> None:
        try:
            d = self.memory.data
            hist = d.setdefault("radar_history", [])
            hist.append({
                "at": brief.generated_at,
                "score": brief.radar_score,
                "notes": brief.source_notes,
                "top_trends": [t.title for t in brief.google_trends_tr[:4]],
                "top_shorts": [t.title for t in brief.youtube_shorts[:3]],
            })
            d["radar_history"] = hist[-40:]
            if brief.instagram_winners:
                d["top_insights"] = brief.instagram_winners[:5]
            d["winning_patterns"] = brief.winning_hooks[:6]
            self.memory.save()
        except Exception:
            pass