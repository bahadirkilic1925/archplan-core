"""Drafting clutter (structural grid, dimensions, hatches, furniture blocks, labels) must be ignored, alone and
composed with the other perturbations (benchmark rows `clutter` and `messy`)."""
import random

import ezdxf
import pytest

from algi.okuma.dxf_okuyucu import oku
from dogrula.benchmark import _perturb, _steps
from dogrula.sentetik.daginik import PARTS, add_clutter
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret

CASES = [Parametre(sekil="L", govde=(14000, 8000), kanat=(6000, 5000), kat_sayisi=2, mahal_sayisi=1),
         Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=1, mahal_sayisi=1)]


def _counts(r):
    return [(len(k["duvar_govde"]), len(k["kolon"]), len(k["bosluk"])) for k in r.sozluk["kat"]]


@pytest.mark.parametrize("p", CASES, ids=lambda p: p.sekil)
def test_clutter_is_ignored(tmp_path, p):
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "clutter.dxf"
    dxf_yaz(truth, raw)
    doc = ezdxf.readfile(str(raw))
    n = add_clutter(doc, random.Random(0), 10.0)
    assert all(n[k] > 0 for k in PARTS)
    doc.saveas(str(f))
    assert _counts(oku(f, denizlik_m=0.9)) == _counts(oku(raw, denizlik_m=0.9))


def test_grid_lines_never_pair_into_walls(tmp_path):
    """Grid lines through column centres run past the building: they must not pair with each other (4 m apart)
    nor with a short wall face drawn as a loose line (issue R1 + benchmark clutter)."""
    truth = uret(CASES[0])
    raw, f = tmp_path / "raw.dxf", tmp_path / "lp.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, "line_pairs+clutter", random.Random(0))
    r = oku(f, denizlik_m=0.9)
    assert [c[1] for c in _counts(r)] == [len(k.kolonlar) for k in truth.katlar]
    assert r.rapor["cerceve"] == len(truth.katlar)


def test_messy_draws_one_wall_style_per_case():
    styles = {tuple(_steps("messy", random.Random(i)))[0] for i in range(40)}
    assert styles == {"line_pairs", "broken_walls", "clutter"}
