"""The independent audit must pass on correct output AND fail on corrupted output (a channel that never fails is dead)."""
import ezdxf
import pytest

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.prizma import Hat
from bina.sema import Nokta2
from dogrula.denetim import kesit_denetle
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret
from turet.gorunus import bina_zarf
from turet.kesit import kesit_dxf
from turet.stil import katman, yukle

S = yukle()
PROJE = {"kat_yuksekligi": 2.8, "subasman": 0.0, "cati_egimi": 33, "sacak_genisligi": 0.6, "kademe": False}
SHAPES = [Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=2, mahal_sayisi=1),
          Parametre(sekil="L", govde=(14000, 8000), kanat=(6000, 5000), kat_sayisi=2, mahal_sayisi=1),
          Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2, mahal_sayisi=1),
          Parametre(sekil="U", govde=(16000, 10000), kanat=(4000, 5000), kat_sayisi=2, mahal_sayisi=1)]


def _pipeline(tmp_path, p, cut):
    plan = tmp_path / "plan.dxf"
    dxf_yaz(uret(p), plan)
    b, _ = cevir(oku(plan, denizlik_m=0.9).sozluk, proje=PROJE, ad="t")
    x0, y0, x1, y1 = bina_zarf(b)
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    if cut == "A":
        hat = ((xm + 350, y0 - 2000), (xm + 350, y1 + 2000))
    else:
        hat = ((x0 - 2000, ym + 350), (x1 + 2000, ym + 350))
    sec = tmp_path / f"sec_{cut}.dxf"
    kesit_dxf(b, Hat(a=Nokta2(x=hat[0][0], y=hat[0][1]), b=Nokta2(x=hat[1][0], y=hat[1][1])), cut, S, sec)
    bands = [(k.kot, k.kot + k.yukseklik) for k in b.katlar]
    return plan, sec, hat, bands


@pytest.mark.parametrize("p", SHAPES, ids=lambda p: p.sekil)
@pytest.mark.parametrize("cut", ["A", "B"])
def test_audit_passes_on_generated_sections(tmp_path, p, cut):
    plan, sec, hat, bands = _pipeline(tmp_path, p, cut)
    r = kesit_denetle(plan, sec, hat, bands, S)
    assert r.ok, r.problems
    assert all(b["plan"] >= 2 for b in r.bands)   # the cut really crosses walls (no vacuous pass)


def _mutate(sec, fn):
    doc = ezdxf.readfile(str(sec))
    wall = katman(S, "kesit", "kesilen_duvar")[0]
    walls = [e for e in doc.modelspace().query("LWPOLYLINE")
             if e.dxf.layer == wall and e.closed]
    walls = [e for e in walls if (lambda xs, ys: (max(xs) - min(xs)) <= 2 * (max(ys) - min(ys)))(
        [p[0] for p in e.get_points("xy")], [p[1] for p in e.get_points("xy")])]
    fn(doc, walls[-1])
    doc.saveas(str(sec))


def test_audit_catches_a_wall_moved_by_5_mm(tmp_path):
    plan, sec, hat, bands = _pipeline(tmp_path, SHAPES[2], "B")
    _mutate(sec, lambda doc, e: e.set_points([(x + 0.5, y) for x, y in e.get_points("xy")], format="xy"))  # 0.5 cm
    r = kesit_denetle(plan, sec, hat, bands, S)
    assert not r.ok and r.max_dev_mm == pytest.approx(5.0, abs=0.01)


def test_audit_catches_a_missing_wall(tmp_path):
    plan, sec, hat, bands = _pipeline(tmp_path, SHAPES[2], "B")
    _mutate(sec, lambda doc, e: doc.modelspace().delete_entity(e))
    assert not kesit_denetle(plan, sec, hat, bands, S).ok


def test_audit_refuses_to_guess_units(tmp_path):
    plan, sec, hat, bands = _pipeline(tmp_path, SHAPES[0], "A")
    doc = ezdxf.readfile(str(plan))
    doc.header["$INSUNITS"] = 0
    doc.saveas(str(plan))
    with pytest.raises(ValueError):
        kesit_denetle(plan, sec, hat, bands, S)


def test_audit_through_a_door(tmp_path):
    """A cut through the entrance door: at floor level the door is a gap in BOTH channels (plan tag K, section)."""
    p = SHAPES[0]
    plan = tmp_path / "plan.dxf"
    dxf_yaz(uret(p), plan)
    b, _ = cevir(oku(plan, denizlik_m=0.9).sozluk, proje=PROJE, ad="t")
    door = next(o for o in b.kat(0).bosluklar if o.tur == "kapi")
    cx = sum(q.x for q in door.prizma.taban.dis) / 4
    x0, y0, x1, y1 = bina_zarf(b)
    hat = ((cx, y0 - 2000), (cx, y1 + 2000))
    sec = tmp_path / "sec.dxf"
    kesit_dxf(b, Hat(a=Nokta2(x=cx, y=y0 - 2000), b=Nokta2(x=cx, y=y1 + 2000)), "D", S, sec)
    bands = [(k.kot, k.kot + k.yukseklik) for k in b.katlar]
    r = kesit_denetle(plan, sec, hat, bands, S)
    assert r.ok, r.problems
    assert r.bands[0]["plan"] == 1 and r.bands[1]["plan"] == 2   # ground floor: door gap; upper floor: both walls
