"""Bina Modeli v3 — tek doğruluk kaynağı. Birim mm (bina/birim.py).

Her öğe `meta` taşır: kaynak + güven (+ yüzey beyanı, kanıt). `llm:oneri`
asla DOĞRULANDI olamaz (CLAUDE.md kural 5). Prizma.z0 MUTLAK kottur.
IFC eşlemesi: Duvar→IfcWall, Kolon→IfcColumn, Kiris→IfcBeam, Doseme→IfcSlab,
Bosluk→IfcOpeningElement(+IfcDoor/IfcWindow), Mahal→IfcSpace, Kat→IfcBuildingStorey,
CatiYuzeyi→IfcSlab.ROOF, Bina→IfcBuilding.
"""
from __future__ import annotations
from typing import Literal, Optional
import numpy as np
from pydantic import BaseModel, Field, field_validator, model_validator
from bina.birim import yuvarla, HASSASIYET_MM

Kaynak = Literal["cizili", "yazili", "beyan", "turetildi", "olculdu", "cikarim",
                 "llm:oneri", "mimar_onay", "sentetik"]
Guven = Literal["DOGRULANDI", "TAHMIN", "CELISKI", "SADAKAT"]
Yuzey = Literal["kaba_yapi", "sivali"]


class Meta(BaseModel):
    kaynak: Kaynak
    guven: Guven
    yuzey: Optional[Yuzey] = None
    kanit: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _llm_dogrulanmaz(self):
        if self.kaynak == "llm:oneri" and self.guven == "DOGRULANDI":
            raise ValueError("llm:oneri kaynaklı alan DOĞRULANDI olamaz (kural 5)")
        return self


class Soru(BaseModel):
    """Modelin uyduramadığı, mimara/okuyucuya dönen eksik (kural 3: sessiz seçim yasak)."""
    nerede: str
    ne: str
    ayrinti: str = ""
    kaynak: str = "adaptor"


class Nokta2(BaseModel):
    x: float
    y: float

    @field_validator("x", "y")
    @classmethod
    def _yuvarla(cls, v: float) -> float:
        return yuvarla(v)


class Nokta3(Nokta2):
    z: float

    @field_validator("z")
    @classmethod
    def _yuvarla_z(cls, v: float) -> float:
        return yuvarla(v)


class Cokgen(BaseModel):
    dis: list[Nokta2]
    delikler: list[list[Nokta2]] = Field(default_factory=list)

    @field_validator("dis")
    @classmethod
    def _gecerli_halka(cls, v: list[Nokta2]) -> list[Nokta2]:
        if len(v) < 3:
            raise ValueError("çokgen en az 3 köşe")
        if v[0] == v[-1]:
            raise ValueError("kapanış noktası tekrarlanmaz (açık yazım)")
        return v

    @field_validator("delikler")
    @classmethod
    def _gecerli_delikler(cls, v: list[list[Nokta2]]) -> list[list[Nokta2]]:
        for d in v:
            if len(d) < 3:
                raise ValueError("delik en az 3 köşe")
            if d[0] == d[-1]:
                raise ValueError("delik kapanış noktası tekrarlanmaz")
        return v


class Prizma(BaseModel):
    taban: Cokgen
    z0: float
    yukseklik: float = Field(gt=0)

    @field_validator("z0", "yukseklik")
    @classmethod
    def _yuvarla(cls, v: float) -> float:
        return yuvarla(v)

    @property
    def ust(self) -> float:
        return yuvarla(self.z0 + self.yukseklik)


class _Oge(BaseModel):
    id: str
    prizma: Prizma
    meta: Meta


class Duvar(_Oge):
    kalinlik: float = Field(gt=0)
    kaba_prizma: Optional[Prizma] = None  # sıvasız gövde; `prizma` çizili (sıvalı) gövdedir
    rol: Literal["duvar", "parapet"] = "duvar"  # parapet: balkon/teras korkuluk duvarı — prizma yüksekliği parapet yüksekliğidir (S5b)


