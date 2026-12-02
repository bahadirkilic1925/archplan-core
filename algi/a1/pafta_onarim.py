"""Pafta sızıntısı onarımı (okuma sonrası, çizim koordinatında — eski okuyucunun `kat` sözlükleri üzerinde).

ÖLÇÜLDÜ (proje B): iki kat planı çizimde 40 cm arayla duruyor; eski okuyucunun pafta kutusu sınırı 90 cm yanlış →
1. kat planının BATI duvar/kolonları ZEMİN katına yazıldı (zemin 83,7 m², 1. kat 38 m²; ikisi de 68,8 olmalı).

Kural ("kolonlar devam etmeli"): A katındaki bir kolon üstte/altta devam etmiyor, ama B katının ÖTELEMESİYLE
bina çerçevesine taşındığında A'nın (devam eden) kolon izine oturuyorsa, o kolon B'nindir — yanlış paftaya düşmüştür.
Sızan kolonların bulunduğu taraf (A'nın sağlam kolonlarıyla sızanlar arasındaki orta çizgi, pafta ekseni yönünde)
B'ye devredilir: duvar gövdesi, kolon, boşluk, bölge, merdiven kovası. Devir İŞARETLİDİR (soru + kanıt); uydurma yok.
"""
from __future__ import annotations

import math

from bina.sema import Soru


def _merkez(oge: dict, tur: str):
    if tur == "kolon":
        return tuple(oge["merkez"])
    if tur == "bosluk":
        return tuple(oge["orta"])
    if tur in ("bolge", "merdiven_kova"):
        pts = oge.get("sinir") or []
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None
    if tur == "duvar_govde":
        uc = [(l[0], l[1]) for l in oge.get("cizgiler") or []] + [(l[2], l[3]) for l in oge.get("cizgiler") or []]
        return (sum(x for x, _ in uc) / len(uc), sum(y for _, y in uc) / len(uc)) if uc else None
    return None


def onar(eski: dict, tol_cizim: float) -> tuple[list[Soru], list[dict]]:
    """→ (sorular, devirler [{'kaynak', 'hedef', 'sayilar', 'kolon'}]). `tol_cizim`: kolon izi eşleme payı (çizim birimi)."""
    katlar = [k for k in eski.get("kat", []) if k.get("kat_no") is not None and (k.get("oteleme") or {}).get("deger") is not None]
    sorular: list[Soru] = []
    devirler: list[dict] = []
    if len(katlar) < 2:
        return sorular, devirler

    def ot(k):
        o = k["oteleme"]["deger"]
        return float(o[0]), float(o[1])

    def bina(k, p):
        o = ot(k)
        return (p[0] + o[0], p[1] + o[1])

    for A in katlar:
        kolA = A.get("kolon") or []
        if not kolA:
            continue
        for B in katlar:
            if B is A:
                continue
            kolB = B.get("kolon") or []
            if not kolB:
                continue
            bB = [bina(B, tuple(c["merkez"])) for c in kolB]
            saglam, sizan = [], []
            for c in kolA:
                p = tuple(c["merkez"])
                pb = bina(A, p)
                devam = any(math.hypot(pb[0] - q[0], pb[1] - q[1]) <= tol_cizim for q in bB)
                if devam:
                    saglam.append(c)
            if not saglam:
                continue
            # Sızan kolon, B'nin ötelemesiyle A'nın HERHANGİ bir kolonuna (kendisi hariç) oturur — oturduğu kolon genellikle
            # "üstte devam etmeyen" kolondur (proje B: zeminin batı kolonu, çünkü 1. katın batı kolonu yanlış paftada)
            bA = [(c2, bina(A, tuple(c2["merkez"]))) for c2 in kolA]
            for c in kolA:
                if c in saglam:
                    continue
                pB = bina(B, tuple(c["merkez"]))          # B'nin ötelemesiyle bina çerçevesine
                if any(c2 is not c and math.hypot(pB[0] - q[0], pB[1] - q[1]) <= tol_cizim for c2, q in bA):
                    sizan.append(c)
            if not sizan:
                continue
            # pafta ekseni: B paftası A'ya göre hangi yönde (ötelemeler çizim→bina olduğundan ters işaret)
            dx, dy = ot(A)[0] - ot(B)[0], ot(A)[1] - ot(B)[1]
            L = math.hypot(dx, dy) or 1.0
            u = (dx / L, dy / L)
            proj = lambda p, u=u: p[0] * u[0] + p[1] * u[1]
            sinir = (max(proj(tuple(c["merkez"])) for c in saglam) + min(proj(tuple(c["merkez"])) for c in sizan)) / 2.0
            sayilar = {}
            for tur in ("duvar_govde", "kolon", "bosluk", "bolge", "merdiven_kova"):
                kalan: list = []
                giden: list = []
                for oge in A.get(tur) or []:
                    m = _merkez(oge, tur)
                    (giden if m is not None and proj(m) > sinir else kalan).append(oge)
                if giden:
                    A[tur] = kalan
                    B.setdefault(tur, [])
                    for oge in giden:
                        oge.setdefault("kanit", [])
                        if isinstance(oge["kanit"], list):
                            oge["kanit"].append(f"pafta sızıntısı: kat {A['kat_no']} → kat {B['kat_no']} (kolon izi)")
                    B[tur] = list(B[tur]) + giden
                    sayilar[tur] = len(giden)
            devir = {"kaynak": A["kat_no"], "hedef": B["kat_no"], "sayilar": sayilar, "kolon": len(sizan)}
            devirler.append(devir)
            sorular.append(Soru(nerede=f"kat {A['kat_no']}", ne="pafta sızıntısı",
                                ayrinti=f"{len(sizan)} kolon kat {B['kat_no']}'nin kolon izine oturuyor → {sum(sayilar.values())} öğe "
                                        f"({', '.join(f'{k} {v}' for k, v in sayilar.items())}) kat {B['kat_no']}'e devredildi (işaretli). Pafta sınırı doğru mu?"))
    return sorular, devirler
