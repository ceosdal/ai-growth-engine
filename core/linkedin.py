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

AUTOPILOT_POSTS = [
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Bir üretim KOBİ’si yılda ortalama kaç saatini 'Bu sipariş nerede?' diye arayarak kaybediyor?\n\n"
            "WhatsApp gruplarında kaybolan revizyonlar, birbirini tutmayan Excel tabloları ve kaçan terminler...\n"
            "Sorun ekibinizin yavaş olması değil; üretim sahasıyla patronun aynı ekranı görmemesi.\n\n"
            "Velrix AI'ı tam olarak bu yüzden üretim KOBİ’leri için 'Yerli Jira' olarak konumlandırdık. "
            "Siparişten sevkiyata her adımı tek merkezden yönetin, kaosu bitirin.\n\n"
            "Sizce fabrikanızda en çok zamanı hangi takip süreci alıyor? Yorumlarda konuşalım.\n\n"
            "#ÜretimTeknolojileri #Sanayi40 #KOBİ #DijitalDönüşüm #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Avrupa'daki alıcı Türkiye'de üretici arıyor ama neden sizin kapınızı çalmıyor?\n\n"
            "Çünkü çoğu KOBİ hâlâ sadece eski referanslarla ve yıllık fuar bütçeleriyle müşteri bulmaya çalışıyor.\n"
            "Oysa doğru üreticiyle doğru global alıcıyı buluşturmak bir şans değil, veri işi.\n\n"
            "Velrix AI sadece içerideki operasyonunuzu (Yerli Jira) düzene sokmaz; "
            "yurt dışındaki üretim taleplerini Türkiye'deki doğru fabrikayla eşleştirir. "
            "Sabit risk yok, sadece gerçekleşen iş üzerinden %5–%8 komisyon modeli.\n\n"
            "İhracatta sizin önünüzdeki en büyük engel ne: alıcıya ulaşmak mı, süreci yönetmek mi?\n\n"
            "#İhracat #B2B #Sanayi #Üretim #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Yurt dışına fuara gitmek için 15.000€ harcıyorsunuz ama dönüşte elinizde takip edeceğiniz tek bir aktif talep kalmıyor.\n\n"
            "Kartvizit toplama devri kapandı. Artık karar vericiler, teknik kapasitesi net ve "
            "sürecini şeffaf yöneten üreticilerle doğrudan eşleşmek istiyor.\n\n"
            "Velrix AI ile hem içerideki termin güvenilirliğinizi artırın hem de global B2B eşleştirme ağıyla "
            "doğrudan ihracat taleplerine bağlanın.\n\n"
            "Sizce bugün bir üretici için hangisi daha kritik: fuarlar mı, yoksa doğrudan B2B eşleşme mi?\n\n"
            "#İhracat #DışTicaret #B2B #KOBİ #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Komisyonlu ihracat modeli neden sabit yazılım/danışmanlık ücretinden daha güvenli?\n\n"
            "Klasik ajanslar ve danışmanlar sizden her ay sabit ücret alır; satış olsa da olmasa da fatura kesilir.\n"
            "Biz aynı masada oturuyoruz: Velrix AI global alıcıyı ve Türk üreticiyi eşleştirir, "
            "süreç sağlıklı ilerler ve yalnızca sonuç olduğunda %5–%8 komisyon alırız.\n\n"
            "Kazan-kazan mantığıyla büyümek isteyen üretim KOBİ’leriyle tanışmaya hazırız. "
            "DM'den veya yorumdan sektörünüzü yazabilirsiniz.\n\n"
            "#Üretim #Sanayi40 #İhracat #B2B #VelrixAI"
        ),
    },
]

def publish_next_scheduled_post():
    webhook_url = os.environ.get("LINKEDIN_WEBHOOK_URL") or "https://hook.eu1.make.com/ym443ctabx3d4yw5c638ac3o85o9xeo4"
    org_urn = os.environ.get("LINKEDIN_ORG_URN") or "urn:li:organization:129154192"

    # Güne ve saate göre sırayla farklı bir içerik seç (tekrarsız döngü)
    now = datetime.datetime.utcnow()
    slot_index = (now.timetuple().tm_yday * 2 + (1 if now.hour >= 12 else 0)) % len(AUTOPILOT_POSTS)
    post = AUTOPILOT_POSTS[slot_index]

    # Story türünü güvenlik amaçlı her zaman ele
    if post.get("type", "").lower() == "story":
        print("Story icerigi atlandi.")
        return

    payload = {
        "caption": post["caption"],
        "media_url": post.get("media_url", ""),
        "type": post.get("type", "post"),
        "org_urn": org_urn,
    }

    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Webhook yaniti: {resp.status} - {resp.read().decode('utf-8', errors='ignore')}")

# === VELRIX AI OTONOM LINKEDIN MOTORU ===
import os
import json
import datetime
import urllib.request

