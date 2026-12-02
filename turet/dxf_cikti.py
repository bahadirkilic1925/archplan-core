"""DXF çıktı sarmalayıcısı — YALNIZ YAZAR. Koordinatlar mm alınır, cm yazılır ($INSUNITS 5).

Denetim (`tools/denetim.py`) bu çıktıyı okur: kapalı LWPOLYLINE duvarlar, TEXT kotlar, LINE kütle kenarları.
"""
from __future__ import annotations

from pathlib import Path

import ezdxf

MM_CM = 0.1


class Cizim:
    def __init__(self, birim: str = "cm"):
        if birim != "cm":
            raise ValueError("çıktı birimi cm")
        self.doc = ezdxf.new("R2010", setup=True)   # setup: ölçü stili (OLÇÜ) için
        self.doc.header["$INSUNITS"] = 5
        self.doc.header["$LWDISPLAY"] = 1
        self.msp = self.doc.modelspace()
        self.sayim: dict[str, int] = {}

    def katman(self, ad: str, lw: int, renk: int) -> None:
        if ad in self.doc.layers:
            return
        lay = self.doc.layers.add(ad, color=renk)
        lay.dxf.lineweight = lw

    def _say(self, ad: str) -> None:
        self.sayim[ad] = self.sayim.get(ad, 0) + 1

    def dikdortgen(self, u0: float, z0: float, u1: float, z1: float, ad: str) -> None:
        self.cokgen([(u0, z0), (u1, z0), (u1, z1), (u0, z1)], ad, kapali=True)

    def cokgen(self, noktalar: list[tuple[float, float]], ad: str, kapali: bool = True, lw: int | None = None) -> None:
        attr: dict[str, str | int] = {"layer": ad}
        if lw is not None:
            attr["lineweight"] = lw  # nesne kalemi (katman kaleminden farklıysa)
        self.msp.add_lwpolyline([(u * MM_CM, z * MM_CM) for u, z in noktalar], close=kapali, dxfattribs=attr)
        self._say(ad)

    def cizgi(self, u0: float, z0: float, u1: float, z1: float, ad: str) -> None:
        self.msp.add_line((u0 * MM_CM, z0 * MM_CM), (u1 * MM_CM, z1 * MM_CM), dxfattribs={"layer": ad})
        self._say(ad)

    def yazi(self, metin: str, u: float, z: float, h_mm: float, ad: str) -> None:
        self.msp.add_text(metin, dxfattribs={"layer": ad, "height": h_mm * MM_CM}).set_placement((u * MM_CM, z * MM_CM))
        self._say(ad)

    def mtext(self, metin: str, x: float, y: float, h_mm: float, ad: str, hizalama: int = 5) -> None:
        """Çok satırlı/hizalı yazı (tablo hücresi): hizalama DXF attachment (1 sol-üst, 5 orta)."""
        self.msp.add_mtext(str(metin), dxfattribs={"layer": ad, "char_height": h_mm * MM_CM}).set_location((x * MM_CM, y * MM_CM), attachment_point=hizalama)
        self._say(ad)

    def daire(self, x: float, y: float, r: float, ad: str) -> None:
        self.msp.add_circle((x * MM_CM, y * MM_CM), r * MM_CM, dxfattribs={"layer": ad})
        self._say(ad)

    def olcu(self, x0: float, y0: float, x1: float, y1: float, ofset_mm: float, ad: str, aci: float = 0.0, yazi_mm: float = 300.0) -> None:
        """Doğrusal ölçü (DIMENSION) — kendi katmanında (Y124: birleştirme patlatınca katman 0'da kalmasın)."""
        import math
        r = math.radians(aci)
        nx, ny = -math.sin(r), math.cos(r)
        base = ((x0 + nx * ofset_mm) * MM_CM, (y0 + ny * ofset_mm) * MM_CM)
        d = self.msp.add_linear_dim(base=base, p1=(x0 * MM_CM, y0 * MM_CM), p2=(x1 * MM_CM, y1 * MM_CM), angle=aci, dimstyle="EZDXF",
                                    dxfattribs={"layer": ad}, override={"dimtxt": yazi_mm * MM_CM, "dimasz": yazi_mm * MM_CM * 0.6, "dimdec": 1, "dimzin": 8, "dimlfac": 1.0})   # cm, one decimal = 1 mm, trailing zeros off; EZDXF style ships dimlfac 100 (metre drawings)
        d.render()
        self._say(ad)

    def kaydet(self, yol: Path) -> None:
        Path(yol).parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(str(yol))
