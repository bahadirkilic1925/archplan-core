import pytest

from bina.birim import HASSASIYET_MM, m_mm, mm_m, yuvarla


def test_hassasiyet_0_1_mm():
    assert HASSASIYET_MM == 0.1


@pytest.mark.parametrize("v,bek", [(0.04, 0.0), (0.05, 0.1), (123.456, 123.5), (-2.26, -2.3), (1000.0, 1000.0)])
def test_yuvarla(v, bek):
    assert yuvarla(v) == pytest.approx(bek, abs=1e-9)


def test_yuvarla_idempotent():
    assert yuvarla(yuvarla(7.77)) == yuvarla(7.77)


def test_metre_donusumu():
    assert m_mm(2.8) == 2800.0
    assert mm_m(2800.0) == 2.8
    assert m_mm(0.12345) == 123.5
