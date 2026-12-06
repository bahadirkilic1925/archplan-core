"""Eski okuyucu sözlüğü → Bina Modeli v3 + sorular. Sessiz varsayılan yok: eksik → Soru."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml

from algi.a1.dis_hat import dis_hat, yaml_oku
from algi.a1.geometri_cevir import Cerceve, bolge_mahal, bosluk_prizma, govde_prizma, kolon_prizma, kova_prizma
from bina.geometri.birlesme import seat_wall_ends
from bina.geometri.cokgen import birlesim, shapely_e
from bina.sema import Bina, Bosluk, Cokgen, Duvar, Kat, Kolon, Merdiven, Meta, Nokta2, Prizma, Riht, Soru

RISER_MM = (140.0, 220.0)   # physical plausibility of storey height / riser count; outside it the flight is a question


def proje_oku(yaml_yolu) -> dict:
    p = Path(yaml_yolu) if yaml_yolu else None
    if not p or not p.exists():
        return {}
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out = {k: d[k] for k in ("kat_yuksekligi", "subasman", "cati_egimi", "sacak_genisligi", "sacak", "cati_tipi", "doseme_kalinligi")
           if k in d and d[k] is not None}
    if isinstance(d.get("kat_kotlari"), dict):
        out["kat_kotlari"] = {int(k): float(v) for k, v in d["kat_kotlari"].items() if v is not None}
    k = d.get("kademe")
    if k is not None:   # var/yok, evet/hayır, true/false
        out["kademe"] = bool(k) if isinstance(k, bool) else str(k).strip().lower() in ("var", "evet", "true", "1", "kademeli")
    return out


def _deger(x):
    return x.get("deger") if isinstance(x, dict) else x


def _meta(kaynak="cizili", guven="DOGRULANDI", yuzey=None, kanit=()):
    return Meta(kaynak=kaynak, guven=guven, yuzey=yuzey, kanit=[str(k) for k in kanit])


def _kat_no_coz(katlar: list[dict], sorular: list[Soru]) -> list[int]:
    nolar = [k.get("kat_no") for k in katlar]
    bilinen = [n for n in nolar if n is not None]
    out = []
    for k, n in zip(katlar, nolar):
        if n is None:
            n = (max(bilinen) + 1) if bilinen else 0
            bilinen.append(n)
            sorular.append(Soru(nerede=k.get("pafta_adi") or k.get("kimlik_on") or "?", ne="kat numarası",
                                ayrinti=f"sembolik kat ('N. KAT'); geçici {n} verildi, kaç kez tekrar ettiği bilinmiyor"))
        out.append(int(n))
    return out


def _gecerli(elemanlar: list, kat_no: int, sorular: list[Soru], taban=lambda e: e.prizma.taban) -> list:
    """Elements whose base is a valid polygon of positive area; each other one becomes a question (G4)."""
    from shapely.validation import explain_validity
    kalan = []
    for e in elemanlar:
        g = shapely_e(taban(e))
        if g.is_valid and g.area > 0:
            kalan.append(e)
        else:
            sorular.append(Soru(nerede=f"kat{kat_no}:{e.id}", ne="geçersiz taban",
                                ayrinti=f"{explain_validity(g)}, alan {g.area:.0f} mm²; eleman modellenmedi"))
    return kalan


def cevir(d: dict, proje: dict | None = None, ad: str = "") -> tuple[Bina | None, list[Soru]]:
    sorular: list[Soru] = []
    proje = proje or {}
    birim_metre = float(d.get("birim_metre") or 0) or None
    if not birim_metre:
        sorular.append(Soru(nerede="bina", ne="birim", ayrinti="birim_metre yok"))
        return None, sorular
    olcek = 1000.0 / birim_metre
    kurallar = yaml_oku()
    katlar_eski = sorted(d.get("kat") or [],
                         key=lambda k: (k.get("kat_no") is None, k.get("kat_no") if k.get("kat_no") is not None else 0))
    nolar = _kat_no_coz(katlar_eski, sorular)
    paftalar = {_deger(p.get("kat_no")): p for p in (d.get("pafta") or [])}
    # Pafta sızıntısı onarımı (tasarım kuralı: kolonlar devam etmeli) — eski okuyucunun kat sözlükleri üzerinde, dış hattan ÖNCE
    from algi.a1.pafta_onarim import onar as _pafta_onar
    o_sorular, _devirler = _pafta_onar(d, float(kurallar.get("kolon_izi_pay_mm", 150.0)) / olcek)
    sorular.extend(o_sorular)
    katlar: list[Kat] = []
    engel = False
    for k, no in zip(katlar_eski, nolar):
        kimlik = k.get("kimlik_on") or f"K{no}"
        ot = _deger(k.get("oteleme"))
        if ot is None:
            sorular.append(Soru(nerede=kimlik, ne="kat ötelemesi", ayrinti="kolon çapasıyla hizalanamadı"))
            engel = True
            continue
        kot_m = _deger(k.get("kot_m"))
        yuk_m = _deger(k.get("yukseklik_m"))
        kot_guven = "DOGRULANDI"
        kotlar = proje.get("kat_kotlari") or {}
        if yuk_m is None:
            if no in kotlar and (no + 1) in kotlar:
                yuk_m = kotlar[no + 1] - kotlar[no]          # beyan edilen kotlardan
            else:
                yuk_m = proje.get("kat_yuksekligi")
        if kot_m is None and no in kotlar:
            kot_m = kotlar[no]                               # proje.yaml kat başına kot (beyan/ölçülmüş)
        if kot_m is None and yuk_m is not None and "subasman" in proje:
            kot_m = float(proje["subasman"]) + no * float(yuk_m)
        if kot_m is None and yuk_m is not None:
            # kural 3: subasman bilinmiyor → zemin 0 ile GEÇİCİ, İŞARETLİ (ÇELİŞKİ) + soru. Sessiz değil.
            kot_m = no * float(yuk_m)
            kot_guven = "CELISKI"
            sorular.append(Soru(nerede=kimlik, ne="subasman",
                                ayrinti="zemin kat kotu/subasman bilinmiyor; kat kotu GEÇİCİ (zemin=0) ve işaretli"))
        if kot_m is None or yuk_m is None:
            sorular.append(Soru(nerede=kimlik, ne="kat kotu",
                                ayrinti="planda kot yazısı yok, proje.yaml'da kat_yuksekligi/subasman/kat_kotlari yok"))
            engel = True
            continue
        c = Cerceve(olcek_mm=olcek, oteleme=(float(ot[0]), float(ot[1])))
        z0, yuk = float(kot_m) * 1000.0, float(yuk_m) * 1000.0
        duvarlar, govde_prizmalar = [], []
        govdeler = [g for g in (k.get("duvar_govde") or []) if g.get("cizgiler")]
        uclar = [(l[0], l[1]) for g in govdeler for l in g["cizgiler"]] + [(l[2], l[3]) for g in govdeler for l in g["cizgiler"]]
        ic_nokta = (sum(x for x, _ in uclar) / len(uclar), sum(y for _, y in uclar) / len(uclar)) if uclar else None  # çizim birimi
        for g in govdeler:
            sivali, kaba = govde_prizma(g, c, z0, yuk, ic_nokta=ic_nokta)
            did = f"kat{no}-duvar-{g['kimlik']}"
            duvarlar.append(Duvar(id=did, prizma=sivali, kaba_prizma=kaba, kalinlik=float(g["kalinlik_cm"]) * olcek,
                                  meta=_meta(g.get("kaynak") or "cizili", "DOGRULANDI", "sivali", [g["kimlik"]])))
            govde_prizmalar.append((did, sivali))
        kolonlar = [Kolon(id=f"kat{no}-kolon-{ko['kimlik']}", prizma=kolon_prizma(ko, c, z0, yuk),
                          meta=_meta(ko.get("kaynak") or "cizili", "TAHMIN" if ko.get("supheli") else "DOGRULANDI",
                                     "kaba_yapi", ko.get("kanit") or []))
                   for ko in (k.get("kolon") or [])]
        # V6: wall ends seated on the column / wall they stop at, so the wall union closes every room
        oturan, _ = seat_wall_ends([shapely_e(dv.prizma.taban) for dv in duvarlar],
                                   [shapely_e(ko.prizma.taban) for ko in kolonlar])
        for i, (dv, g) in enumerate(zip(duvarlar, oturan)):
            if not g.equals_exact(shapely_e(dv.prizma.taban), 0.0):
                dv.prizma = Prizma(taban=Cokgen(dis=[Nokta2(x=x, y=y) for x, y in list(g.exterior.coords)[:-1]]),
                                   z0=dv.prizma.z0, yukseklik=dv.prizma.yukseklik)
                govde_prizmalar[i] = (dv.id, dv.prizma)
        bosluklar = []
        for b in k.get("bosluk") or []:
            prz, did = bosluk_prizma(b, govde_prizmalar, c, z0, float(kurallar.get("bosluk_duvar_uzaklik_mm", 300.0)))
            if prz is None:
                if did == "yukseklik":
                    sorular.append(Soru(nerede=f"{kimlik}:{b.get('kimlik')}", ne="yükseklik",
                                        ayrinti="doğrama etiketi yok/eşleşmedi; boşluk modele alınmadı"))
                else:
                    sorular.append(Soru(nerede=f"{kimlik}:{b.get('kimlik')}", ne="duvar",
                                        ayrinti="boşluğun oturduğu duvar gövdesi okunamadı (en yakın paralel gövde uzak); modele alınmadı"))
                continue
            cins = _deger(b.get("dograma_cinsi")) if isinstance(b.get("dograma_cinsi"), dict) else None
            tur: Literal["kapi", "pencere", "aciklik"] = cins if cins in ("kapi", "pencere") else "aciklik"
            guven = "DOGRULANDI" if cins in ("kapi", "pencere") else "TAHMIN"
            bosluklar.append(Bosluk(id=f"kat{no}-bosluk-{b['kimlik']}", tur=tur, duvar_id=did, prizma=prz,
                                    meta=_meta("cizili", guven, None, [b["kimlik"]])))
        mahaller = [bolge_mahal(bo, c) for bo in (k.get("bolge") or []) if bo.get("sinir") and len(bo["sinir"]) >= 3]
        merdivenler = []
        for kv in (k.get("merdiven_kova") or []):
            if not kv.get("sinir") or len(kv["sinir"]) < 3:
                continue
            rs = [Riht(a=c.nokta(*r[0]), b=c.nokta(*r[1])) for r in kv.get("rihtlar") or []] or None
            if rs and not RISER_MM[0] <= yuk / len(rs) <= RISER_MM[1]:
                # a short flight (entrance steps, a split level) or part of a stair: storey / N is not a riser
                sorular.append(Soru(nerede=f"kat{no}:{kv['kimlik']}", ne="merdiven rıht yüksekliği",
                                    ayrinti=f"{len(rs)} rıht kat yüksekliğini ({yuk:.0f} mm) {yuk / len(rs):.0f} mm "
                                            f"rıhtlarla çıkmaz ({RISER_MM[0]:.0f}-{RISER_MM[1]:.0f} mm dışı); "
                                            "yalnız kova modellendi"))
                rs = None
            # riser height: the DECLARED storey height split over the drawn risers (the flight reaches the storey above)
            merdivenler.append(Merdiven(id=f"kat{no}-merdiven-{kv['kimlik']}", prizma=kova_prizma(kv, c, z0, yuk),
                                        rihtlar=rs, riht_yukseklik=yuk / len(rs) if rs else None,
                                        meta=_meta(kanit=[kv["kimlik"]])))
        # G4: an element whose base is not a valid polygon is not modelled; it is a question. Generation would
        # otherwise crash on it (GEOS) or draw it wrongly. Where the reader makes such a base is a reader defect.
        duvarlar = _gecerli(duvarlar, no, sorular)
        kolonlar = _gecerli(kolonlar, no, sorular)
        bosluklar = _gecerli(bosluklar, no, sorular)
        merdivenler = _gecerli(merdivenler, no, sorular)
        mahaller = _gecerli(mahaller, no, sorular, lambda m: m.sinir)
        girdi = [dv.prizma.taban for dv in duvarlar] + [ko.prizma.taban for ko in kolonlar] + [m.sinir for m in mahaller]
        dh, rapor = dis_hat(girdi, kurallar["dis_hat"]["kapatma_mm"], kurallar["dis_hat"]["sadelestirme_mm"],
                            kurallar["dis_hat"].get("acma_mm", 0.0),
                            kutle_sahitleri=[dv.prizma.taban for dv in duvarlar])
        if dh is None:
            birl = birlesim(girdi)
            if not birl:
                sorular.append(Soru(nerede=kimlik, ne="dış hat", ayrinti="duvar yok"))
                engel = True
                continue
            xs = [p.x for cg in birl for p in cg.dis]
            ys = [p.y for cg in birl for p in cg.dis]
            dh = Cokgen(dis=[Nokta2(x=min(xs), y=min(ys)), Nokta2(x=max(xs), y=min(ys)),
                             Nokta2(x=max(xs), y=max(ys)), Nokta2(x=min(xs), y=max(ys))])
            kat_meta = _meta("cikarim", "CELISKI", None, ["dış hat kapanmadı; GEÇİCİ sınır kutusu"])
            sorular.append(Soru(nerede=kimlik, ne="dış hat",
                                ayrinti=f"duvar birleşimi kapanmadı (parça {rapor.parca}); geçici kutu çizildi, işaretli"))
        elif rapor.parca > 1:
            # Pafta içinde birden çok ayrık kütle: en büyüğü seçildi ama bu bir SEÇİMDİR → işaretli + soru (kural 3).
            kat_meta = _meta("turetildi", "CELISKI", "sivali",
                             [f"dış hat: {rapor.parca} ayrık kütle, en büyüğü seçildi (GEÇİCİ); köşe {rapor.kose_sonra}"])
            sorular.append(Soru(nerede=kimlik, ne="birden çok kütle",
                                ayrinti=f"pafta içinde {rapor.parca} ayrık yapı kütlesi var; dış hat en büyüğü (geçici, işaretli). Hangisi bu binanın katı?"))
        else:
            kat_meta = _meta("turetildi", kot_guven, "sivali",
                             [f"dış hat: birleşim+kapatma {rapor.kapatma_mm} mm+açma {kurallar['dis_hat'].get('acma_mm', 0.0)} mm, "
                              f"köşe {rapor.kose_once}→{rapor.kose_sonra}, parça {rapor.parca}, delik {rapor.delik}"])
        pk = None
        p = paftalar.get(no)
        if p and p.get("kutu"):
            x0, y0, x1, y1 = p["kutu"]
            pk = Cokgen(dis=[c.nokta(x0, y0), c.nokta(x1, y0), c.nokta(x1, y1), c.nokta(x0, y1)])
        katlar.append(Kat(no=no, ad=k.get("pafta_adi") or kimlik, kot=z0, yukseklik=yuk, dis_hat=dh, duvarlar=duvarlar,
                          kolonlar=kolonlar, bosluklar=bosluklar, mahaller=mahaller, merdivenler=merdivenler,
                          pafta_kutu=pk, meta=kat_meta))
    if engel or not katlar:
        return None, sorular
    katlar.sort(key=lambda k: k.no)
    # Balkon/teras parapeti (S5b): BALKON mahalinin dış duvarı tam kat yüksekliğinde duvar DEĞİLDİR — görünüşte doğrama örtüyordu
    from algi.a1.yapi import parapetleri_isaretle
    for kat in katlar:
        pr_sorular, _pr = parapetleri_isaretle(kat)
        sorular.extend(pr_sorular)
    # Kademe yalnız beyanla : beyan yoksa katlar kolon izini paylaşır; eksik okunan katın tabanı referanstan (GEÇİCİ)
    from algi.a1.yapi import cati_kur, cati_parametreleri, doseme_kiris, kat_tabani_paylas
    from algi.a1.yapi import kurallar as _yapi_kurallar
    from bina.degismez import _kurallar as _degismez_kurallar
    kademe = proje.get("kademe")
    p_sorular, _pb = kat_tabani_paylas(katlar, kademe, float(_degismez_kurallar()["ortusme_kolon"]))
    sorular.extend(p_sorular)
    if kademe is None and len(katlar) > 1:
        sorular.append(Soru(nerede="bina", ne="kademe beyanı", ayrinti="proje.yaml `kademe: var|yok` yok; katlar üst üste varsayıldı"))
    # Döşeme + kiriş (kurallar/yapi.yaml; proje.yaml doseme_kalinligi beyanı önde) ve çatı (en üst kat) — S4
    yk = _yapi_kurallar()
    d_mm = float(proje.get("doseme_kalinligi") or yk["doseme_kalinligi_m"]) * 1000.0
    h_mm = float(yk["kiris_yuksekligi_m"]) * 1000.0
    en_ust_no = max(k.no for k in katlar)
    sirali = sorted(katlar, key=lambda k: k.kot)
    for kat in katlar:
        alt = [k for k in sirali if k.kot < kat.kot]
        kovalar = [md.prizma.taban for md in alt[-1].merdivenler if md.rihtlar] if alt else []
        dos, kir = doseme_kiris(kat, d_mm, h_mm, en_ust=(kat.no == en_ust_no), merdiven_bosluklari=kovalar)
        kat.dosemeler.extend(dos)
        kat.kirisler.extend(kir)
    egim, sacak_mm, tip, cati_meta, c_sorular = cati_parametreleri(proje, yk)
    sorular.extend(c_sorular)
    cati = None
    if not any(s.ne == "çatı eğimi aralık dışı" for s in c_sorular):
        cati, t_sorular, _cb = cati_kur(katlar, egim, sacak_mm, cati_meta)
        sorular.extend(t_sorular)
    try:
        bina = Bina(ad=ad or d.get("kaynak_dosya_adi") or "bina", katlar=katlar, cati=cati, sorular=sorular,
                    meta=_meta("turetildi", "DOGRULANDI"), kademe=kademe)
    except Exception as e:  # kot sırası vb. şema reddi → soru
        sorular.append(Soru(nerede="bina", ne="şema", ayrinti=str(e)[:200]))
        return None, sorular
    return bina, sorular