class Kolon(_Oge):
    pass


class Kiris(_Oge):
    pass


class Doseme(_Oge):
    pass


class Merdiven(_Oge):
    pass


class Bosluk(_Oge):
    tur: Literal["kapi", "pencere", "aciklik"]
    duvar_id: str


class Mahal(BaseModel):
    id: str
    ad: Optional[str] = None
    sinir: Cokgen
    meta: Meta


class Kat(BaseModel):
    no: int
    ad: str
    kot: float
    yukseklik: float = Field(gt=0)
    dis_hat: Cokgen
    duvarlar: list[Duvar] = Field(default_factory=list)
    kolonlar: list[Kolon] = Field(default_factory=list)
    kirisler: list[Kiris] = Field(default_factory=list)
    dosemeler: list[Doseme] = Field(default_factory=list)
    bosluklar: list[Bosluk] = Field(default_factory=list)
    mahaller: list[Mahal] = Field(default_factory=list)
    merdivenler: list[Merdiven] = Field(default_factory=list)
    pafta_kutu: Optional[Cokgen] = None  # bina çerçevesinde; D7 (dış hat pafta kutusunu kesmez)
    meta: Meta

    @field_validator("kot", "yukseklik")
    @classmethod
    def _yuvarla(cls, v: float) -> float:
        return yuvarla(v)


class CatiYuzeyi(BaseModel):
    id: str
    koseler: list[Nokta3]
    meta: Meta

    @field_validator("koseler")
    @classmethod
    def _duzlemsel(cls, v: list[Nokta3]) -> list[Nokta3]:
        if len(v) < 3:
            raise ValueError("yüzey en az 3 köşe")
        p = np.array([[k.x, k.y, k.z] for k in v], dtype=float)
        # En küçük kareler düzlemi (SVD): ilk üç köşe saçak boyunca neredeyse doğrusal olabiliyor (ÖLÇÜLDÜ gerçek projede: 14 köşeli
        # yüzeyde sahte 0,11–0,18 mm sapma), bu yüzden normal bütün köşelerden alınır.
        orta = p.mean(axis=0)
        _, s, vt = np.linalg.svd(p - orta)
        if s[1] <= 1e-9:
            raise ValueError("köşeler doğrusal")
        n = vt[2]
        uzak = np.abs((p - orta) @ n)
        if uzak.max() > HASSASIYET_MM:
            raise ValueError(f"yüzey düzlemsel değil: en büyük sapma {uzak.max():.2f} mm")
        return v


class Cati(BaseModel):
    yuzeyler: list[CatiYuzeyi]
    egim_yuzde: Optional[float] = None
    sacak: Optional[float] = None
    meta: Meta


class Bina(BaseModel):
    ir_surum: Literal["3.0"] = "3.0"
    ad: str
    birim: Literal["mm"] = "mm"
    katlar: list[Kat]
    cati: Optional[Cati] = None
    sorular: list[Soru] = Field(default_factory=list)
    meta: Meta
    kademe: Optional[bool] = None   # mimar beyanı: katlar üst üste mi (False) kademeli mi (True); None = beyan yok (kademe yalnız beyanla)

    @model_validator(mode="after")
    def _katlar_sirali(self):
        nolar = [k.no for k in self.katlar]
        if len(set(nolar)) != len(nolar):
            raise ValueError("kat numaraları tekil olmalı")
        if nolar != sorted(nolar):
            raise ValueError("katlar numaraya göre artan sırada verilmeli")
        kotlar = [k.kot for k in self.katlar]
        if any(b <= a for a, b in zip(kotlar, kotlar[1:])):
            raise ValueError("kat kotları kesin artan olmalı")
        return self

    def kat(self, no: int) -> Kat:
        for k in self.katlar:
            if k.no == no:
                return k
        raise KeyError(f"kat {no} yok")
