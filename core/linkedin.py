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
BASE_MEDIA = "https://cdn.jsdelivr.net/gh/ceosdal/ai-growth-engine@main/media"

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
        {
            "id": "post_01_excel_erp_korlugu",
            "caption": (
                "Fabrikan?zda Excel, WhatsApp ve ERP zaten var.\n"
                "Peki ay sonunda k?r?n?z neden h?l? g?r?nmeyen bir yerde eriyor?\n\n"
                "??nk? klasik yaz?l?mlar d?n olan? kaydeder.\n"
                "Ay?n 30?unda size 'ge?en ay ?u kadar fire verdik' raporunu g?sterir.\n\n"
                "Oysa para raporda de?il, ?? arac?n birbiriyle konu?mad??? o sessiz bo?lukta kaybolur:\n"
                "? Revize ?izim mailde kal?r, tezg?h eski ?izimle ?al???r.\n"
                "? Sat?n alma onay? WhatsApp?ta bekler, hat durur.\n"
                "? Sevkiyat ??kar, muhasebe 3 g?n sonra ??renir.\n\n"
                "Kay?t tutan sistemle k?r? koruyan sistem ayn? ?ey de?ildir.\n"
                "Sizin fabrikada bilgi en ?ok hangi iki birim aras?nda kopuyor?\n\n"
                "#?retimY?netimi #Sanayi #KOB? #OperasyonelVerimlilik #VelrixAI"
            ),
        },
        {
            "id": "post_02_ihracat_ilk_2_saat",
            "caption": (
                "Avrupa?daki bir sat?n almac? size teknik ?artname g?nderdi?inde\n"
                "ilk test etti?i ?ey fiyat?n?z de?il, h?z?n?z ve netli?inizdir.\n\n"
                "Ayn? g?n 3 tedarik?iye dosya gider:\n"
                "1. Tedarik?i: 'Ustaya sorup haftaya d?neyim' der.\n"
                "2. Tedarik?i: 4 g?n sonra eksik bir Excel tablosu atar.\n"
                "3. Tedarik?i: Ge?mi? benzer i?lerini, kapasitesini ve net terminini 2 saatte masaya koyar.\n\n"
                "Fiyat? %10 y?ksek olsa bile risk almak istemeyen al?c? 3. fabrikayla masaya oturur.\n"
                "?hracatta k?r marj?n? art?k sadece makine parkuru de?il, teklif h?z? belirliyor.\n\n"
                "#?hracat #B2B #D??Ticaret #T?rkSanayisi #VelrixAI"
            ),
        },
        {
            "id": "post_03_patronun_telefonu",
            "caption": (
                "?irketiniz b?y?d?k?e sizin telefonunuz daha ?ok ?al?yorsa\n"
                "b?y?m?yorsunuz; darbo?aza giriyorsunuz.\n\n"
                "'Son revizyon hangisiydi?'\n"
                "'Bu sipari? cuma yeti?iyor mu?'\n"
                "'Hangi m??teriye hangi fiyat verildi?'\n\n"
                "Bu sorular g?n i?inde h?l? size geliyorsa ortada bir ekip problemi yoktur.\n"
                "Ekibin kendi karar?n? g?venle verebilece?i tek bir ?effaf ak?? eksiktir.\n\n"
                "Patron g?nl?k yang?n s?nd?rmeyi b?rakt??? g?n ger?ek b?y?me ba?lar.\n\n"
                "#Y?netim #KOB? #?retimPlanlama #Kurumsalla?ma #VelrixAI"
            ),
        },
        {
            "id": "post_04_gizli_revizyon_maliyeti",
            "caption": (
                "Bir ?retim i?letmesinde y?lda bir makine paras?n? sessizce eriten tek sahne:\n\n"
                "Sal? sabah? m??teri mailden ?l?? revizyonu atar.\n"
                "Ofis bunu not al?r, ak?am WhatsApp grubuna yazar.\n"
                "Gece vardiyas? eski ?izimle 400 par?a ?retir.\n"
                "Cuma sevkiyatta fark edilir.\n\n"
                "Hata ne ustada ne planc?da.\n"
                "Hata, ayn? sipari?in 3 farkl? ekranda birbirinden habersiz ya?amas?.\n\n"
                "Sizde teknik revizyonlar ?retim sahas?na ka? dakikada ve hangi kanaldan iniyor?\n\n"
                "#?retim #KaliteY?netimi #Fabrika #Sanayi #VelrixAI"
            ),
        },
        {
            "id": "post_05_fuar_bagimliligi",
            "caption": (
                "T?rkiye?de d?nya standard?nda par?a ?reten y?zlerce fabrika\n"
                "h?l? y?lda bir gidilen fuara ve eski tan?d?klara ba?l? ihracat yap?yor.\n\n"
                "Oysa bug?n Avrupa?da aktif tedarik?i arayan al?c?lar?n ?o?u\n"
                "fuar beklemiyor; teknik kapasitesini net g?steren ve h?zl? yan?t veren ?reticiyi se?iyor.\n\n"
                "?yi ?r?n ?retmek art?k sadece masaya oturma bileti.\n"
                "As?l fark?, i?erideki ?retim disiplinini d??ar?da g?r?n?r ve h?zl? k?lanlar yarat?yor.\n\n"
                "#?hracat #?retim #B2BSat?? #Sanayi #VelrixAI"
            ),
        },
    ],
    "image": [
        {
            "id": "car_01_gizli_fire",
            "title": "Fabrikanızda Her Ay 1 Usta Maaşı Tek Bir Klasörde Yanıyor",
            "media_url": f"{BASE_MEDIA}/carousels/c01_v2_s01.png",
            "pdf_url": f"{BASE_MEDIA}/carousels/c01_v2.pdf",
            "media_urls": [
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s01.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s02.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s03.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s04.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s05.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c01_v2_s06.png"},
            ],
            "caption": (
                "Fabrikanızda her ay 1 usta maaşı, kimsenin görmediği tek bir klasörde yanıyor.\n\n"
                "Salı 14:20'de gelen ölçü revizyonu mailde kalıp gece vardiyasına geç indiğinde 400 parça sabah çöpe gider.\n"
                "Sorun usta değil; mail, WhatsApp ve ERP arasında kopan bilgi akışıdır.\n\n"
                "6 slaytlık analizi kaydırın, üretim müdürünüzle paylaşın.\n\n"
                "#ÜretimYönetimi #Fabrika #KOBİ #Sanayi #VelrixAI"
            ),
        },
        {
            "id": "car_02_ihracat_hiz",
            "title": "Avrupa Alıcısı Aynı Ürünü Neden %10 Pahalıya Alır?",
            "media_url": f"{BASE_MEDIA}/carousels/c02_v2_s01.png",
            "pdf_url": f"{BASE_MEDIA}/carousels/c02_v2.pdf",
            "media_urls": [
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s01.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s02.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s03.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s04.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s05.png"},
                {"media_type": "IMAGE", "image_url": f"{BASE_MEDIA}/carousels/c02_v2_s06.png"},
            ],
            "caption": (
                "Avrupa alıcısı aynı ürünü neden %10 pahalıya alır?\n\n"
                "Kalite farkından değil. 40 sayfalık şartnameye 4 günde dönen değil, 2 saatte net fiyat ve kesin termin veren üretici masayı kapatır.\n"
                "İhracatta hız, doğrudan fiyat belirleme gücüdür.\n\n"
                "6 slaytlık kuralı kaydırın, ihracat ekibinizle paylaşın.\n\n"
                "#İhracat #B2B #DışTicaret #TürkSanayisi #VelrixAI"
            ),
        },
    ],
    "video": [
        {
            "id": "vid_01_satinalma_darbogazi",
            "media_url": f"{BASE_MEDIA}/v1_satinalma_darbogazi.mp4",
            "caption": (
                "Sat?n almadaki en b?y?k kay?p birim fiyattaki birka? kuru? de?ildir.\n"
                "Teklif toplarken, revizyon ararken ve onay beklerken kaybedilen g?nlerdir.\n\n"
                "Sipari? s?reci mail ve telefon aras?nda bekledi?inde, ?retim hatt? da ayn? h?zda para yakar.\n"
                "K?r? koruyan ?ey daha ?ok ?al??mak de?il, onay ve tedarik ak???n? tek ekranda netle?tirmektir.\n\n"
                "Sizin ekibinizde sat?n alma en ?ok hangi ad?mda bekliyor?\n\n"
                "#Sat?nAlma #TedarikZinciri #?retimY?netimi #KOB? #VelrixAI"
            ),
        },
        {
            "id": "vid_02_irsaliye_fatura",
            "media_url": f"{BASE_MEDIA}/v2_irsaliye_fatura.mp4",
            "caption": (
                "Ay sonunda muhasebe ile ?retim sahas?n? kar?? kar??ya getiren o klasik tablo:\n"
                "Uyu?mayan irsaliye, eksik evrak ve 'bu sevkiyat hangi sipari?e aitti?' krizi.\n\n"
                "Sorun ekip hatas? de?il; sahan?n g?rd??? veri ile ofisin g?rd??? verinin ayn? anda g?ncellenmemesi.\n"
                "Sipari?ten faturaya tek ak?? kuruldu?unda, g?nler s?ren mutabakat dakikalara iner.\n\n"
                "#Lojistik #Finans #?retim #KOB? #VelrixAI"
            ),
        },
        {
            "id": "vid_03_kalite_kontrol_rag",
            "media_url": f"{BASE_MEDIA}/v3_kalite_kontrol_rag.mp4",
            "caption": (
                "Kalite kontrolde bir hata ??kt???nda ilk soru genelde 'kim yapt??' olur.\n"
                "Oysa k?r? kurtaran soru ?udur: 'Bu bilginin g?ncel hali sahaya neden ula?mad??'\n\n"
                "Ge?mi? raporlara, toleranslara ve revizyonlara saniyeler i?inde ula??lamayan her fabrikada ayn? fire tekrar eder.\n"
                "Kurumsal haf?za ki?ilerin telefonunda de?il, sistemde durmal?d?r.\n\n"
                "#KaliteKontrol #?retimTeknolojileri #Sanayi #VelrixAI"
            ),
        },
        {
            "id": "vid_04_teknik_sartname",
            "media_url": f"{BASE_MEDIA}/v4_teknik_sartname.mp4",
            "caption": (
                "50 sayfal?k bir teknik ?artnameyi okuyup hatas?z teklif ??karmak ka? saatinizi al?yor?\n\n"
                "B?y?k B2B ihalelerde ve ihracatta sipari?i sadece en ucuz fiyat de?il;\n"
                "?artnameyi en h?zl? ve tek bir maddeyi bile atlamadan yan?tlayan ?retici kazan?r.\n\n"
                "G?zden ka?an tek bir teknik detay, k?rl? g?r?nen i?i zarara ?evirebilir.\n\n"
                "#?hracat #Teknik?artname #B2B #Sanayi #VelrixAI"
            ),
        },
        {
            "id": "vid_05_vardiya_raporu",
            "media_url": f"{BASE_MEDIA}/v5_vardiya_raporu.mp4",
            "caption": (
                "Vardiya de?i?iminde 'her ?ey yolunda' demek yetmez.\n"
                "Hangi i?in y?zde ka?ta kald??? ve neyin bekledi?i net olmal?d?r.\n\n"
                "?lk vardiyan?n s?zl? notu ikinci vardiyaya eksik ge?ti?inde, sabah masan?zda s?rpriz gecikmeler birikir.\n"
                "Kesintisiz ?retimin s?rr? uzun toplant?lar de?il, net ve ?effaf devir teslimdir.\n\n"
                "#VardiyaY?netimi #?retimPlanlama #Fabrika #KOB? #VelrixAI"
            ),
        },
        {
            "id": "vid_06_excel_erp_korlugu",
            "media_url": f"{BASE_MEDIA}/v6_excel_erp_korlugu.mp4",
            "caption": (
                "Fabrikan?zda Excel, WhatsApp ve ERP zaten var. Peki ay sonunda k?r?n?z neden h?l? eriyor?\n\n"
                "??nk? klasik yaz?l?mlar sadece ge?mi?i kaydeder.\n"
                "Revizyon mailde, onay WhatsApp?ta, irsaliye ERP?de kald???nda arada her ay ciddi zaman ve fire kaybolur.\n\n"
                "Kay?t tutan sistemle k?r? koruyan sistem ayn? ?ey de?ildir.\n\n"
                "#?retimY?netimi #ERP #KOB? #Sanayi #VelrixAI"
            ),
        },
        {
            "id": "vid_07_ihracat_2_saat",
            "media_url": f"{BASE_MEDIA}/v7_ihracat_2_saat.mp4",
            "caption": (
                "Ayn? ?r?n? ?reten iki fabrikadan biri neden Avrupa?ya %10 daha pahal?ya satabiliyor?\n\n"
                "Kalite fark?ndan de?il. Al?c? 40 sayfal?k teknik ?artnameyi att???nda biri 4 g?n elle maliyet ??kar?r;\n"
                "di?eri ge?mi? verisi ve kapasitesi tek ekranda oldu?u i?in 2 saatte net, hatas?z teklifle masaya oturur.\n\n"
                "?hracatta h?zl? ve net olan, fiyat? belirler.\n\n"
                "#?hracat #B2B #D??Ticaret #T?rkSanayisi #VelrixAI"
            ),
        },
        {
            "id": "vid_08_patronun_telefonu",
            "media_url": f"{BASE_MEDIA}/v8_patronun_telefonu.mp4",
            "caption": (
                "?irketiniz b?y?d?k?e sizin telefonunuz daha ?ok ?al?yorsa, ortada bir ekip problemi de?il sistem eksikli?i vard?r.\n\n"
                "?Son revizyon hangisi??, ?Bu sipari? cuma yeti?iyor mu?? sorular? h?l? size geliyorsa\n"
                "y?netiminiz yeni pazar geli?tirmeye de?il g?nl?k yang?n s?nd?rmeye hapsolmu? demektir.\n\n"
                "?effaf bir i? ak??? kuruldu?unda patron stratejiye, ekip ?retime odaklan?r.\n\n"
                "#Y?netim #KOB? #?retimPlanlama #Kurumsalla?ma #VelrixAI"
            ),
        },
    ],
    "story": [],
}

def _load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("published_ids", [])
                data.setdefault("done_slots", [])
                return data
        except Exception:
            pass
    return {"date": "", "done_slots": [], "published_ids": []}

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
    published_ids = set(state.get("published_ids", []))
    remaining = [item for item in pool if item["id"] not in published_ids]

    if not remaining:
        print(f"[HAVUZ DOLDU] {due_slot['id']} ({content_type}) icin yayinlanmamis yeni icerik kalmadi. Tekrar yapilmayacak.")
        state["done_slots"].append(due_slot["id"])
        _save_state(state)
        return

    item = remaining[0]
    payload = {
        "caption": item.get("caption", ""),
        "media_url": item.get("media_url", ""),
        "media_urls": item.get("media_urls", []),
        "pdf_url": item.get("pdf_url", ""),
        "title": (item.get("title") or item.get("caption", "").splitlines()[0])[:95],
        "type": content_type,
        "org_urn": org_urn,
        "slot_id": due_slot["id"],
        "content_id": item["id"],
    }

    print(f"[PAYLASIM] {now_tr.strftime('%H:%M')} TR | Slot: {due_slot['id']} | ID: {item['id']}")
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
            state["published_ids"].append(item["id"])
            _save_state(state)
