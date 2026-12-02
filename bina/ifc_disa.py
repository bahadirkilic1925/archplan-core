"""IFC 4.3 dışa aktarım — Bina Modeli v3 → .ifc (ifcopenshell). Takas biçimi; çalışma biçimi v3 JSON'dur.

Eşleme (bina/sema.py başlığı): Bina→IfcBuilding · Kat→IfcBuildingStorey (Elevation = kot) · Duvar→IfcWall (kaba prizma varsa
o; ekstrüzyon) · Kolon→IfcColumn · Kiris→IfcBeam · Doseme→IfcSlab(FLOOR) · Merdiven→IfcStair (prizma) · Bosluk→IfcOpeningElement
(IfcRelVoidsElement duvara) + IfcDoor/IfcWindow dolgusu (IfcRelFillsElement) · Mahal→IfcSpace (sınır × kat yüksekliği) ·
Cati→IfcRoof + yüzey başına IfcSlab(ROOF) (IfcPolygonalFaceSet, yerleşim atanır). Her öğeye Pset_BinaModeli (kaynak, guven, yuzey).
Birim mm (IfcSIUnit MILLI METRE). DXF okunmaz.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.api
import numpy as np

from bina.sema import Bina, Cokgen, Meta, Prizma

PSET = "Pset_BinaModeli"


def _profil(m, taban: Cokgen):
    pts = [[float(p.x), float(p.y)] for p in taban.dis]
    halka = m.createIfcIndexedPolyCurve(m.createIfcCartesianPointList2D(pts + [pts[0]]), None, False)
    if taban.delikler:
        ic = []
        for d in taban.delikler:
            q = [[float(p.x), float(p.y)] for p in d]
            ic.append(m.createIfcIndexedPolyCurve(m.createIfcCartesianPointList2D(q + [q[0]]), None, False))
        return m.createIfcArbitraryProfileDefWithVoids("AREA", None, halka, ic)
    return m.createIfcArbitraryClosedProfileDef("AREA", None, halka)


def _yerlestir(m, urun, z0: float):
    """Yerleşim matrisi de ifcopenshell.api'de METRE (ÖLÇÜLDÜ: z0=2800 → dünya z 2 800 000 mm); mm → m."""
    M = np.eye(4)
    M[2, 3] = float(z0) / 1000.0
    ifcopenshell.api.run("geometry.edit_object_placement", m, product=urun, matrix=M)


def _prizma_temsil(m, body, urun, prizma: Prizma):
    # ifcopenshell.api derinliği METRE alıp proje birimine çevirir (ÖLÇÜLDÜ: depth=2800 → Depth 2 800 000 mm); profil koordinatları
    # elle mm yazıldığı için derinlik m verilir. Yerleşim matrisi ise proje biriminde (mm) — aşağıda USE_WORLD_COORDS ile sınandı.
    rep = ifcopenshell.api.run("geometry.add_profile_representation", m, context=body, profile=_profil(m, prizma.taban), depth=float(prizma.yukseklik) / 1000.0)
    ifcopenshell.api.run("geometry.assign_representation", m, product=urun, representation=rep)
    _yerlestir(m, urun, prizma.z0)


def _pset(m, urun, meta: Meta, ek: dict | None = None):
    ps = ifcopenshell.api.run("pset.add_pset", m, product=urun, name=PSET)
    props = {"Kaynak": str(meta.kaynak), "Guven": str(meta.guven), "Yuzey": str(meta.yuzey or ""), "Kanit": "; ".join(str(k) for k in (meta.kanit or []))[:250]}
    if ek:
        props.update({k: str(v) for k, v in ek.items()})
    ifcopenshell.api.run("pset.edit_pset", m, pset=ps, properties=props)


