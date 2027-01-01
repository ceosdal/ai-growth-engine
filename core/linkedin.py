from __future__ import annotations

import os
from pathlib import Path
from typing import Any
import requests


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


class LinkedInPublisher:
    def __init__(self) -> None:
        self.token = _env("LINKEDIN_ACCESS_TOKEN")
        self.org_urn = _env("LINKEDIN_ORG_URN")  # urn:li:organization:XXXX
        self.author_urn = self.org_urn or _env("LINKEDIN_AUTHOR_URN")
        self.api_version = _env("LINKEDIN_API_VERSION", "202411")

    def _rest_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "Linkedin-Version": self.api_version,
        }

    def _upload_image(self, image_path: Path) -> str:
        init = requests.post(
            "https://api.linkedin.com/rest/images?action=initializeUpload",
            headers=self._rest_headers(),
            json={"initializeUploadRequest": {"owner": self.author_urn}},
            timeout=30,
        )
        if not init.ok:
            raise RuntimeError(f"LinkedIn image init failed ({init.status_code}): {init.text[:300]}")
        val = init.json()["value"]
        upload_url = val["uploadUrl"]
        img_urn = val["image"]
        ctype = "image/jpeg" if image_path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
        up = requests.put(
            upload_url,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": ctype},
            data=image_path.read_bytes(),
            timeout=60,
        )
        if not up.ok:
            raise RuntimeError(f"LinkedIn image upload failed ({up.status_code}): {up.text[:300]}")
        return img_urn

    def _upload_video(self, video_path: Path) -> str:
        file_size = video_path.stat().st_size
        init = requests.post(
            "https://api.linkedin.com/rest/videos?action=initializeUpload",
            headers=self._rest_headers(),
            json={
                "initializeUploadRequest": {
                    "owner": self.author_urn,
                    "fileSizeBytes": file_size,
                    "uploadCaptions": False,
                    "uploadThumbnail": False,
                }
            },
            timeout=30,
        )
        if not init.ok:
            raise RuntimeError(f"LinkedIn video init failed ({init.status_code}): {init.text[:300]}")
        val = init.json()["value"]
        video_urn = val["video"]
        upload_instructions = val.get("uploadInstructions", [])
        upload_token = val.get("uploadToken", "")
        etags: list[str] = []

        with video_path.open("rb") as f:
            for part in upload_instructions:
                start = int(part["firstByte"])
                end = int(part["lastByte"])
                f.seek(start)
                chunk = f.read(end - start + 1)
                up = requests.put(
                    part["uploadUrl"],
                    headers={"Content-Type": "application/octet-stream"},
                    data=chunk,
                    timeout=180,
                )
                if not up.ok:
                    raise RuntimeError(f"LinkedIn video part upload failed ({up.status_code}): {up.text[:300]}")
                etag = up.headers.get("ETag") or up.headers.get("etag")
                if etag:
                    etags.append(etag)

        fin = requests.post(
            "https://api.linkedin.com/rest/videos?action=finalizeUpload",
            headers=self._rest_headers(),
            json={
                "finalizeUploadRequest": {
                    "video": video_urn,
                    "uploadToken": upload_token,
                    "uploadedPartIds": etags,
                }
            },
            timeout=30,
        )
        if not fin.ok:
            raise RuntimeError(f"LinkedIn video finalize failed ({fin.status_code}): {fin.text[:300]}")
        return video_urn

    def publish_post(self, caption: str, media_or_tags: Any = None, image_path: Path | None = None) -> str:
        if not self.token:
            raise RuntimeError("LINKEDIN_ACCESS_TOKEN eksik.")
        if not self.author_urn:
            raise RuntimeError("LINKEDIN_ORG_URN eksik (ornek: urn:li:organization:12345678).")

        text = caption.strip()
        media_path: Path | None = None

        if isinstance(media_or_tags, list):
            tags = " ".join(t if t.startswith("#") else f"#{t}" for t in media_or_tags if str(t).strip())
            if tags:
                text = (text + chr(10) + chr(10) + tags) if text else tags
            if image_path:
                media_path = Path(image_path)
        elif media_or_tags:
            media_path = Path(str(media_or_tags))
        elif image_path:
            media_path = Path(image_path)

        payload: dict[str, Any] = {
            "author": self.author_urn,
            "commentary": text,
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        if media_path and media_path.exists():
            ext = media_path.suffix.lower()
            if ext in {".mp4", ".mov", ".m4v", ".webm"}:
                vid_urn = self._upload_video(media_path)
                payload["content"] = {"media": {"title": media_path.stem[:80], "id": vid_urn}}
            elif ext in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
                img_urn = self._upload_image(media_path)
                payload["content"] = {"media": {"id": img_urn}}

        resp = requests.post(
            "https://api.linkedin.com/rest/posts",
            headers=self._rest_headers(),
            json=payload,
            timeout=60,
        )
        if not resp.ok:
            raise RuntimeError(f"LinkedIn post failed ({resp.status_code}): {resp.text[:400]}")
        return resp.headers.get("x-restli-id") or "published"

# === VELRIX AI OTONOM LINKEDIN MOTORU ===
import os
import json
import datetime
import urllib.request

STATE_FILE = "data/autopilot_daily_state.json"
TR_OFFSET = datetime.timedelta(hours=3)
BASE_MEDIA = "https://raw.githubusercontent.com/ceosdal/ai-growth-engine/main/media"

DAILY_SCHEDULE = [
    {"id": "p1_0915", "hour": 9,  "minute": 15, "type": "post"},
    {"id": "v1_1030", "hour": 10, "minute": 30, "type": "video"},
    {"id": "c1_1145", "hour": 11, "minute": 45, "type": "image"},
    {"id": "v2_1415", "hour": 14, "minute": 15, "type": "video"},
    {"id": "p2_1530", "hour": 15, "minute": 30, "type": "post"},
    {"id": "c2_1645", "hour": 16, "minute": 45, "type": "image"},
    {"id": "v3_1800", "hour": 18, "minute": 0,  "type": "video"},
    {"id": "c3_2030", "hour": 20, "minute": 30, "type": "image"},
    {"id": "v4_2130", "hour": 21, "minute": 30, "type": "video"},
]

CONTENT_POOL = {
    "post": [
        (
            "Bir üretim KOBİ’sinde makine parkuru ne kadar iyi olursa olsun, kârı asıl eriten şey çoğu zaman görünmeyen 3 kopukluktur:\n\n"
            "1. Revizyonun sahaya geç inmesi (eski çizimle basılan parçalar)\n"
            "2. Teklif hazırlarken geçen süre (alıcının başka tedarikçiye dönmesi)\n"
            "3. Sevkiyat ile muhasebe arasındaki veri farkı (ay sonunda kaybolan zaman)\n\n"
            "Bu üçü genelde 'çalışan hatası' sanılır. Oysa mesele, aynı işin bilgisinin Excel, e-posta ve WhatsApp arasında bölünmesidir.\n\n"
            "İş akışı tek ekranda toplandığında üretim hızı ve teklif dönüş süresi kendiliğinden iyileşir.\n"
            "Sizin işletmenizde en çok zaman kaybı teklif aşamasında mı, yoksa üretim takibinde mi yaşanıyor?\n\n"
            "#ÜretimYönetimi #Sanayi #KOBİ #OperasyonelVerimlilik #VelrixAI"
        ),
        (
            "Avrupa’daki bir satın almacının Türkiye’den tedarikçi seçerken baktığı ilk şey çoğu zaman en düşük fiyat değildir.\n"
            "İstikrarlı termin ve hızlı teknik dönüş kapasitesidir.\n\n"
            "Aynı teknik şartname 3 fabrikaya gider:\n"
            "• Biri 4 gün sonra eksik bir fiyat tablosuyla döner.\n"
            "• Diğeri 2 saat içinde geçmiş benzer işleri, kapasitesini ve net terminini paylaşır.\n\n"
            "Fiyat %5 yüksek olsa bile risk almak istemeyen satın almacı ikinci masaya oturur.\n"
            "İhracatta rekabet artık yalnızca atölyede değil, teklif ve süreç yönetiminde kazanılıyor.\n\n"
            "#İhracat #B2B #DışTicaret #TürkSanayisi #VelrixAI"
        ),
        (
            "Şirketiniz büyüdükçe sizin telefonunuz daha çok çalıyorsa, ortada bir ekip problemi değil; sistem eksikliği vardır.\n\n"
            "'Son revizyon hangisi?', 'Bu kalıp yetişiyor mu?', 'Sevkiyat cuma mı, pazartesi mi?'\n"
            "Bu sorular gün içinde hâlâ size geliyorsa, yönetiminiz strateji ve yeni pazar geliştirmeye değil günlük koordinasyona hapsolmuş demektir.\n\n"
            "Doğru kurgulanmış bir iş akışı, ekibin kendi işini şeffaf biçimde yürütmesini sağlar.\n\n"
            "#Yönetim #KOBİ #ÜretimPlanlama #Kurumsallaşma #VelrixAI"
        ),
    ],
    "image": [],
    "video": [
        {
            "media_url": f"{BASE_MEDIA}/v1_satinalma_darbogazi.mp4",
            "caption": (
                "Satın alma sürecindeki asıl maliyet, birim fiyattaki birkaç kuruşluk fark değildir.\n"
                "Teklif toplama, revizyon takibi ve onay beklerken kaybedilen günlerdir.\n\n"
                "Acil bir siparişte süreç e-posta ve telefon trafiğinde beklediğinde, üretim hattı da aynı hızda yavaşlar.\n"
                "Sizin ekibinizde satın alma onayları en çok hangi adımda tıkanıyor?\n\n"
                "#SatınAlma #ÜretimYönetimi #KOBİ #TedarikZinciri #VelrixAI"
            ),
        },
        {
            "media_url": f"{BASE_MEDIA}/v2_irsaliye_fatura.mp4",
            "caption": (
                "Ay sonunda muhasebe ile üretim sahasını karşı karşıya getiren o klasik tablo:\n"
                "Uyuşmayan irsaliye miktarı, eksik evrak ve 'bu sevkiyat hangi siparişe aitti?' sorusu.\n\n"
                "Sorun ekip dikkatsizliği değil; sahanın gördüğü veri ile ofisin gördüğü verinin aynı anda güncellenmemesi.\n"
                "Siparişten faturaya tek akış kurulduğunda ay sonu mutabakat süresi saatlerden dakikalara iner.\n\n"
                "#Üretim #Lojistik #Finans #KOBİ #VelrixAI"
            ),
        },
        {
            "media_url": f"{BASE_MEDIA}/v3_kalite_kontrol_rag.mp4",
            "caption": (
                "Kalite kontrolde bir hata çıktığında ilk sorulan soru genellikle 'kim yaptı?' olur.\n"
                "Oysa kârı koruyan asıl soru şudur: 'Bu teknik bilginin güncel hali sahaya neden zamanında ulaşmadı?'\n\n"
                "Geçmiş raporlara ve revizyonlara saniyeler içinde erişilemeyen her işletmede benzer hatalar tekrar eder.\n\n"
                "#KaliteKontrol #ÜretimTeknolojileri #Sanayi #VelrixAI"
            ),
        },
        {
            "media_url": f"{BASE_MEDIA}/v4_teknik_sartname.mp4",
            "caption": (
                "50 sayfalık bir teknik şartnameyi okuyup eksiksiz teklif hazırlamak kaç saatinizi alıyor?\n\n"
                "İhracatta ve büyük B2B alımlarda işi sadece en ucuz fiyat değil; şartnameyi en hızlı ve hatasız yanıtlayan tedarikçi alır.\n"
                "Gözden kaçan tek bir teknik madde, kârlı görünen bir siparişi zarara çevirebilir.\n\n"
                "#İhracat #B2B #TeknikŞartname #Sanayi #VelrixAI"
            ),
        },
        {
            "media_url": f"{BASE_MEDIA}/v5_vardiya_raporu.mp4",
            "caption": (
                "Vardiya değişiminde 'her şey yolunda' demek yetmez; hangi işin yüzde kaçta kaldığı ve neyin beklediği net olmalıdır.\n\n"
                "İlk vardiyanın sözlü notu ikinci vardiyaya eksik geçtiğinde, sabah yönetim masasında sürpriz gecikmeler birikir.\n"
                "Şeffaf devir teslim disiplini, kesintisiz üretimin en sade şartıdır.\n\n"
                "#VardiyaYönetimi #ÜretimPlanlama #KOBİ #VelrixAI"
            ),
        },
    ],
    "story": [],
}

def _load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"date": "", "done_slots": [], "indices": {"post": 0, "image": 0, "video": 0, "story": 0}}