# NOT: Komisyon oranlari (%5-%8), gelir modeli ve gizli ticari detaylar ASLA metinlerde yer almaz.
# Gorsel/video icin kendi Remotion veya barindirma URL'lerini media_url alanina ekleyebilirsin.
AUTOPILOT_POSTS = [
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Bir üretim KOBİ’si yılda ortalama kaç saatini 'Bu sipariş nerede?' diye arayarak kaybediyor?\n\n"
            "WhatsApp gruplarında kaybolan revizyonlar, birbirini tutmayan Excel tabloları ve kaçan terminler...\n"
            "Sorun ekibinizin yavaş olması değil; üretim sahasıyla yönetimin aynı ekranı görmemesi.\n\n"
            "Velrix AI ile siparişten sevkiyata her adımı tek merkezde toplayın, operasyonel kaosu bitirin.\n\n"
            "Sizin fabrikanızda en çok zamanı hangi takip süreci alıyor? Yorumlarda konuşalım.\n\n"
            "#ÜretimTeknolojileri #Sanayi40 #KOBİ #DijitalDönüşüm #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Avrupa'daki alıcı Türkiye'de güvenilir üretici arıyor ama neden sizin kapınızı çalmıyor?\n\n"
            "Çünkü çoğu KOBİ hâlâ sadece eski referanslarla ve yıllık fuar bütçeleriyle yeni pazarlara ulaşmaya çalışıyor.\n"
            "Oysa doğru üreticiyle doğru global talebi buluşturmak bir şans değil, veri ve güven işi.\n\n"
            "Velrix AI yalnızca içerideki üretim operasyonunuzu hızlandırmaz; global B2B eşleştirme ağıyla "
            "üretiminizi dünya pazarındaki doğru alıcılarla buluşturur.\n\n"
            "İhracatta önünüzdeki en büyük engel hangisi: doğru alıcıya ulaşmak mı, süreci yönetmek mi?\n\n"
            "#İhracat #B2B #Sanayi #Üretim #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Yurt dışına fuara gitmek için ciddi bütçeler harcıyorsunuz ama dönüşte elinizde aktif tek bir talep kalmıyor.\n\n"
            "Kartvizit toplama devri kapandı. Artık global karar vericiler, teknik kapasitesi net ve "
            "sürecini şeffaf yöneten üreticilerle doğrudan eşleşmek istiyor.\n\n"
            "Velrix AI ile hem içerideki termin güvenilirliğinizi artırın hem de doğrudan ihracat taleplerine bağlanın.\n\n"
            "Sizce bugün bir üretici için hangisi daha kritik: fuarlar mı, yoksa doğrudan B2B eşleşme mi?\n\n"
            "#İhracat #DışTicaret #B2B #KOBİ #VelrixAI"
        ),
    },
    {
        "type": "post",
        "media_url": "",
        "caption": (
            "Üretimde hız tek başına yetmez; görünürlük ve güven yoksa en kaliteli ürün bile rafta bekler.\n\n"
            "Hem fabrika içindeki iş akışlarını tek ekranda yönetmek hem de yurt dışından gelen doğrudan "
            "üretim taleplerini zamanında karşılamak isteyen KOBİ’ler için yeni bir dönem başlıyor.\n\n"
            "Üretim kapasitenizi büyütmeye ve global ağımıza katılmaya hazır mısınız? "
            "DM'den veya yorumdan sektörünüzü yazabilirsiniz.\n\n"
            "#Üretim #Sanayi40 #İhracat #B2B #VelrixAI"
        ),
    },
    # Kaydırmalı (Image) veya Video paylaşımları için hazır şablonlar:
    # {
    #     "type": "image",  # veya "video"
    #     "media_url": "https://SENIN-HERKESE-ACIK-GORSEL-VEYA-VIDEO-LINKIN.mp4",
    #     "caption": "WhatsApp -> Excel -> Velrix AI: Üretimde kaosu bitiren 3 adım. #Sanayi40 #VelrixAI"
    # },
]

def publish_next_scheduled_post():
    webhook_url = os.environ.get("LINKEDIN_WEBHOOK_URL") or "https://hook.eu1.make.com/ym443ctabx3d4yw5c638ac3o85o9xeo4"
    org_urn = os.environ.get("LINKEDIN_ORG_URN") or "urn:li:organization:129154192"

    # Güne ve saate göre sırayla farklı bir içerik seç (tekrarsız döngü)
    now = datetime.datetime.utcnow()
    slot_index = (now.timetuple().tm_yday * 2 + (1 if now.hour >= 12 else 0)) % len(AUTOPILOT_POSTS)
    post = AUTOPILOT_POSTS[slot_index]

    # Story türünü güvenlik amaçlı her zaman ele
    if post.get("type", "").lower() == "story":
        print("Story icerigi atlandi.")
        return

    payload = {
        "caption": post["caption"],
        "media_url": post.get("media_url", ""),
        "type": post.get("type", "post"),
        "org_urn": org_urn,
    }

    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Webhook yaniti: {resp.status} - {resp.read().decode('utf-8', errors='ignore')}")
