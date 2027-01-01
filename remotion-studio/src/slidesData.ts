export interface SlideItem {
  tag: string;
  title: string;
  highlight?: string;
  subtitle?: string;
  cards?: { label: string; value: string; accent?: boolean }[];
  bullets?: string[];
  metric?: { value: string; label: string };
  footer: string;
}

export interface SeriesConfig {
  id: string;
  accent: string;
  accentGlow: string;
  slides: SlideItem[];
}

export const SERIES: SeriesConfig[] = [
  {
    id: "c01_v2",
    accent: "#A855F7",
    accentGlow: "rgba(168, 85, 247, 0.38)",
    slides: [
      {
        tag: "\u00dcRET\u0130M GER\u00c7E\u011e\u0130",
        title: "Fabrikan\u0131zda her ay 1 usta maa\u015f\u0131 tek bir klas\u00f6rde yan\u0131yor.",
        highlight: "1 usta maa\u015f\u0131",
        subtitle: "Kimse bilerek hata yapm\u0131yor. Ama eski revizyonla bas\u0131lan her parti, net k\u00e2r\u0131n\u0131zdan sessizce kesiliyor.",
        metric: { value: "%100", label: "\u00d6nlenebilir operasyonel fire" },
        footer: "Ka\u00e7a\u011f\u0131n kayna\u011f\u0131n\u0131 g\u00f6rmek i\u00e7in kayd\u0131r"
      },
      {
        tag: "GER\u00c7EK SENARYO",
        title: "Sal\u0131 14:20 \u2014 M\u00fc\u015fteri \u00f6l\u00e7\u00fc revizyonu atar.",
        cards: [
          { label: "SATI\u015e OF\u0130S\u0130", value: "Yeni teknik \u00e7izim mail kutusunda kal\u0131r." },
          { label: "GECE VARD\u0130YASI", value: "\u00dcretim hatt\u0131 pazartesi \u00e7\u0131kt\u0131s\u0131yla basmaya devam eder.", accent: true }
        ],
        footer: "Sabah ortaya \u00e7\u0131kan faturay\u0131 g\u00f6r"
      },
      {
        tag: "G\u0130ZL\u0130 FATURA",
        title: "400 par\u00e7a sabah \u00e7\u00f6pe gider.",
        highlight: "400 par\u00e7a",
        bullets: [
          "Hammadde ve kesim maliyeti an\u0131nda yanar",
          "Tezg\u00e2h saati bo\u015fa d\u00f6ner, cuma sevkiyat\u0131 sarkar",
          "Bu kay\u0131p muhasebede 'normal fire' diye gizlenir"
        ],
        footer: "Peki neden h\u00e2l\u00e2 \u00e7\u00f6z\u00fclm\u00fcyor?"
      },
      {
        tag: "NEDEN \u00c7\u00d6Z\u00dcLM\u00dcYOR?",
        title: "Excel ve WhatsApp ge\u00e7mi\u015fi tutar, hatay\u0131 durdurmaz.",
        cards: [
          { label: "KOPUK AKI\u015e", value: "Dosya mailde, onay WhatsApp'ta, stok ERP'de kald\u0131\u011f\u0131 s\u00fcrece ekip ayn\u0131 ekrana bakmaz." },
          { label: "ASIL SORUN", value: "Sorun usta de\u011fil; departmanlar aras\u0131ndaki kopuk bilgi ak\u0131\u015f\u0131d\u0131r.", accent: true }
        ],
        footer: "Do\u011fru sistem mimarisi nas\u0131l \u00e7al\u0131\u015f\u0131r?"
      },
      {
        tag: "S\u0130STEM M\u0130MAR\u0130S\u0130",
        title: "Tek ak\u0131\u015fta revizyon an\u0131nda sahaya iner.",
        bullets: [
          "G\u00fcncel \u00e7izim onayland\u0131\u011f\u0131 saniye eski versiyon kilitlenir",
          "Hangi tezg\u00e2h\u0131n hangi revizyonla \u00e7al\u0131\u015ft\u0131\u011f\u0131 tek ekrandan izlenir",
          "Hatal\u0131 \u00fcretim daha ilk par\u00e7ada durdurulur"
        ],
        footer: "Son slayt i\u00e7in kayd\u0131r"
      },
      {
        tag: "VELRIX AI",
        title: "Kay\u0131t tutan de\u011fil, k\u00e2r\u0131 koruyan altyap\u0131.",
        highlight: "k\u00e2r\u0131 koruyan",
        subtitle: "Sizin fabrikada en son revizyon hatas\u0131 ne zaman ya\u015fand\u0131? Yoruma yaz\u0131n veya \u00fcretim m\u00fcd\u00fcr\u00fcn\u00fczle payla\u015f\u0131n.",
        metric: { value: "VELRIX AI", label: "End\u00fcstriyel AI & Otomasyon Altyap\u0131s\u0131" },
        footer: "Kaydet \u2022 \u00dcretim M\u00fcd\u00fcr\u00fcne G\u00f6nder"
      }
    ]
  },
  {
    id: "c02_v2",
    accent: "#10B981",
    accentGlow: "rgba(16, 185, 129, 0.34)",
    slides: [
      {
        tag: "\u0130HRACAT & B2B",
        title: "Avrupa al\u0131c\u0131s\u0131 ayn\u0131 \u00fcr\u00fcn\u00fc neden %10 pahal\u0131ya al\u0131r?",
        highlight: "%10 pahal\u0131ya",
        subtitle: "Kalite fark\u0131ndan de\u011fil. Sizin teklifi haz\u0131rlad\u0131\u011f\u0131n\u0131z 4 g\u00fcnde, rakibiniz masay\u0131 \u00e7oktan kapat\u0131yor.",
        metric: { value: "2 SAAT", label: "B2B ihracatta masay\u0131 kapatan teklif h\u0131z\u0131" },
        footer: "2 saat kural\u0131n\u0131 g\u00f6rmek i\u00e7in kayd\u0131r"
      },
      {
        tag: "MASADAK\u0130 AN",
        title: "Al\u0131c\u0131 40 sayfal\u0131k teknik \u015fartname g\u00f6nderir.",
        cards: [
          { label: "1. FABR\u0130KA (4 G\u00dcN)", value: "Hammadde sorar, fasoncu arar, Excel toplar. D\u00f6nd\u00fc\u011f\u00fcnde karar verilmi\u015ftir." },
          { label: "2. FABR\u0130KA (2 SAAT)", value: "Ge\u00e7mi\u015f maliyet ve hat dolulu\u011funa bak\u0131p net fiyat + kesin termin verir.", accent: true }
        ],
        footer: "Al\u0131c\u0131 neden h\u0131zl\u0131 olan\u0131 se\u00e7er?"
      },
      {
        tag: "ALICI PS\u0130KOLOJ\u0130S\u0130",
        title: "B2B al\u0131c\u0131s\u0131 en ucuzu de\u011fil, risksizi se\u00e7er.",
        highlight: "risksizi se\u00e7er",
        bullets: [
          "Teklifi 4 g\u00fcnde veren tedarik\u00e7iye 6 ayl\u0131k hat emanet edilmez",
          "H\u0131z, Avrupa al\u0131c\u0131s\u0131n\u0131n g\u00f6z\u00fcnde do\u011frudan kurumsall\u0131k kan\u0131t\u0131d\u0131r",
          "Belirsiz termin, %10 fiyat avantaj\u0131n\u0131 an\u0131nda s\u0131f\u0131rlar"
        ],
        footer: "Fabrikadaki darbo\u011faz nerede?"
      },
      {
        tag: "DARBO\u011eAZ",
        title: "Bilgi ki\u015filerin haf\u0131zas\u0131nda kilitli.",
        cards: [
          { label: "DA\u011eINIK VER\u0130", value: "Eski teklifler mailde, fire oranlar\u0131 ustan\u0131n defterinde, kapasite Excel'de." },
          { label: "SONU\u00c7", value: "Her yeni ihracat talebinde tekerlek s\u0131f\u0131rdan icat edilir.", accent: true }
        ],
        footer: "Tek ekran avantaj\u0131 nedir?"
      },
      {
        tag: "TEK EKRAN AVANTAJI",
        title: "Kurumsal haf\u0131za teklifi saatlere indirir.",
        bullets: [
          "Benzer ge\u00e7mi\u015f i\u015fler ve ger\u00e7ekle\u015fen fireler saniyeler i\u00e7inde gelir",
          "G\u00fcncel hammadde fiyat\u0131 ve makine dolulu\u011fu tek ekranda birle\u015fir",
          "Teklif haz\u0131rlama s\u00fcresi %80 k\u0131sal\u0131r, hata pay\u0131 s\u0131f\u0131rlan\u0131r"
        ],
        footer: "Son slayt i\u00e7in kayd\u0131r"
      },
      {
        tag: "VELRIX AI",
        title: "\u0130hracatta h\u0131z, fiyat belirleme g\u00fcc\u00fcd\u00fcr.",
        highlight: "fiyat belirleme g\u00fcc\u00fcd\u00fcr",
        subtitle: "Sizin ekipte ortalama bir ihracat teklifi ka\u00e7 g\u00fcnde \u00e7\u0131k\u0131yor? \u0130hracat m\u00fcd\u00fcr\u00fcn\u00fczle payla\u015f\u0131n.",
        metric: { value: "VELRIX AI", label: "End\u00fcstriyel AI & Otomasyon Altyap\u0131s\u0131" },
        footer: "Kaydet \u2022 \u0130hracat Ekibine G\u00f6nder"
      }
    ]
  }
];