"""Birim ve hassasiyet: model içinde her uzunluk MİLİMETRE, 0,1 mm'ye yuvarlı.

Tek yuvarlama noktası burasıdır (CLAUDE.md kural: ölçüde tolerans yok;
doğruluk ölçütü 1 mm, yuvarlama 0,1 mm). Dışa aktarımda metreye çevrilir.
"""
from decimal import ROUND_HALF_UP, Decimal

HASSASIYET_MM: float = 0.1
_Q = Decimal("0.1")


def yuvarla(v: float) -> float:
    """0,1 mm'ye yarıya-yukarı yuvarlar (float ikili hatasından bağımsız)."""
    return float(Decimal(repr(float(v))).quantize(_Q, rounding=ROUND_HALF_UP))


def m_mm(v_m: float) -> float:
    return yuvarla(v_m * 1000.0)


def mm_m(v_mm: float) -> float:
    return v_mm / 1000.0
