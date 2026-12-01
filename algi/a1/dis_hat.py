"""Kat dış hattı: duvar/kolon/mahal çokgenlerinin birleşimi → kapatma → dış halka → sadeleştirme.

Kapanmazsa None (uydurma yok). Parametreler kurallar/degismez.yaml.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import yaml
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely import BufferJoinStyle
from bina.sema import Cokgen
from bina.geometri.cokgen import shapely_e, shapely_den

KOK = Path(__file__).resolve().parents[2]


def yaml_oku() -> dict:
    return yaml.safe_load((KOK / "kurallar" / "degismez.yaml").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Rapor:
    parca: int
    delik: int
    alan_mm2: float
    kose_once: int
    kose_sonra: int
    kapatma_mm: float
    sadelestirme_mm: float


def _mitre(g, d: float):
    return g.buffer(d, join_style=BufferJoinStyle.mitre, mitre_limit=5.0)


def dis_hat(cokgenler: list[Cokgen], kapatma_mm: float, sadelestirme_mm: float, acma_mm: float = 0.0,
            kutle_sahitleri: Optional[list[Cokgen]] = None) -> tuple[Optional[Cokgen], Rapor]:
    """kapatma: içe boşlukları kapatır (buffer +k −k). acma: dış halkadaki ince çıkıntıları (sıva ucu, duvar
    başı) temizler (buffer −a +a); 0 ise uygulanmaz. Her ikisi de mitre köşe korur.
    kutle_sahitleri: verilirse ayrık parça yalnız bu çokgenlerden (duvar) en az birine değiyorsa KÜTLE sayılır
    (yalnız mahal/kolon'dan oluşan uzak parçalar, legend kutusu vb. kütle değildir)."""
    if not cokgenler:
        return None, Rapor(0, 0, 0.0, 0, 0, kapatma_mm, sadelestirme_mm)
    u = unary_union([shapely_e(c) for c in cokgenler])
    u = _mitre(_mitre(u, kapatma_mm), -kapatma_mm)
    if u.is_empty:
        return None, Rapor(0, 0, 0.0, 0, 0, kapatma_mm, sadelestirme_mm)
    hepsi = list(u.geoms) if isinstance(u, MultiPolygon) else [u]
    p = max(hepsi, key=lambda g: g.area)
    # Ayrık kütle sayımı: en büyüğün `kutle_oran`ından küçük parçalar (kopuk duvar ucu, bahçe duvarı) kütle sayılmaz.
    oran = float(yaml_oku()["dis_hat"].get("kutle_oran", 0.1))
    parcalar = [g for g in hepsi if g.area >= oran * p.area]
    if kutle_sahitleri:
        sahit = unary_union([shapely_e(c) for c in kutle_sahitleri])
        parcalar = [g for g in parcalar if g.intersects(sahit)] or [p]
    delik = len(p.interiors)
    dis = Polygon(p.exterior.coords)  # delikler atılır: dış hat
    if acma_mm > 0:
        a = _mitre(_mitre(dis, -acma_mm), acma_mm)
        if isinstance(a, MultiPolygon):
            a = max(a.geoms, key=lambda g: g.area)
        if not a.is_empty:
            dis = Polygon(a.exterior.coords)
    kose_once = len(dis.exterior.coords) - 1
    sade = dis.simplify(sadelestirme_mm, preserve_topology=True)
    c = shapely_den(sade)
    return c, Rapor(len(parcalar), delik, float(sade.area), kose_once, len(c.dis), kapatma_mm, sadelestirme_mm)
