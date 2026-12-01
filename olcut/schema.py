# -*- coding: utf-8 -*-
"""OLCUT SOZLESMESI — her skor satiri BU semayla DOGAR.

`ir/schema` ile AYNI STATUDEDIR (CLAUDE.md Kural 7 · denetim E9).
Semasiz satir rapora GIREMEZ: `dogrula()` hata donerse satir yazilmaz.

NEDEN ZORLAYICI: bu haftanin dersi "en pahali hatalar okumada degil
OLCUTTE cikti" idi. Yakalanan kusurlar ve semanin hangi alani onlari
kapatiyor:

| olculmus kusur | kapatan alan |
|---|---|
| referansin kendisi fiziksel olarak imkansiz (3/9) | `referans.fiziksel_sinav` |
| olcut kendi cevabini girdi aliyor (totoloji, 2 vaka) | `etiket=SADAKAT` + `devir_kararina_girer` |
| supurme olcutu kuralin hedefiyle ayni (n=5 sahte tepe) | `esik.secim` + `esik.supurme` |
| payda sessizce daraliyor (panel 7/11 ↔ 4/12) | `payda_kaynagi` + `panel_surum`/`arsiv_surum` |
| ham yuzde yaniltiyor (cati kenari 5/30) | `basarisizlik_siniflari` zorunlulugu |
| ayni ad kaydi baska pafta turunde olculmus (ŞD-DUVAR) | `referans.pafta_turu` |

⚠ SINIF KUMESINE `CELISKI` EKLENDI (12 Agustos 2026, olcume dayali).
Mimari dokumanda kume {URETIM, OLCUT, AYIKLAMA, VERI-YOK,
REFERANS-GECERSIZ} idi. Sahada bir olcutun basarisizliklarinin
**9/30'u** "uc kanal ayrisiyor, hangisinin yanlis oldugu
BELIRLENEMIYOR" durumundaydi ve bunlari URETIM ya da OLCUT diye
etiketlemek OLCULMEMIS bir iddia olurdu. Sessiz secim yasagi (Kural 3)
siniflandirmada da gecerlidir.
"""

from dataclasses import dataclass, field, asdict
from typing import Optional

ETIKETLER = ("DOGRULUK", "SADAKAT", "KAPSAM-DISI")
SINIFLAR = ("URETIM", "OLCUT", "AYIKLAMA", "VERI-YOK",
            "REFERANS-GECERSIZ", "CELISKI", "ATFEDILEMEZ")
# ⚠ ATFEDILEMEZ (web Claude karari, 12 Agustos): "olcum, vakayi bir
# tarafa ATFEDEMIYOR" durumu PARALEL BIR SOZCUK olarak kalmamali —
# kanonik sinif olsun ki `esik_denetim` ve rapor araclari onu SAYSIN.
# Dogus vakasi: ayni cikti dosyasina N hucre eslendiginde hangisinin
# yazildigi bilinemiyordu; o 32 pafta "temiz" de "kusurlu" da degildi.
ESIK_SECIMI = ("plato", "fizik", "onkayit", "devralindi", "yok")
FIZIKSEL = ("gecti", "dustu", "sinanmadi")


@dataclass
class Referans:
    """Skorun karsi tarafi — NEREDEN geliyor, BAGIMSIZ mi, SINANDI mi."""
    kanal: str
    bagimsiz_mi: bool          # bizim uretimimizden bagimsiz mi (9.1)
    fiziksel_sinav: str        # gecti | dustu | sinanmadi   (9.4 / E1b)
    pafta_turu: str            # plan | kesit | cephe | cati | —  (E10)


@dataclass
class Esik:
    """Esik NASIL secildi — sezgiyle secilmis esik sozlesmeye giremez."""
    deger: Optional[float]
    birim: str
    secim: str                 # plato | fizik | onkayit | devralindi | yok
    supurme: list = field(default_factory=list)   # [[deger, skor], ...]
    gerekce: str = ""


