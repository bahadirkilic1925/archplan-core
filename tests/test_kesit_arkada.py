"""Beyond items in sections: coplanar order and no strips (found while closing V6)."""
import json
from pathlib import Path

from bina.sema import Bina
from pipeline import _section_lines
from turet.kesit import SLIVER_MM, kesit_ogeleri
from turet.stil import yukle

ROOT = Path(__file__).resolve().parents[1]


def _items(example, line):
    b = Bina.model_validate(json.loads((ROOT / "examples" / example / "cikti" / "model.json").read_text(encoding="utf-8")))
    og, _ = kesit_ogeleri(b, _section_lines(b)[line], yukle())
    return [o for o in og if o.katman in ("arkada", "uzak")]


def test_a_beam_in_its_walls_plane_does_not_cut_the_wall():
    """Fictional house A-A: beam K1.G006 and wall K1.G006 are 0.1 mm apart in depth. The wall is drawn whole,
    whichever centroid the drafting noise puts in front."""
    items = _items("kurgu_ev", "A")
    assert not any("kiris" in o.eleman_id for o in items)
    assert sum(o.eleman_id == "kat1-duvar-K1.G006" for o in items) == 1


def test_no_beyond_strip_thinner_than_a_millimetre():
    from shapely.geometry import Polygon
    for ex in ("kurgu_ev", "turev_ev"):
        for line in ("A", "B"):
            for o in _items(ex, line):
                p = Polygon(o.koseler if hasattr(o, "koseler") else next(v for v in o.__dict__.values() if isinstance(v, tuple)))
                x0, z0, x1, z1 = p.bounds
                assert min(x1 - x0, z1 - z0) >= SLIVER_MM, (ex, line, o.eleman_id)
