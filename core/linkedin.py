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

# KURAL: Komisyon oranlari, gelir modeli ve gizli ticari detaylar ASLA paylasilmaz.
# Her icerik dogrudan uretim KOBI'lerinin gercek aci noktalarina dokunur.
# Remotion video veya carousel gorseli hazir oldugunda "type" alanini "video" veya "image" yapip
# "media_url" alanina herkese acik HTTPS linkini eklemek yeterlidir.
AUTOPILOT_POSTS = [
    {
        "slot": "Pazartesi-Sabah | Operasyon Gercegi",
        "type": "post",
        "media_url": "",
        "caption": (
            "Pazartesi sabahı fabrikada en pahalı 15 dakika hangisidir?\n\n"
            "Makinelerin ısınması değil.\n"
            "'Geçen hafta revize edilen siparişin son hali kimdeydi?' sorusunun cevabını WhatsApp gruplarında aramak.\n\n"
            "Bir üretim KOBİ’sinde sorun genellikle ekip ya da makine parkuru değildir.\n"
            "Sorun; ustanın, planlamanın ve patronun aynı gerçeğe farklı ekranlardan bakmasıdır.\n\n"
            "→ Excel bir yerde.\n"
            "→ Teknik çizim mailde.\n"
            "→ Termin bilgisi telefonda.\n\n"
            "Velrix AI’ı bu dağınıklığı tek bir sade ekranda toplamak için kurduk. Siparişten sevkiyata her adım netleştiğinde, üretim hızı kendiliğinden artar.\n\n"
            "Sizin fabrikanızda bilgi kopukluğu en çok hangi departmanda yaşanıyor?\n\n"
            "#ÜretimTeknolojileri #Sanayi40 #KOBİ #OperasyonelVerimlilik #VelrixAI"
        ),
    },
    {
        "slot": "Pazartesi-Ogle | Kaydirmali Akis (Carousel Metni)",
        "type": "post",
        "media_url": "",
        "caption": (
            "Bir üreticinin ihracat teklifini kaybetmesinin 3 sessiz sebebi (ve çoğu fiyatla ilgili bile değil):\n\n"
            "1️⃣ Geç dönüş:\n"
            "Avrupa’daki satın almacı 3 tedarikçiye yazar. İlk net ve teknik olarak tutarlı cevabı veren masada kalır.\n\n"
            "2️⃣ Belirsiz termin:\n"
            "'Tahminen 4 hafta' demek yerine üretim kapasitenize göre net tarih verememek güveni ilk günden zedeler.\n\n"
            "3️⃣ Dağınık takip:\n"
            "Numune, revizyon ve lojistik süreci tek merkezden yönetilmediğinde müşteri bir sonraki siparişte riske girmez.\n\n"
            "İyi ürün üretmek artık yalnızca giriş bileti.\n"
            "Siparişi kazandıran şey; hız, şeffaflık ve doğru alıcıyla zamanında eşleşmektir.\n\n"
            "Bu 3 maddeden hangisi sizin sektörünüzde en sık karşılaşılan problem?\n\n"
            "#İhracat #B2B #Sanayi #Üretim #VelrixAI"
        ),
    },
    {
        "slot": "Sali-Sabah | Global B2B Eslesme",
        "type": "post",
        "media_url": "",
        "caption": (
            "Avrupa’daki bir fabrika tam sizin ürettiğiniz parçayı Türkiye’de arıyor.\n"
            "Peki neden sizin kapınızı çalmıyor?\n\n"
            "Cevap basit: Çünkü teknik kapasitenizi ve üretim disiplininizi dijitalde doğru alıcının önüne koyacak bir eşleşme ağına bağlı değilsiniz.\n\n"
            "Yıllardır ihracat ya eski tanıdıklara ya da yılda bir kez gidilen fuarlara bırakıldı.\n"
            "Bugünse satın alma kararları veriye, hıza ve doğrulanmış eşleşmelere göre alınıyor.\n\n"
            "Velrix AI, hem fabrika içindeki üretim takibinizi düzenliyor hem de Türk üreticileri doğrudan yurt dışındaki aktif taleplerle buluşturuyor.\n\n"
            "Yeni pazarlara açılırken en çok nerede tıkanıyorsunuz: doğru alıcıya ulaşmakta mı, yoksa süreci yönetmekte mi?\n\n"
            "#DışTicaret #İhracat #B2B #TürkSanayisi #VelrixAI"
        ),
    },
    {
        "slot": "Sali-Ogle | Patron Gozuyle",
        "type": "post",
        "media_url": "",
        "caption": (
            "Bir fabrika patronunun en çok yorulduğu an, üretimin yoğun olduğu an değildir.\n"
            "Her şeyin kendisine sorulmak zorunda olduğu andır.\n\n"
            "• 'Bu müşteri özel iskonto istemişti, ne oldu?'\n"
            "• 'Bu işin kalıbı yetişiyor mu?'\n"
            "• 'Sevkiyat cuma mı, pazartesi mi?'\n\n"
            "Sistem yoksa, şirket büyüdükçe patronun yükü de aynı oranda büyür.\n"
            "Oysa doğru bir iş akışı (üretim için sadeleştirilmiş Yerli Jira mantığı) kurulduğunda, ekip kendi işini yönetir; patron ise büyümeye ve yeni müşteri bağlamaya odaklanır.\n\n"
            "Büyümek için daha çok çalışmak değil, daha net bir sistem kurmak gerekiyor.\n\n"
            "#Yönetim #KOBİ #Üretim #DijitalDönüşüm #VelrixAI"
        ),
    },
    {
        "slot": "Carsamba-Sabah | Sert Gercek",
        "type": "post",
        "media_url": "",
        "caption": (
            "Fuar standına harcanan bütçeyi düşünün.\n"
            "Uçuşlar, konaklama, kataloglar, 4 günlük yorgunluk...\n\n"
            "Dönüşte masada ne kalıyor?\n"
            "Genellikle yarısı artık aktif olmayan bir yığın kartvizit ve 'dönüş yapacağız' mailleri.\n\n"
            "Kartvizit toplama dönemi bitiyor.\n"
            "Artık kazanan üreticiler, 'kim alıcı olabilir?' diye arayanlar değil; aktif talebi olan global firmalarla doğrudan masaya oturanlar.\n\n"
            "Sizce 2027’de ihracat büyütmek için hangisi daha etkili: geleneksel fuarlar mı, yoksa veri odaklı B2B eşleşme mi?\n\n"
            "#İhracat #B2B #Fuar #DışTicaret #VelrixAI"
        ),
    },
    {
        "slot": "Persembe-Sabah | Remotion Video Kancasi (Metin Destekli)",
        "type": "post",
        "media_url": "",
        "caption": (
            "WhatsApp’tan gelen bir sesli mesajla üretim planı değiştiğinde ne olur?\n\n"
            "1. İlk vardiya haberdar olur.\n"
            "2. İkinci vardiya eski talimatla üretime devam eder.\n"
            "3. Cuma günü sevkiyatta sürpriz çıkar.\n\n"
            "Hatanın faturası sadece fire değil; kaybedilen müşteri güvenidir.\n\n"
            "Velrix AI, üretim sahasındaki tüm revizyonları, terminleri ve görevleri tek bir merkezde toplar.\n"
            "Kim neyi, ne zaman, hangi versiyonla üretecek? Tek bakışta net.\n\n"
            "Üretimde sıfır sürpriz isteyen ekipler için tasarlandı.\n\n"
            "#ÜretimYönetimi #KaliteKontrol #Sanayi40 #KOBİ #VelrixAI"
        ),
    },
    {
        "slot": "Cuma-Sabah | Haftalik Kontrol",
        "type": "post",
        "media_url": "",
        "caption": (
            "Haftayı kapatırken kendinize şu 3 soruyu sorun:\n\n"
            "1. Bu hafta kaç saatimiz iş üretmeye değil, bilgi aramaya gitti?\n"
            "2. Kapasitemiz boş kalmasın diye hangi yeni pazarlara veya alıcılara ulaştık?\n"
            "3. Önümüzdeki hafta hangi siparişin gecikme riski olduğunu bugünden görebiliyor muyuz?\n\n"
            "Bu üç soruya net cevap verebilen KOBİ’ler krizde de büyüyor.\n"
            "Veremeyenler ise her hafta aynı yangını söndürmek zorunda kalıyor.\n\n"
            "Üretim kapasitenizi daha verimli yönetmek ve global B2B eşleştirme ağıyla yeni fırsatlara açılmak için yorumdan ya da mesajdan sektörünüzü yazabilirsiniz.\n\n"
            "#KOBİ #Üretim #İhracat #Strateji #VelrixAI"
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

    print(f"Secilen slot: {post.get('slot', slot_index)}")
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Webhook yaniti: {resp.status} - {resp.read().decode('utf-8', errors='ignore')}")
