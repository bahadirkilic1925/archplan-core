"""P7 schedules: the door/window schedule and room areas of the READ model equal those of the generator's truth."""
import random

import pytest
from shapely.geometry import Polygon
from shapely.ops import unary_union

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from dogrula.benchmark import TOL_MM, _perturb, random_parametre
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret
from turet.liste import area_table, opening_schedule

PARAMS = [random_parametre(random.Random(f"liste-{i}")) for i in range(8)]


def _rows(b):
    return [(t.mark, t.kind, t.width_mm, t.height_mm, t.sill_mm, dict(sorted(t.per_storey.items()))) for t in opening_schedule(b)]


@pytest.mark.parametrize("kind", ["none", "rot_30", "broken_walls"])
@pytest.mark.parametrize("i", range(len(PARAMS)))
def test_schedule_and_areas_match_the_truth(tmp_path, kind, i):
    p = PARAMS[i]
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "p.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, kind, random.Random(i))
    r = oku(f, denizlik_m=p.pencere[2] / 1000.0)
    got, _ = cevir(r.sozluk, proje={"kat_yuksekligi": p.kat_yukseklik / 1000.0, "subasman": 0.0}, ad="t")
    assert _rows(got) == _rows(truth)
    # net areas: the truth's clear space is the holes of its walls + columns (the generator's room polygon includes
    # column protrusions, so it is not a net area). Areas are frame-invariant; each must match within perimeter x 1 mm.
    for kt, kg in zip(truth.katlar, got.katlar):
        body = unary_union([shapely_e(e.prizma.taban) for e in kt.duvarlar + kt.kolonlar])
        clear = [Polygon(h) for g in getattr(body, "geoms", [body]) for h in g.interiors]
        assert len(kg.mahaller) == len(clear)
        read = sorted(shapely_e(m.sinir).area for m in kg.mahaller)
        for a, h in zip(read, sorted(clear, key=lambda h: h.area)):
            assert abs(a - h.area) <= h.length * TOL_MM, (kind, i, a, h.area)