@dataclass
class Skor:
    ad: str
    pay: int
    payda: int
    payda_kaynagi: str
    etiket: str
    # Ö2 (web Claude karari): "%85 NEYIN yuzdesi" sorusu satirda cevaplanir.
    # Bos birakilamaz; `olcut/metrikler.py` kaydiyla TUTMAK ZORUNDADIR —
    # tablo ile sema ayri ayri evrilmesin diye tek kaynak oradadir.
    payda_birimi: str = ""       # proje | oge | cizim | teslim
    # YON — esik mantigi "yuksek iyi" varsayar; kusur oranlarinda bu
    # TERSTIR. Yazilmazsa bir gun "kesme orani %18" satiri esikle
    # kiyaslanip "iyi" sanilir. (Ilk S2 kosusunda yakalandi.)
    yon: str = "yuksek_iyi"      # yuksek_iyi | dusuk_iyi
    # KAPSAM SURUMU (web Claude karari): oranin PAYDA BILESIMI degisince
    # eski deger yeniyle NAIF kiyaslanamaz. `celiski_orani` bugun %89
    # pafta kaydi uzerinden olculuyor; S3 dedektorleri dogunca ayni ad
    # BASKA bir kumeyi olcecek ve oran YUKSELECEK — bu gerileme DEGIL
    # kapsam genislemesidir. Etiket olmadan o gun "sistem bozuldu" diye
    # okunur.
    alan_kapsam_surumu: str = ""      # orn. "ir-v0.2/pafta-agirlikli"
    panel_surum: str = ""
    arsiv_surum: str = ""
    referans: Optional[Referans] = None
    esik: Optional[Esik] = None
    basarisizlik_siniflari: dict = field(default_factory=dict)
    bilesik_mi: bool = False           # H2: turetilmis degeri kiyasliyor mu
    bilesenler: list = field(default_factory=list)
    not_: str = ""

    # --- turetilen alanlar (dogrula() doldurur) ---
    devir_kararina_girer: bool = False
    siniflandirildi: bool = False

    def yuzde(self):
        return 100.0 * self.pay / self.payda if self.payda else None

    def dogrula(self):
        """Doner: (hatalar, uyarilar). Hata varsa satir YAZILMAZ."""
        h, u = [], []
        if self.payda is None or self.payda <= 0:
            h.append("PAYDASIZ SAYI YASAK (Kural 6) — payda > 0 olmali")
        if self.pay is None or self.pay < 0 or (self.payda and self.pay > self.payda):
            h.append(f"pay {self.pay} geçersiz (payda {self.payda})")
        if not self.payda_kaynagi:
            h.append("`payda_kaynagi` zorunlu — hangi küme sayıldı")
        if self.yon not in ("yuksek_iyi", "dusuk_iyi"):
            h.append(f"yon {self.yon!r} geçersiz; yuksek_iyi | dusuk_iyi")
        if self.etiket not in ETIKETLER:
            h.append(f"etiket {self.etiket!r} geçersiz; {ETIKETLER}")
        if not (self.panel_surum or self.arsiv_surum):
            h.append("panel_surum ya da arsiv_surum zorunlu (E7/E8) — "
                     "sürümsüz skor kıyaslanamaz")

        # --- Ö1/Ö2: KANONIK AD + PAYDA BIRIMI (tek kaynak: metrikler.py) ---
        from . import metrikler as MET
        kayit = MET.bilgi(self.ad)
        if kayit is None:
            h.append(f"`{self.ad}` KAYITLI METRIK DEĞİL — önce "
                     f"`olcut/metrikler.py`ye kaydet (Ö1: eşik tablosu ile "
                     f"ölçüm satırı AYNI adı kullanmalı)")
        else:
            if not self.payda_birimi:
                h.append(f"`payda_birimi` zorunlu (Ö2) — kayıtta "
                         f"{kayit['payda_birimi']!r}")
            elif self.payda_birimi != kayit["payda_birimi"]:
                h.append(f"payda_birimi {self.payda_birimi!r} ≠ kayıt "
                         f"{kayit['payda_birimi']!r} — tablo ile şema "
                         f"ayrışıyor")
            if self.payda_birimi == "oge" and not self.alan_kapsam_surumu:
                u.append("öğe bazlı oran `alan_kapsam_surumu` taşımalı — "
                         "kapsam değişince eski değerle NAİF kıyas yapılır")
            if self.payda_birimi == "oge" and not self.not_:
                u.append("öğe bazlı metrik: ortalama kötü projeleri gizler — "
                         "ikinci eşik (hiçbir projede < X) satırda yazılmalı")

        # --- DOGRULUK iddiasinin sartlari ---
        if self.etiket == "DOGRULUK":
            if self.referans is None:
                h.append("DOGRULUK etiketi REFERANS ister (9.1)")
            else:
                if not self.referans.bagimsiz_mi:
                    h.append("referans BAĞIMSIZ değil → etiket SADAKAT olmalı "
                             "(9.1 döngüsellik yasası)")
                if self.referans.fiziksel_sinav == "dustu":
                    h.append("referans fiziksel sınavı DÜŞTÜ → DOGRULUK "
                             "iddia edilemez (E1b)")
                if not self.referans.pafta_turu:
                    h.append("`referans.pafta_turu` zorunlu (E10 — ŞD-DUVAR)")

        # --- esik disiplini ---
        if self.esik is not None:
            if self.esik.secim not in ESIK_SECIMI:
                h.append(f"esik.secim {self.esik.secim!r} geçersiz; {ESIK_SECIMI}")
            if self.esik.secim == "plato" and len(self.esik.supurme) < 3:
                h.append("plato iddiası SÜPÜRME verisi ister (≥3 nokta) — §5")
            if self.esik.secim == "yok" and self.esik.deger is not None:
                h.append("eşik değeri var ama seçim yöntemi 'yok' — sezgiyle "
                         "konmuş eşik sözleşmeye giremez")

        # --- basarisizlik siniflandirmasi ---
        gecersiz = [k for k in self.basarisizlik_siniflari if k not in SINIFLAR]
        if gecersiz:
            h.append(f"tanımsız başarısızlık sınıfı: {gecersiz}; {SINIFLAR}")
        toplam = sum(self.basarisizlik_siniflari.values())
        kalan = (self.payda or 0) - (self.pay or 0)
        if self.basarisizlik_siniflari:
            if toplam != kalan:
                h.append(f"sınıf toplamı {toplam} ≠ başarısız sayısı {kalan} — "
                         "sınıflandırılmamış başarısızlık kalamaz (9.2/5)")
            self.siniflandirildi = True
        elif kalan > 0:
            u.append(f"{kalan} başarısızlık SINIFLANDIRILMADI — ham yüzde tek "
                     "başına yanıltıcıdır (9.2/5); satır devir kararına giremez")

        if self.bilesik_mi and not self.bilesenler:
            h.append("bileşik ölçüt BİLEŞENLERİNİ listelemeli (H2)")

        # --- devir kararina girebilir mi ---
        self.devir_kararina_girer = bool(
            not h and self.etiket == "DOGRULUK" and self.siniflandirildi
            and not self.bilesik_mi)
        if self.etiket == "SADAKAT":
            u.append("SADAKAT satırı devir kararına TEK BAŞINA giremez (E2)")
        return h, u

    def sozluk(self):
        d = asdict(self)
        d["yuzde"] = self.yuzde()
        return d


