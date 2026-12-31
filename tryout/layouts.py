# SPDX-License-Identifier: LGPL-2.1-or-later
"""Layouts in <model name>.layouts.json next to the model. Plain, readable JSON.

"move" is in mm and "turn" is an axis, an angle in degrees and the point it turns
about: first turn, then move. Both in the frame of the App::Part that holds the
part (for most models: the model's own axes). "joints" are the numbers of the joints
that are not at their start, "spread" is how far the parts are pulled apart. Unknown
entries are kept as they are.
"""
import datetime
import json
import math
import os

import FreeCAD as App

from . import parts
from .engine import State
from .spread import Spread


class LayoutError(Exception):
    """Text for the user."""


def path_for(doc, kind="layouts"):
    if not doc.FileName:
        raise LayoutError("Save the model first. %s are kept in a file next to it." % kind.capitalize())
    return "%s.%s.json" % (os.path.splitext(doc.FileName)[0], kind)


def load(path, kind="layouts"):
    """The whole file; an empty one when there is none. kind: layouts or joints."""
    if not os.path.exists(path):
        return {"format": "tryout-" + kind, "version": 1, kind: []}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("format") != "tryout-" + kind:
            raise ValueError('it does not say "format": "tryout-%s"' % kind)
        if not isinstance(data.get(kind), list) or not all(isinstance(x, dict) and isinstance(x.get("name"), str) for x in data[kind]):
            raise ValueError('"%s" must be a list in which everything has a "name"' % kind)
        return data
    except (ValueError, OSError) as e:
        raise LayoutError("Cannot read %s: %s. The file is left as it is." % (os.path.basename(path), e))


def store(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except OSError as e:
        raise LayoutError("Cannot write %s: %s" % (os.path.basename(path), e.strerror))


def find(data, name):
    return next((x for x in data["layouts"] if x["name"] == name), None)


def _r(v, n=6):
    return [round(x, n) + 0.0 for x in v]


def to_dict(doc, state, name, centre_of):
    """centre_of(key) gives the point a turn is written about."""
    out = []
    for key in sorted(set(state.moves) | state.hidden | state.clear | state.shown):
        if not parts.exists(doc, key):
            continue
        d = {"part": key, "label": doc.getObject(parts.split(key)[0]).Label}
        p = state.moves.get(key)
        if p is not None:
            if p.Rotation.Angle > 1e-9:
                c, r = centre_of(key), p.Rotation
                d["move"] = _r(p.multVec(c) - c)
                d["turn"] = {"axis": _r(r.Axis, 9), "angle": round(math.degrees(r.Angle), 7),
                             "about": _r(c)}
            else:
                d["move"] = _r(p.Base)
        for word, keys in (("hidden", state.hidden), ("see_through", state.clear), ("shown", state.shown)):
            if key in keys:
                d[word] = True
        out.append(d)
    lay = {"name": name, "saved": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "parts": out,
           "joints": {k: round(v, 6) for k, v in state.joints.items()}, "spread": None}
    if state.spread:
        x = state.spread
        lay["spread"] = {"percent": round(x.percent, 3), "way": "up" if x.up else "all", "by": "parts" if x.each else "groups"}
        if x.keys is not None:
            lay["spread"]["parts"] = list(x.keys)
    return lay


def _find_key(doc, d):
    key = str(d.get("part", ""))
    if key and parts.exists(doc, key):
        return key
    same = doc.getObjectsByLabel(d["label"]) if d.get("label") else []
    if len(same) == 1:  # made again under another internal name
        index = parts.split(key)[1] if key else None
        k = same[0].Name + ("" if index is None else "#%d" % index)
        if parts.exists(doc, k):
            return k
    return None


def from_dict(doc, layout):
    """(State, [labels of parts that are missing or have unusable values])"""
    moves, hidden, clear, shown, missing = {}, set(), set(), set(), []
    for d in layout.get("parts", []):
        try:
            key = _find_key(doc, d)
            if key is None:
                missing.append(str(d.get("label") or d.get("part") or "?"))
                continue
            move = App.Vector(*d["move"]) if "move" in d else None
            if "turn" in d:
                t = d["turn"]
                rot, c = App.Rotation(App.Vector(*t["axis"]), float(t["angle"])), App.Vector(*t["about"])
                moves[key] = App.Placement((move or App.Vector()) + c - rot.multVec(c), rot)
            elif move is not None:
                moves[key] = App.Placement(move, App.Rotation())
            for word, keys in (("hidden", hidden), ("see_through", clear), ("shown", shown)):
                if d.get(word):
                    keys.add(key)
        except (ValueError, TypeError, KeyError, AttributeError):
            missing.append(str(d.get("label", "?")) if isinstance(d, dict) else "?")
    joints, spread = {}, None
    for name, v in (layout.get("joints") or {}).items():
        if isinstance(v, (int, float)):
            joints[name] = float(v)
    x = layout.get("spread")
    if isinstance(x, dict) and isinstance(x.get("percent"), (int, float)) and x["percent"] > 0:
        keys = x.get("parts")
        if keys is not None:
            missing += [str(k) for k in keys if not parts.exists(doc, str(k))]
            keys = tuple(str(k) for k in keys if parts.exists(doc, str(k)))
        spread = Spread(min(100.0, float(x["percent"])), x.get("way") == "up", x.get("by") == "parts", keys)
    return State(moves, frozenset(hidden), frozenset(clear), frozenset(shown), joints, spread), missing
