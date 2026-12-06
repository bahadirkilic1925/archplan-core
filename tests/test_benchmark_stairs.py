"""R1e: the main benchmark compares stairs. A stair the reader gets wrong must fail the case: reversed direction,
a riser line 2 mm off, a riser missing, an invented flight. The correct reading passes."""
import random

import pytest

import dogrula.benchmark as bm
from bina.sema import Nokta2, Riht

SEED_ROW = "11-none"


def _stair_case():
    rng, srng = random.Random(SEED_ROW), random.Random(SEED_ROW + "-stairs")
    while True:
        p = bm.with_stair(bm.random_parametre(rng), srng)
        if p.merdiven:
            return p


def _run(tmp_path, monkeypatch, mutate=None):
    real = bm.cevir

    def cevir(*a, **k):
        got, sorular = real(*a, **k)
        if mutate and got is not None:
            mutate(got)
        return got, sorular

    monkeypatch.setattr(bm, "cevir", cevir)
    return bm.run_case(_stair_case(), "none", random.Random(0), tmp_path)


def _flight(got):
    return next(m for k in got.katlar for m in k.merdivenler)


def test_a_correct_stair_passes(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch)
    assert r.ok, r


def test_reversed_direction_fails(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, lambda g: _flight(g).rihtlar.reverse())
    assert not r.ok and r.failure == "over_1mm"


def test_a_riser_2_mm_off_fails(tmp_path, monkeypatch):
    def move(g):
        rs = _flight(g).rihtlar
        rs[3] = Riht(a=Nokta2(x=rs[3].a.x + 2.0, y=rs[3].a.y), b=Nokta2(x=rs[3].b.x + 2.0, y=rs[3].b.y))
    r = _run(tmp_path, monkeypatch, move)
    assert not r.ok and r.failure == "over_1mm"


def test_a_missing_riser_fails(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, lambda g: _flight(g).rihtlar.pop())
    assert not r.ok and r.failure == "riser_count"


def test_an_invented_flight_fails(tmp_path, monkeypatch):
    def invent(g):
        top = g.katlar[-1]
        assert not top.merdivenler   # the top storey has no flight in the truth
        top.merdivenler.append(_flight(g))
    r = _run(tmp_path, monkeypatch, invent)
    assert not r.ok and r.failure == "stair_count"


@pytest.mark.parametrize("seed", [7, 11])
def test_stairs_do_not_change_the_rest_of_the_case(seed):
    """The stair comes from its own stream: with or without it, the same buildings are drawn."""
    a, b, s = random.Random(f"{seed}-messy"), random.Random(f"{seed}-messy"), random.Random(f"{seed}-messy-stairs")
    for _ in range(50):
        p, q = bm.random_parametre(a), bm.with_stair(bm.random_parametre(b), s)
        assert p == bm.replace(q, merdiven=None)
