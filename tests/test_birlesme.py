"""V6: wall ends seated on the element they stop at, so the wall union has one hole per room."""
import json
import math

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from bina.geometri.birlesme import JOIN_SNAP_MM, OVERLAP_MM, seat_wall_ends


def _rot(pts, deg):
    a = math.radians(deg)
    return [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in pts]


def test_wedge_slit_at_a_column_is_closed_and_the_outline_does_not_move():
    col = Polygon(_rot([(0, 0), (500, 0), (500, 500), (0, 500)], -0.7))
    # wall drawn 0.02 deg off the column and stopping 0.05 mm short of it: a wedge slit, no contact
    wall = Polygon(_rot([(500.05, 100), (4000, 100), (4000, 400), (500.05, 400)], -0.72))
    assert col.distance(wall) > 0 and unary_union([col, wall]).geom_type == "MultiPolygon"
    (w2,), moved = seat_wall_ends([wall], [col])
    assert moved == 2
    u = unary_union([col, w2])
    assert u.geom_type == "Polygon"
    # corners moved along the wall axis only, by at most snap + overlap
    for a, b in zip(list(wall.exterior.coords), list(w2.exterior.coords)):
        assert math.dist(a, b) <= JOIN_SNAP_MM + OVERLAP_MM + 1e-9
    # the overlap is inside the column: the union's outline is the two bodies' outline within the overlap
    assert u.hausdorff_distance(unary_union([col.buffer(0), wall])) <= OVERLAP_MM + 0.06


def test_free_end_and_far_neighbour_are_left_alone():
    col = Polygon([(0, 0), (500, 0), (500, 500), (0, 500)])
    wall = Polygon([(500 + JOIN_SNAP_MM + 0.2, 100), (4000, 100), (4000, 400), (500 + JOIN_SNAP_MM + 0.2, 400)])
    (w2,), moved = seat_wall_ends([wall], [col])
    assert moved == 0 and w2.equals(wall)


def test_examples_wall_union_has_one_hole_per_room(tmp_path):
    from examples.kurgu_ev import tasarim as kurgu
    from examples.turev_ev import tasarim as turev
    from pipeline import run
    from bina.geometri.cokgen import shapely_e
    from bina.sema import Bina
    for name, mod in (("kurgu", kurgu), ("turev", turev)):
        draft = mod.yaz(tmp_path / f"{name}.dxf")
        run(draft, tmp_path / name, proje=mod.DECLARATION, denizlik_m=mod.SILL_M)
        b = Bina.model_validate(json.loads((tmp_path / name / "model.json").read_text(encoding="utf-8")))
        for k in b.katlar:
            u = unary_union([shapely_e(d.prizma.taban) for d in k.duvarlar] + [shapely_e(c.prizma.taban) for c in k.kolonlar])
            assert u.geom_type == "Polygon", (name, k.no)
            holes = [Polygon(h) for h in u.interiors]
            assert len(holes) == len(k.mahaller), (name, k.no)
            for m in k.mahaller:   # every room lies in its own hole
                c = shapely_e(m.sinir).representative_point()
                assert sum(h.contains(c) for h in holes) == 1


def test_a_corner_already_on_the_face_is_not_moved():
    """Clean drawings stay exactly as read (benchmark `none` max error stays 0.0 mm)."""
    col = Polygon([(0, 0), (500, 0), (500, 500), (0, 500)])
    wall = Polygon([(500, 100), (4000, 100), (4000, 400), (500, 400)])
    (w2,), moved = seat_wall_ends([wall], [col])
    assert moved == 0 and w2.equals(wall)
