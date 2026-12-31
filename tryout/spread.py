# SPDX-License-Identifier: LGPL-2.1-or-later
"""Spread apart: how far each part goes at 100 %. Reads the model, changes nothing."""
from collections import namedtuple

import FreeCAD as App

from . import parts

# percent 0..100; up: only upwards; each: every part by itself instead of whole groups;
# keys: only these parts (None = the whole model)
Spread = namedtuple("Spread", "percent up each keys", defaults=(False, False, None))
FAR = 1.5  # at 100 % a part has gone this many times its distance from the middle


def _children(o):
    """Groups and parts directly in this group."""
    inside = [m for m in o.Group if parts.is_container(m) or parts.is_thing(m)]
    nested = {k.Name for m in inside if parts.is_plain_group(m) for k in m.Group}
    return [m for m in inside if m.Name not in nested]


def units(doc, everything, each, keys):
    """[[keys that stay together]]"""
    if keys is not None:
        out = [[k] for k in keys]
        if each or len(out) == 1:
            out = [[k] for k in _leaves(doc, keys, everything)]
        return out
    if each:
        return [[k] for k in everything]
    top = [o for o in doc.Objects if (parts.is_container(o) or parts.is_thing(o)) and not parts._plain_parent(o) and o.getParentGeoFeatureGroup() is None]
    while len(top) == 1 and parts.is_container(top[0]):
        top = _children(top[0])
    return [u for u in (parts.members(o) for o in top) if u]


def _leaves(doc, keys, everything):
    want = set(keys)
    return [k for k in keys if "#" in k] + [k for k in everything if k in want or want & set(parts.carriers(doc, k))]


def _box(points):
    b = App.BoundBox()
    for p in points:
        b.add(p)
    return b


def full(engine, everything, spread):
    """{key: displacement at 100 % in the frame of what carries the part}. Call with the
    view at rest: distances count from the place in the model."""
    boxes = []
    for u in units(engine.doc, everything, spread.each, spread.keys):
        pts = [c for k in u for c in engine.corners(k, True)]
        if pts:
            boxes.append((u, _box(pts)))
    if len(boxes) < 2:
        return {}
    way = _up(boxes) if spread.up else _out(boxes)
    out = {}
    for (u, _), v in zip(boxes, way):
        if v.Length > 1e-6:
            for k in u:
                out[k] = App.Placement(engine.frame(k, True).Rotation.inverted().multVec(v), App.Rotation())
    return out


def _out(boxes):
    c = _box([p for _, b in boxes for p in (App.Vector(b.XMin, b.YMin, b.ZMin), App.Vector(b.XMax, b.YMax, b.ZMax))]).Center
    return [(b.Center - c) * FAR for _, b in boxes]


def _over(a, b):
    """Does a come out above b? Something with a smaller footprint (a screw in a lid, a
    board in a box) does, unless it hangs lower at both ends."""
    small_a = a.XMin >= b.XMin and a.XMax <= b.XMax and a.YMin >= b.YMin and a.YMax <= b.YMax
    small_b = b.XMin >= a.XMin and b.XMax <= a.XMax and b.YMin >= a.YMin and b.YMax <= a.YMax
    if small_a != small_b:
        s, big = (a, b) if small_a else (b, a)
        return (s.ZMax > big.ZMax + 1e-3 or s.ZMin > big.ZMin + 1e-3) == small_a
    return a.Center.z > b.Center.z


def _meet(a, b):
    """One above the other, seen from the top?"""
    return a.XMin < b.XMax and b.XMin < a.XMax and a.YMin < b.YMax and b.YMin < a.YMax


def _up(boxes):
    """Each one goes up until it is free above everything under it, and what is higher in
    the model goes further, like in _out()."""
    bs = [b for _, b in boxes]
    under = {i: set() for i in range(len(bs))}
    for i, a in enumerate(bs):
        for j in range(i):
            if _meet(a, bs[j]):
                if _over(a, bs[j]):
                    under[i].add(j)
                else:
                    under[j].add(i)
    gap = max(2.0, 0.03 * _box([App.Vector(x, y, z) for b in bs for x, y, z in ((b.XMin, b.YMin, b.ZMin), (b.XMax, b.YMax, b.ZMax))]).DiagonalLength)
    lowest = min(b.Center.z for b in bs)
    lift, left = [0.0] * len(bs), set(under)
    while left:
        # the lowest one with nothing left under it; in a circle the one with the least
        i = min(left, key=lambda k: (len(under[k] & left), bs[k].Center.z, k))
        left.remove(i)
        lift[i] = (bs[i].Center.z - lowest) * FAR
        for j in range(len(bs)):
            if j not in left and j != i and _meet(bs[i], bs[j]):
                lift[i] = max(lift[i], bs[j].ZMax + lift[j] + gap - bs[i].ZMin)
    return [App.Vector(0, 0, z) for z in lift]
