"""archplan: the English public API of archplan-core.

The implementation uses Turkish identifiers, since the product serves Turkish practices (glossary in the README).
This package is the stable English entry point: scripts and notebooks import from here. It returns the very objects
the pipeline uses; nothing is copied or re-modelled, so a `Building` here is the model the drawings are derived from.

    import archplan

    decl = archplan.Declarations(storey_height_m=3.0, plinth_m=0.45, roof_pitch_pct=33, eaves_m=0.6)
    summary = archplan.run("draft.dxf", "out", decl, sill_m=0.9)        # whole chain, writes out/

    read = archplan.read_plan("draft.dxf", sill_m=0.9)                  # step by step
    building, questions = archplan.build_model(read, decl)
    archplan.write_ifc(building, "model.ifc")
    for t in archplan.opening_schedule(building):
        print(t.mark, t.kind, t.width_mm, t.height_mm, t.total)

Declarations are the architect's decisions (storey height, plinth, roof pitch, eaves, setback). They are declared,
never read from the drawing. Anything left undeclared falls back to the pipeline default (`DEFAULT_DECLARATIONS`).
Facts the drawing does not settle come back as `Question`s, never as silent guesses.

The audits read FILES only (the raw draft plan and a generated drawing), never the model; see ADR 0004.
"""
from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pipeline as _pipeline
from algi.a1.adaptor import cevir as _cevir
from algi.okuma.dxf_okuyucu import ReadResult
from algi.okuma.dxf_okuyucu import oku as _oku
from bina.ifc_disa import dogrula as _ifc_dogrula
from bina.ifc_disa import ifc_yaz as _ifc_yaz
from bina.sema import Bina as Building
from bina.sema import Soru as Question
from dogrula.denetim import AuditResult
from dogrula.denetim import cati_denetle as _cati_denetle
from dogrula.denetim import gorunus_denetle as _gorunus_denetle
from dogrula.denetim import kesit_denetle as _kesit_denetle
from dogrula.olcu_denetim import OlcuDenetim as DimensionAudit
from dogrula.olcu_denetim import olcu_denetle as _olcu_denetle
from turet.liste import OpeningType, RoomArea, area_table, opening_schedule
from turet.stil import yukle as _yukle

try:
    __version__ = version("archplan-core")
except PackageNotFoundError:   # running from a source checkout without installing
    __version__ = "0.0.0+source"

__all__ = [
    "DEFAULT_DECLARATIONS", "AuditResult", "Building", "Declarations", "DimensionAudit", "OpeningType", "Question",
    "ReadResult", "RoomArea", "__version__", "area_table", "audit_dimensions", "audit_elevation", "audit_roof_plan",
    "audit_section", "build_model", "check_ifc", "load_style", "opening_schedule", "read_plan", "run", "write_ifc",
]

_TO_INTERNAL = {"storey_height_m": "kat_yuksekligi", "plinth_m": "subasman", "roof_pitch_pct": "cati_egimi",
                "eaves_m": "sacak_genisligi", "setback": "kademe"}


@dataclass(frozen=True)
class Declarations:
    """The architect's decisions; None = not declared (the pipeline default applies, or a question is raised)."""
    storey_height_m: float | None = None
    plinth_m: float | None = None        # ground floor level above terrain
    roof_pitch_pct: float | None = None
    eaves_m: float | None = None
    setback: bool | None = None          # True: upper storeys are set back; False: stacked on the one below

    def to_internal(self) -> dict:
        """The dictionary the pipeline takes (`proje`), with only the declared values."""
        return {_TO_INTERNAL[k]: v for k, v in self.__dict__.items() if v is not None}


_D = _pipeline.DEFAULT_DECLARATION      # kept equal by tests/test_api.py
DEFAULT_DECLARATIONS = Declarations(storey_height_m=_D["kat_yuksekligi"], plinth_m=_D["subasman"],
                                    roof_pitch_pct=_D["cati_egimi"], eaves_m=_D["sacak_genisligi"], setback=_D["kademe"])


def run(plan: str | Path, out: str | Path, declarations: Declarations | None = None, sill_m: float | None = None,
        name: str | None = None) -> dict:
    """Whole chain: read, model, sections, elevations, roof plan, schedules, IFC and every audit, written to `out`.
    Returns the summary that is also written to out/summary.json."""
    decl = (declarations or Declarations()).to_internal()
    return _pipeline.run(Path(plan), Path(out), proje=decl, denizlik_m=sill_m, ad=name)


def read_plan(plan: str | Path, sill_m: float | None = None) -> ReadResult:
    """Read a draft floor-plan DXF by geometry (layer names are not required). The result holds the reader's
    dictionary, its questions and a report; pass it to `build_model`."""
    return _oku(plan, denizlik_m=sill_m)


def build_model(read: ReadResult, declarations: Declarations | None = None,
                name: str = "") -> tuple[Building | None, list[Question]]:
    """Reader result + declarations -> building model. Returns (None, questions) when no model can be built.
    The reader's questions come first and are attached to the model, as in `run`."""
    decl = {**_pipeline.DEFAULT_DECLARATION, **(declarations or Declarations()).to_internal()}
    building, questions = _cevir(read.sozluk, proje=decl, ad=name)
    questions = read.sorular + questions
    if building is not None:
        building = building.model_copy(update={"sorular": questions})
    return building, questions


def write_ifc(building: Building, path: str | Path) -> dict:
    """Export the model as IFC 4.3. Returns element counts by kind."""
    return _ifc_yaz(building, Path(path))


def check_ifc(path: str | Path) -> dict:
    """Re-open an IFC file and triangulate every product; returns counts and errors."""
    return _ifc_dogrula(Path(path))


def load_style() -> dict:
    """The drawing style catalog (layer names, pens, dimension settings) the generators and the audits share."""
    return _yukle()


Line = tuple[tuple[float, float], tuple[float, float]]


def audit_section(plan: str | Path, section: str | Path, line_mm: Line, storey_bands_mm: list[tuple[float, float]],
                  style: dict | None = None, tol_mm: float = 1.0) -> AuditResult:
    """Cut walls and columns in a section FILE vs the raw draft plan cut along the same line, per storey band."""
    return _kesit_denetle(Path(plan), Path(section), line_mm, storey_bands_mm, style or _yukle(), tol_mm)


def audit_elevation(plan: str | Path, elevation: str | Path, line_mm: Line,
                    storey_bands_mm: list[tuple[float, float]], style: dict | None = None,
                    tol_mm: float = 1.0) -> AuditResult:
    """Openings drawn on an elevation FILE vs the facade openings of the raw draft plan seen from the same line."""
    return _gorunus_denetle(Path(plan), Path(elevation), line_mm, storey_bands_mm, style or _yukle(), tol_mm)


def audit_roof_plan(plan: str | Path, roof_plan: str | Path, eaves_mm: float, style: dict | None = None,
                    tol_mm: float = 1.0) -> AuditResult:
    """Eaves outline in a roof-plan FILE vs the raw top-storey outline grown by the declared eaves."""
    return _cati_denetle(Path(plan), Path(roof_plan), eaves_mm, style or _yukle(), tol_mm)


def audit_dimensions(drawing: str | Path, dimension_layer: str, body_layers: set[str]) -> DimensionAudit:
    """Every DIMENSION in a section or elevation FILE re-measured from the geometry drawn in the same file."""
    return _olcu_denetle(Path(drawing), dimension_layer, body_layers)