def ifc_yaz(bina: Bina, yol: Path) -> dict:
    """→ sayım sözlüğü. Dosya IFC4X3; her ürün yerleşim + gövde temsili taşır."""
    m = ifcopenshell.api.run("project.create_file", version="IFC4X3")
    proje = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcProject", name=bina.ad or "bina")
    ifcopenshell.api.run("unit.assign_unit", m, length={"is_metric": True, "raw": "MILLIMETERS"})
    ctx = ifcopenshell.api.run("context.add_context", m, context_type="Model")
    body = ifcopenshell.api.run("context.add_context", m, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
    site = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcSite", name="parsel")
    yapi = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcBuilding", name=bina.ad or "bina")
    ifcopenshell.api.run("aggregate.assign_object", m, relating_object=proje, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", m, relating_object=site, products=[yapi])
    _yerlestir(m, site, 0.0)
    _yerlestir(m, yapi, 0.0)
    _pset(m, yapi, bina.meta, {"ir_surum": bina.ir_surum, "birim": bina.birim, "soru_sayisi": len(bina.sorular)})
    sayim = {"kat": 0, "duvar": 0, "kolon": 0, "kiris": 0, "doseme": 0, "merdiven": 0, "bosluk": 0, "kapi": 0, "pencere": 0, "mahal": 0, "cati_yuzey": 0}
    duvar_ifc: dict[str, object] = {}
    katlar_ifc = []
    for kat in sorted(bina.katlar, key=lambda k: k.no):
        st = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcBuildingStorey", name=kat.ad or f"KAT {kat.no}")
        st.Elevation = float(kat.kot)
        _yerlestir(m, st, kat.kot)
        katlar_ifc.append(st)
        _pset(m, st, kat.meta, {"kat_no": kat.no, "yukseklik_mm": kat.yukseklik})
        sayim["kat"] += 1
        urunler = []
        for d in kat.duvarlar:
            w = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcWall", name=d.id)
            _prizma_temsil(m, body, w, d.kaba_prizma or d.prizma)
            _pset(m, w, d.meta, {"kalinlik_mm": d.kalinlik, "govde": "kaba" if d.kaba_prizma else "sivali"})
            duvar_ifc[d.id] = w
            urunler.append(w)
            sayim["duvar"] += 1
        for k in kat.kolonlar:
            c = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcColumn", name=k.id)
            _prizma_temsil(m, body, c, k.prizma)
            _pset(m, c, k.meta)
            urunler.append(c)
            sayim["kolon"] += 1
        for kr in kat.kirisler:
            b = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcBeam", name=kr.id)
            _prizma_temsil(m, body, b, kr.prizma)
            _pset(m, b, kr.meta)
            urunler.append(b)
            sayim["kiris"] += 1
        for ds in kat.dosemeler:
            s = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcSlab", name=ds.id, predefined_type="FLOOR")
            _prizma_temsil(m, body, s, ds.prizma)
            _pset(m, s, ds.meta)
            urunler.append(s)
            sayim["doseme"] += 1
        for md in kat.merdivenler:
            s = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcStair", name=md.id)
            _prizma_temsil(m, body, s, md.prizma)
            _pset(m, s, md.meta)
            urunler.append(s)
            sayim["merdiven"] += 1
        for bo in kat.bosluklar:
            op = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcOpeningElement", name=bo.id)
            _prizma_temsil(m, body, op, bo.prizma)
            _pset(m, op, bo.meta, {"tur": bo.tur, "duvar_id": bo.duvar_id})
            sayim["bosluk"] += 1
            if bo.duvar_id in duvar_ifc:
                ifcopenshell.api.run("feature.add_feature", m, feature=op, element=duvar_ifc[bo.duvar_id])
            if bo.tur in ("kapi", "pencere"):
                dolgu = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcDoor" if bo.tur == "kapi" else "IfcWindow", name=bo.id + "-dolgu")
                _prizma_temsil(m, body, dolgu, bo.prizma)
                _pset(m, dolgu, bo.meta, {"tur": bo.tur})
                ifcopenshell.api.run("feature.add_filling", m, opening=op, element=dolgu)
                urunler.append(dolgu)
                sayim[bo.tur] += 1
        for mh in kat.mahaller:
            sp = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcSpace", name=mh.ad or mh.id)
            _prizma_temsil(m, body, sp, Prizma(taban=mh.sinir, z0=kat.kot, yukseklik=kat.yukseklik))
            _pset(m, sp, mh.meta, {"ad": mh.ad or ""})
            ifcopenshell.api.run("aggregate.assign_object", m, relating_object=st, products=[sp])
            sayim["mahal"] += 1
        if urunler:
            ifcopenshell.api.run("spatial.assign_container", m, relating_structure=st, products=urunler)
        ifcopenshell.api.run("aggregate.assign_object", m, relating_object=yapi, products=[st])
    if bina.cati and bina.cati.yuzeyler and katlar_ifc:
        cati = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcRoof", name="cati")
        _yerlestir(m, cati, 0.0)
        _pset(m, cati, bina.cati.meta, {"egim_yuzde": bina.cati.egim_yuzde, "sacak_mm": bina.cati.sacak})
        plakalar = []
        for y in bina.cati.yuzeyler:
            s = ifcopenshell.api.run("root.create_entity", m, ifc_class="IfcSlab", name=y.id, predefined_type="ROOF")
            pl = m.createIfcCartesianPointList3D([[float(k.x), float(k.y), float(k.z)] for k in y.koseler])
            yuz = m.createIfcIndexedPolygonalFace(list(range(1, len(y.koseler) + 1)))
            pfs = m.createIfcPolygonalFaceSet(pl, False, [yuz], None)
            shape = m.createIfcShapeRepresentation(body, "Body", "Tessellation", [pfs])
            ifcopenshell.api.run("geometry.assign_representation", m, product=s, representation=shape)
            _yerlestir(m, s, 0.0)
            _pset(m, s, y.meta)
            plakalar.append(s)
            sayim["cati_yuzey"] += 1
        ifcopenshell.api.run("aggregate.assign_object", m, relating_object=cati, products=plakalar)
        ifcopenshell.api.run("spatial.assign_container", m, relating_structure=katlar_ifc[-1], products=[cati])
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    m.write(str(yol))
    return sayim


def dogrula(yol: Path) -> dict:
    """ifcopenshell.validate (express kuralları dahil) + her ürünün üçgenlenebilirliği → {hata, urun, ucgenlenen, bos}."""
    import io
    import logging

    import ifcopenshell.geom
    import ifcopenshell.validate
    f = ifcopenshell.open(str(yol))
    buf = io.StringIO()
    lg = logging.getLogger(f"ifc-dogrula-{id(buf)}")
    lg.setLevel(logging.ERROR)
    lg.handlers = [logging.StreamHandler(buf)]
    ifcopenshell.validate.validate(f, lg, express_rules=True)
    hatalar = [l for l in buf.getvalue().splitlines() if l.startswith("On instance") or l.startswith("Rule") or "violat" in l.lower()]
    ayar = ifcopenshell.geom.settings()
    urun, ucgen, bos = 0, 0, []
    for e in f.by_type("IfcProduct"):
        if not e.Representation:
            continue
        urun += 1
        try:
            sh: Any = ifcopenshell.geom.create_shape(ayar, e)  # type: ignore[arg-type]  # stubs: by_type may yield sqlite_entity
            if len(sh.geometry.verts) >= 9:
                ucgen += 1
            else:
                bos.append(e.Name)
        except Exception:
            bos.append(e.Name)
    return {"hata": len(hatalar), "hata_ornek": hatalar[:5], "urun": urun, "ucgenlenen": ucgen, "bos": bos[:10]}