def yaz(skorlar, yol, baslik="SKOR TABLOSU"):
    """Dogrulanan satirlari JSON + MD olarak yazar. Doner: (yazilan, red)."""
    import json
    from pathlib import Path
    yol = Path(yol)
    yol.mkdir(parents=True, exist_ok=True)
    kabul, red = [], []
    L = [f"# {baslik}", "",
         "*(Her satır `olcut/schema.py` sözleşmesiyle doğdu; şemasız satır "
         "rapora giremez.)*", "",
         "| ölçüt | pay/payda | % | yön | etiket | referans | bağımsız | "
         "fiz.sınav | eşik | devir? |",
         "|---|---|---:|---|---|---|---|---|---|---|"]
    for s in skorlar:
        h, u = s.dogrula()
        if h:
            red.append((s.ad, h))
            continue
        kabul.append(s)
        r = s.referans
        L.append(
            f"| `{s.ad}` | {s.pay}/{s.payda} | {s.yuzde():.0f} | "
            f"{'↑' if s.yon == 'yuksek_iyi' else '↓ düşük iyi'} | {s.etiket} | "
            f"{(r.kanal if r else '—')} | {('evet' if r and r.bagimsiz_mi else '—')} | "
            f"{(r.fiziksel_sinav if r else '—')} | "
            f"{(f'{s.esik.deger} {s.esik.birim} ({s.esik.secim})' if s.esik and s.esik.deger is not None else '—')} | "
            f"{'EVET' if s.devir_kararina_girer else 'hayır'} |")
    L += ["", "## Başarısızlık sınıfları", "",
          "| ölçüt | " + " | ".join(SINIFLAR) + " |",
          "|---|" + "---|" * len(SINIFLAR)]
    for s in kabul:
        L.append(f"| `{s.ad}` | " + " | ".join(
            str(s.basarisizlik_siniflari.get(k, "—")) for k in SINIFLAR) + " |")
    # ⚠ IKI RED TURU AYRILIR (21 Agustos 2026).
    # Depoda BILEREK konmus negatif sinav vakalari var ("sozlesme
    # isiriyor mu"): `*_TOTOLOJI` ve `*_ESKI`. Bunlarin reddedilmesi
    # BEKLENEN sonuctur — sozlesme calisiyor demektir. Ama rapor
    # ikisini gercek kusurlarla AYNI listede gosterince yaniltiyordu:
    # 20 Agustos'ta bu iki satir "cozulmemis kusur" sanilip acik
    # sorular listesine yazildi. Ayrim artik ciktida.
    beklenen = [(a, h) for a, h in red
                if a.endswith("_TOTOLOJI") or a.endswith("_ESKI")]
    gercek = [(a, h) for a, h in red if (a, h) not in beklenen]
    if beklenen:
        L += ["", "## ✅ BEKLENEN RED — sözleşme ısırdı (negatif sınav)", "",
              "Bu satırlar **bilerek** bozuk konmuştur; reddedilmeleri "
              "sözleşmenin çalıştığının kanıtıdır. Kusur DEĞİLDİR.", ""]
        for ad, h in beklenen:
            L.append(f"- **`{ad}`**")
            for x in h:
                L.append(f"  - {x}")
    if gercek:
        L += ["", "## ⛔ REDDEDİLEN SATIRLAR (sözleşmeyi geçemedi)", ""]
        for ad, h in gercek:
            L.append(f"- **`{ad}`**")
            L += [f"  - {x}" for x in h]
    for s in kabul:
        _h, u = s.dogrula()
        if u:
            L += ["", f"### ⚠ `{s.ad}` uyarıları", ""] + [f"- {x}" for x in u]
    (yol / "skorlar.json").write_text(
        json.dumps([s.sozluk() for s in kabul], ensure_ascii=False, indent=1),
        encoding="utf-8")
    (yol / "SKORLAR.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return kabul, red
