# SPDX-License-Identifier: LGPL-2.1-or-later
"""Holes: find the one under the mouse, line up two of them, step along a row."""
import math
from collections import namedtuple

import FreeCAD as App
import Part

from . import parts

# centre and axis in world coordinates as drawn; key = part it belongs to,
# piece = the same or, inside a linked file, the part of that file (a deep key)
Hole = namedtuple("Hole", "key centre axis radius piece", defaults=(None,))
SAME = 0.01  # mm


def _far_round(x):
    """At least half a circle: a hole or the end of a slot, not a rounded corner."""
    r = x.ParameterRange
    return r[1] - r[0] > math.pi - 0.01


def _rings(shape):
    return [e.Curve for e in shape.Edges if isinstance(getattr(e, "Curve", None), Part.Circle) and _far_round(e)]


def _round_face(f):
    s = f.Surface
    if not isinstance(s, (Part.Cylinder, Part.Cone)) or not _far_round(f):
        return None
    if isinstance(s, Part.Cylinder):
        return s.Center, s.Axis, s.Radius
    if isinstance(s, Part.Cone):  # a countersink counts as the hole it leads into
        rings = _rings(f)
        if rings:
            return rings[0].Center, s.Axis, min(c.Radius for c in rings)
    return None


def _end_near(f, centre, axis, point):
    """The end of a cylinder face nearest to a point, on the axis."""
    ts = [(v.Point - centre).dot(axis) for v in f.Vertexes] or [0]
    t = min((min(ts), max(ts)), key=lambda t: abs((point - centre).dot(axis) - t))
    return centre + axis * t


def _picked(engine, info):
    """(key, deep key, picked shape) or None."""
    top = info.get("ParentObject") or engine.doc.getObject(info["Object"])
    sub = info.get("SubName") or info.get("Component", "")
    if top is None or not sub.rsplit(".", 1)[-1].startswith(("Face", "Edge")):
        return None
    key, piece = parts.key_of(top, sub), parts.deep_key(top, sub)
    s = top.getSubObject(sub)
    if key is None or piece is None or s is None or not hasattr(s, "ShapeType"):
        return None
    return key, piece, s


def axis_under(engine, info):
    """(deep key, point, direction) of a round face, round edge or straight edge, as drawn."""
    found = _picked(engine, info)
    if found is None:
        return None
    _, piece, s = found
    c = s.Surface if s.ShapeType == "Face" else getattr(s, "Curve", None)
    if isinstance(c, (Part.Cylinder, Part.Cone, Part.Toroid, Part.Circle)):
        p, d = c.Center, c.Axis
    elif isinstance(c, Part.Line) and s.Vertexes:
        ends = s.Vertexes[0].Point, s.Vertexes[-1].Point
        p, d = (ends[0] + ends[1]) * 0.5, ends[1] - ends[0]
    else:
        return None
    m = engine.drawn_from_model(piece)
    return piece, m.multVec(p), m.Rotation.multVec(d).normalize()


def under(engine, info):
    """Hole for what the view picked (getObjectInfo), or None. A click on the round
    wall, on the edge, or on the flat face right next to the edge all count."""
    found = _picked(engine, info)
    if found is None:
        return None
    key, piece, s = found
    m = engine.drawn_from_model(piece)
    p = m.inverse().multVec(App.Vector(info["x"], info["y"], info["z"]))
    found = None
    if s.ShapeType == "Face":
        r = _round_face(s)
        if r:
            c, a, radius = r
            found = (_end_near(s, c, a, p), a, radius)
        else:
            near = [(abs((p - c.Center).Length - c.Radius) / c.Radius, c) for c in _rings(s)]
            near = min(near, key=lambda x: x[0], default=None)
            if near and near[0] < 0.8:
                found = (near[1].Center, near[1].Axis, near[1].Radius)
    elif isinstance(getattr(s, "Curve", None), Part.Circle) and _far_round(s):
        found = (s.Curve.Center, s.Curve.Axis, s.Curve.Radius)
    if not found:
        return None
    return Hole(key, m.multVec(found[0]), m.Rotation.multVec(found[1]).normalize(), found[2], piece)


def line_up(moving, target):
    """World placement that puts the moving hole's axis on the target's axis, with the
    smallest turn. The part keeps its place along the axis."""
    a, b = App.Vector(moving.axis), App.Vector(target.axis)
    if a.dot(b) < 0:
        b = b * -1
    turn = App.Rotation(a, b) if a.cross(b).Length > 1e-7 else App.Rotation()
    gap = target.centre - moving.centre
    across = gap - b * gap.dot(b)
    return App.Placement(across, App.Rotation()).multiply(App.Placement(App.Vector(), turn, moving.centre))


def row(engine, hole):
    """Centres of the equal, parallel holes in one straight line through this hole,
    in order; [centre] when it is alone."""
    doc = engine.doc
    top, sub = parts.selection_path(doc, hole.piece or hole.key)
    shape = doc.getObject(top).getSubObject(sub) if sub else Part.getShape(doc.getObject(top))
    if shape is None or shape.isNull():
        return [hole.centre]
    m = engine.drawn_from_model(hole.piece or hole.key)
    axis, c0 = hole.axis, hole.centre
    rounds = [(f.Surface.Center, f.Surface.Axis, f.Surface.Radius) for f in shape.Faces
              if isinstance(f.Surface, Part.Cylinder) and _far_round(f)]
    rounds += [(c.Center, c.Axis, c.Radius) for c in _rings(shape)]
    flat = []  # (offset across the axis, radius) of everything round and parallel
    for c, a, radius in rounds:
        if m.Rotation.multVec(a).cross(axis).Length < 1e-4:
            d = m.multVec(c) - c0
            flat.append((d - axis * d.dot(axis), radius))
    # a countersink or counterbore was clicked: the hole inside it counts as well
    radii = [hole.radius] + [r for d, r in flat if d.Length < SAME]
    spots = []
    for d, r in flat:
        if d.Length > SAME and any(abs(r - x) < SAME for x in radii) and not any((d - x).Length < SAME for x in spots):
            spots.append(d)
    best, best_score = [], (0, 0)
    for d in spots:
        u = App.Vector(d).normalize()
        line = [x for x in spots if x.cross(u).Length < SAME]
        score = (len(line), -min(x.Length for x in line))
        if score > best_score:
            best, best_score = line, score
            along = u
    if not best:
        return [c0]
    if max(along, key=abs) < 0:
        along = along * -1
    return [c0 + x for x in sorted(best + [App.Vector()], key=lambda x: x.dot(along))]


class Row:
    """The next/previous buttons. on_target: the part steps along the target's row;
    otherwise its own holes step past the one target hole."""

    def __init__(self, centres, start, on_target):
        self.centres, self.on_target = centres, on_target
        self.at = min(range(len(centres)), key=lambda i: (centres[i] - start).Length)
        self.axis = None

    def step(self, by):
        """World shift for one step, or None at the end of the row."""
        n = self.at + by
        if not 0 <= n < len(self.centres):
            return None
        d = self.centres[n] - self.centres[self.at]
        self.at = n
        return d if self.on_target else d * -1


def find_row(engine, moving, target):
    """moving: the hole on the moving part before it was lined up."""
    r = row(engine, target)
    if len(r) > 1:
        return Row(r, target.centre, True)
    now = row(engine, moving)
    return Row(now, moving.centre, False) if len(now) > 1 else None