def _save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def publish_next_scheduled_post():
    webhook_url = os.environ.get("LINKEDIN_WEBHOOK_URL") or "https://hook.eu1.make.com/ym443ctabx3d4yw5c638ac3o85o9xeo4"
    org_urn = os.environ.get("LINKEDIN_ORG_URN") or "urn:li:organization:129154192"

    now_tr = datetime.datetime.utcnow() + TR_OFFSET
    today_str = now_tr.strftime("%Y-%m-%d")
    current_minutes = now_tr.hour * 60 + now_tr.minute

    state = _load_state()
    if state.get("date") != today_str:
        state["date"] = today_str
        state["done_slots"] = []

    due_slot = None
    for slot in DAILY_SCHEDULE:
        slot_minutes = slot["hour"] * 60 + slot["minute"]
        if slot["id"] not in state["done_slots"] and 0 <= (current_minutes - slot_minutes) <= 45:
            due_slot = slot
            break

    if not due_slot:
        print(f"[ANALIZ] {now_tr.strftime('%H:%M')} TR - Su an paylasim yapilacak aktif bir slot yok.")
        return

    content_type = due_slot["type"]
    pool = CONTENT_POOL.get(content_type, [])

    if not pool:
        print(f"[BEKLEME] {due_slot['id']} ({content_type}) icin havuz bos.")
        state["done_slots"].append(due_slot["id"])
        _save_state(state)
        return

    idx = state["indices"].get(content_type, 0) % len(pool)
    item = pool[idx]
    caption = item if isinstance(item, str) else item.get("caption", "")
    media_url = "" if isinstance(item, str) else item.get("media_url", "")

    payload = {
        "caption": caption,
        "media_url": media_url,
        "type": content_type,
        "org_urn": org_urn,
        "slot_id": due_slot["id"],
    }

    print(f"[PAYLASIM] {now_tr.strftime('%H:%M')} TR | Slot: {due_slot['id']} | Tur: {content_type}")
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
        print(f"[SONUC] Webhook yaniti: {resp.status} - {body}")
        if 200 <= resp.status < 300:
            state["done_slots"].append(due_slot["id"])
            state["indices"][content_type] = idx + 1
            _save_state(state)
