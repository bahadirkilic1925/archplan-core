"""Door/window tags in the form real drafts use: TYPE(W/H).

Measured on 24 real drafts (6 Dec 2026): 1,093 typed tags, 1,040 of them written TYPE(W/H), e.g. K3(100/210). The
reader and the audits read only TYPE W/H, the form the synthetic drafts write: 15 of the 1,093. The tag grammar is a
convention the reader and the audits share (docs/benchmark/audits.md), so one table pins it for all of them."""
import json
import random
import re

import ezdxf
import pytest

from algi.okuma import dxf_okuyucu
from algi.okuma.dxf_okuyucu import oku
from dogrula import benchmark, denetim, ham_plan
from dogrula.benchmark import _perturb
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret
from pipeline import run
from tests.test_dxf_okuyucu import CASES

TAGS = ["K1 90/210", "K1(90/210)", "K3 (100/210)", "P2(180/140)", "F1(180/220)", "K 90/210", "k1(90x210)",
        "K1(90×210)", "K1 (90,5/210)", " K12( 100 / 210 ) "]
NOT_TAGS = ["30/60", "(90/210)", "PZ07(309/30)", "SZ02(60/60)", "PB14(344/35)", "K190/210", "KAT 1/50",
            "ÖLÇEK 1/50", "K1(90/210", "K1"]


@pytest.mark.parametrize("text", TAGS)
def test_every_module_reads_both_forms(text):
    assert dxf_okuyucu._tag(text) is not None
    for rx in (ham_plan._TAG, denetim._TAG, benchmark._TAG):
        assert rx.match(text), rx.pattern


@pytest.mark.parametrize("text", NOT_TAGS)
def test_bare_sizes_and_structural_families_are_not_tags(text):
    """A bare W/H is a column size; PZ/SZ/PB are structural elements written in the same form."""
    assert dxf_okuyucu._tag(text) is None
    for rx in (ham_plan._TAG, denetim._TAG):
        assert not rx.match(text), rx.pattern


def test_tag_values():
    assert dxf_okuyucu._tag("K3(100/210)") == ("K", 100.0, 210.0)
    assert dxf_okuyucu._tag("p2 180x140") == ("P", 180.0, 140.0)
    assert dxf_okuyucu._tag("K1 (90,5/210)") == ("K", 90.5, 210.0)


_PLAIN = re.compile(r"^([KP]\d+) (\d+)/(\d+)$")


def _retag(src, dst, fn):
    doc = ezdxf.readfile(str(src))
    n = 0
    for e in doc.modelspace().query("TEXT"):
        m = _PLAIN.match(e.dxf.text)
        if m:
            e.dxf.text = fn(m, n)
            n += 1
    doc.saveas(str(dst))
    return n


def _paren(m, n):
    return f"{m.group(1)}({m.group(2)}/{m.group(3)})"


@pytest.mark.parametrize("style", ["clean", "broken_walls"])
def test_real_tag_form_reads_like_the_synthetic_form(tmp_path, style):
    """Same draft, tags rewritten K1 90/210 -> K1(90/210): the reader gives the same model. On cut walls the
    tag width is what lets two wall pieces merge, so this also covers that path."""
    raw, plain, paren = tmp_path / "raw.dxf", tmp_path / "plain.dxf", tmp_path / "paren.dxf"
    dxf_yaz(uret(CASES[1]), raw)
    if style == "clean":
        plain = raw
    else:
        _perturb(raw, plain, style, random.Random(0))
    assert _retag(plain, paren, _paren) > 0
    a, b = oku(plain, denizlik_m=0.9), oku(paren, denizlik_m=0.9)
    assert {**a.sozluk, "kaynak_dosya_adi": None} == {**b.sozluk, "kaynak_dosya_adi": None}
    assert [(q.ne, q.ayrinti) for q in a.sorular] == [(q.ne, q.ayrinti) for q in b.sorular]


@pytest.mark.parametrize("style", ["clean", "broken_walls"])
def test_every_audit_passes_with_the_real_tag_form(tmp_path, style):
    """The audits read the tags too: on polygon walls the door rule and the facade openings (dogrula/denetim.py),
    on cut walls the gaps that are openings (dogrula/ham_plan.py). With TYPE(W/H) tags the whole chain passes."""
    p = CASES[1]
    raw, cut, paren = tmp_path / "raw.dxf", tmp_path / "cut.dxf", tmp_path / "paren.dxf"
    dxf_yaz(uret(p), raw)
    if style == "clean":
        cut = raw
    else:
        _perturb(raw, cut, style, random.Random(0))
    _retag(cut, paren, _paren)
    run(paren, tmp_path / "out", proje={"kat_yuksekligi": p.kat_yukseklik / 1000, "subasman": 0.0, "kademe": False},
        denizlik_m=p.pencere[2] / 1000)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))
    bad = {k: v.get("problems") for k, v in a.items() if k != "dimensions" and not v.get("ok")}
    assert not bad, bad
    assert all(v["ok"] for v in a["dimensions"].values())


def _one_door(tmp_path, new_text):
    raw, dst = tmp_path / "raw.dxf", tmp_path / "x.dxf"
    dxf_yaz(uret(CASES[0]), raw)
    _retag(raw, dst, lambda m, n: new_text(m) if m.group(1).startswith("K") and n == 0 else _paren(m, n))
    return oku(dst, denizlik_m=0.9)


def test_an_F_tag_gives_its_size_and_asks_the_kind(tmp_path):
    """F (glazed door/window) does not say door or window: size from the tag, the kind is a question."""
    r = _one_door(tmp_path, lambda m: f"F1({m.group(2)}/{m.group(3)})")
    bs = [b for k in r.sozluk["kat"] for b in k["bosluk"]]
    f = [b for b in bs if b["dograma_cinsi"]["deger"] is None]
    assert len(f) == 1 and f[0]["yukseklik_cm"]["deger"] is not None
    assert sum(q.ne == "doğrama cinsi" for q in r.sorular) == 1


def test_a_structural_tag_is_not_taken_for_a_door(tmp_path):
    """PZ1(90/210) next to a door is a shear wall's tag: the door gets no height (a question), never 210."""
    r = _one_door(tmp_path, lambda m: f"PZ1({m.group(2)}/{m.group(3)})")
    bs = [b for k in r.sozluk["kat"] for b in k["bosluk"]]
    assert sum(b["yukseklik_cm"]["deger"] is None for b in bs) == 1
