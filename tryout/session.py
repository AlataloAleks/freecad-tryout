# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything the tool knows about one document: selection, undo, actions.
No Qt and no mouse here, so tests and scripts can use it directly."""
import math

import FreeCAD as App

from . import layouts, parts
from .engine import EMPTY, Engine

AXES = (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1))


def _tiny(p):
    return p.Base.Length < 1e-7 and p.Rotation.Angle < 1e-9


class Session:
    def __init__(self, doc):
        self.doc = doc
        self.engine = Engine(doc)
        self.history = [EMPTY]
        self.at = 0
        self.keys = []        # selected parts
        self.picked = None    # key that was clicked last
        self.level = 0        # 0 = the part, 1 = the group it sits in, 2 = bigger ...
        self.name = ""
        self.layout_file = None  # only for tests; normally next to the model
        self.row = None       # hole row for next/previous, see holes.py

    state = property(lambda self: self.engine.state)

    # ------------------------------------------------------------------ selection
    def units(self, key, level):
        lv = parts.levels(self.doc, key)
        return lv[min(level, len(lv) - 1)]

    def pick(self, key, level=0, add=False):
        """Select what the person means; add=True adds or takes away (Ctrl)."""
        self.row = None
        if key is None:
            if not add:
                self.keys, self.picked, self.name = [], None, ""
            return
        name, keys = self.units(key, level)
        if add and self.keys:
            if set(keys) <= set(self.keys):
                keys = [k for k in self.keys if k not in keys]
            else:
                keys = self.keys + [k for k in keys if k not in self.keys]
        self.set_keys(keys)
        self.picked, self.level = key, level
        if not add or len(self.keys) == 1:
            self.name = name if self.keys else ""

    def set_keys(self, keys):
        self.keys = parts.without_nested(self.doc, [k for k in keys if parts.exists(self.doc, k)])
        n = len(self.keys)
        self.name = "" if not n else parts.label(self.doc, self.keys[0]) if n == 1 else "%d parts" % n

    def in_group(self):
        return self.picked is not None and parts.exists(self.doc, self.picked) and len(parts.levels(self.doc, self.picked)) > 1

    # ----------------------------------------------------------------------- undo
    def commit(self, state):
        """Show this state and remember it as one undo step."""
        moves = {k: p for k, p in state.moves.items() if not _tiny(p)}
        state = state._replace(moves=moves)
        self.engine.apply(state)
        if state != self.history[self.at]:
            self.history[self.at + 1:] = [state]
            self.at += 1

    can_undo = property(lambda self: self.at > 0)
    can_redo = property(lambda self: self.at < len(self.history) - 1)

    def undo(self, step=-1):
        if 0 <= self.at + step < len(self.history):
            self.at += step
            self.row = None
            self.engine.apply(self.history[self.at])

    def redo(self):
        self.undo(+1)

    # --------------------------------------------------------------------- moving
    def begin_move(self):
        """Remember where the selected parts are; then call moved_by() as often as needed."""
        s, e = self.state, self.engine
        self._from = [(k, e.frame(k), s.moves.get(k, App.Placement())) for k in self.keys]
        for k, _, disp in self._from:
            e.set_move(k, disp)  # makes sure the nodes are known
        e._dragging = True

    def moved_by(self, world):
        """Move the parts by a world placement, counted from begin_move()."""
        for k, f, disp in self._from:
            self.engine.set_move(k, f.inverse().multiply(world).multiply(f).multiply(disp))

    def end_move(self, world):
        self.engine._dragging = False
        moves = dict(self.state.moves)
        if world is not None:
            for k, f, disp in self._from:
                moves[k] = f.inverse().multiply(world).multiply(f).multiply(disp)
        for k in set(self.engine._moved) - set(moves):
            self.engine._unmove(k)
        self.commit(self.state._replace(moves=moves))

    def move(self, world):
        if self.keys:
            self.begin_move()
            self.end_move(world)

    def shift(self, vector):
        self.move(App.Placement(App.Vector(vector), App.Rotation()))

    def turn(self, axis, degrees):
        """Turn about the middle of the selected parts; axis 0, 1, 2 = X, Y, Z."""
        c = self.engine.centre(self.keys)
        self.move(App.Placement(App.Vector(), App.Rotation(AXES[axis], degrees), c))

    def offset(self):
        """How far the selection's middle is from its start, and how far it is turned."""
        if not self.keys:
            return App.Vector(), 0.0
        k = self.keys[0]
        e = self.engine
        c0, c1 = self._middle(k, True), self._middle(k, False)
        r = e.drawn_from_model(k).Rotation
        return c1 - c0, math.degrees(r.Angle)

    def _middle(self, key, original):
        c = self.engine.corners(key, original)
        if not c:
            return self.engine.frame(key, original).multiply(self.engine._value(key, original)).Base
        return sum(c, App.Vector()) / 8.0

    def set_offset(self, axis, mm):
        now, _ = self.offset()
        self.shift(AXES[axis] * (mm - now[axis]))

    # A later "Keep this position in the model" belongs here: for each selected part
    # write its displacement into Placement inside doc.openTransaction(), or refuse
    # with a reason when an expression drives Placement. Not built on purpose.

    # -------------------------------------------------------------------- showing
    def everything(self):
        return [o.Name for o in self.doc.Objects if parts.is_thing(o)]

    def nothing_drawn(self):
        """True when the model has parts but every one of them is switched off."""
        t = self.everything()
        return bool(t) and not any(self.engine.is_drawn(k) for k in t)

    def show_model_hidden(self):
        """For a model saved without view data: draw all parts, in the view only."""
        up = {p.Name for k in self.everything() for p in parts.geo_parents(self.doc.getObject(k))}
        self.commit(self.state._replace(shown=frozenset(self.everything()) | up))

    def hide(self):
        s = self.state
        self.commit(s._replace(hidden=s.hidden | set(self.keys), shown=s.shown - set(self.keys)))

    def show_only(self):
        if not self.keys:
            return
        keep, hide = set(self.keys), set()
        pieces = {parts.split(k)[0] for k in keep if "#" in k}
        for k in self.everything():
            o = self.doc.getObject(k)
            if k in keep or keep & {p.Name for p in parts.geo_parents(o)}:
                continue
            if k in pieces:
                hide |= {"%s#%d" % (k, i) for i in range(o.ElementCount)} - keep
            elif self.engine.is_drawn(k):
                hide.add(k)
        self.commit(self.state._replace(hidden=self.state.hidden - keep | hide))

    def toggle_clear(self):
        s, keys = self.state, set(self.keys)
        self.commit(s._replace(clear=s.clear - keys if keys and keys <= s.clear else s.clear | keys))

    def show_all(self):
        self.commit(self.state._replace(hidden=frozenset(), clear=frozenset()))

    # ------------------------------------------------------------------- put back
    def put_back(self):
        """The selected parts, and parts inside them, go back; hidden stays hidden."""
        keys = set(self.keys)
        gone = [k for k in self.state.moves if k in keys or parts.split(k)[0] in keys
                or keys & {p.Name for p in parts.geo_parents(self.doc.getObject(parts.split(k)[0]))}]
        self.commit(self.state._replace(moves={k: v for k, v in self.state.moves.items() if k not in gone}))

    def put_everything_back(self):
        """The view as FreeCAD draws the model. One undo step, so Undo brings the try-out back."""
        self.engine._dragging = False
        for k in set(self.engine._moved) - set(self.state.moves):
            self.engine._unmove(k)  # a drag that was broken off
        self.row = None
        self.commit(EMPTY)

    # -------------------------------------------------------------------- layouts
    def _file(self):
        return self.layout_file or layouts.path_for(self.doc)

    def layout_names(self):
        try:
            return [x["name"] for x in layouts.load(self._file())["layouts"]]
        except layouts.LayoutError:
            return []

    def save_layout(self, name):
        name = name.strip()
        if not name:
            raise layouts.LayoutError("Give the layout a name.")
        path = self._file()
        data = layouts.load(path)
        new = layouts.to_dict(self.doc, self.state, name, self._own_centre)
        old = layouts.find(data, name)
        if old is not None:
            old.update(new)
        else:
            data["layouts"].append(new)
        layouts.store(path, data)

    def _own_centre(self, key):
        return self.engine.frame(key, True).inverse().multVec(self._middle(key, True))

    def open_layout(self, name):
        """Returns the labels of parts that were not found."""
        lay = layouts.find(layouts.load(self._file()), name)
        if lay is None:
            raise layouts.LayoutError("There is no layout called %s." % name)
        state, missing = layouts.from_dict(self.doc, lay)
        self.row = None
        self.commit(state)
        return missing

    def rename_layout(self, old, new):
        path, new = self._file(), new.strip()
        data = layouts.load(path)
        if not new:
            raise layouts.LayoutError("Give the layout a name.")
        if new != old and layouts.find(data, new):
            raise layouts.LayoutError("There is already a layout called %s." % new)
        layouts.find(data, old)["name"] = new
        layouts.store(path, data)

    def delete_layout(self, name):
        path = self._file()
        data = layouts.load(path)
        data["layouts"] = [x for x in data["layouts"] if x["name"] != name]
        layouts.store(path, data)
