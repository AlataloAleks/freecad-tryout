# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything the tool knows about one document: selection, undo, actions.
No Qt and no mouse here, so tests and scripts can use it directly."""
import math
import os

import FreeCAD as App

from . import joints, layouts, parts
from .engine import EMPTY, Engine
from .spread import Spread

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
        self.joint_note = ""  # what is wrong with the joints file, for the user
        self._read_from, self._raw = None, []
        self.read_joints()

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
        if self.state != self.history[self.at]:
            self.slid()  # a slider that was moved with the keys a moment ago
        if 0 <= self.at + step < len(self.history):
            self.at += step
            self.row = None
            self.engine.apply(self.history[self.at])

    def redo(self):
        self.undo(+1)

    # --------------------------------------------------------------------- joints
    def _joint_file(self):
        return self.joint_file or layouts.path_for(self.doc, "joints")

    joint_file = None  # only for tests; normally next to the model

    def read_joints(self, again=False):
        """Load the joints file when it is new or changed. True when something changed."""
        try:
            path = self._joint_file()
            now = (path, os.stat(path).st_mtime_ns) if os.path.exists(path) else None
        except layouts.LayoutError:
            now = None
        if now == self._read_from and not again:
            return False
        self._read_from = now
        self.joint_note, self._raw = "", []
        if now:
            try:
                self._raw = joints.load(now[0])["joints"]
            except layouts.LayoutError as e:
                self.joint_note = str(e)
        self.engine._dragging = False
        self._rig()
        self.engine.apply(self.state)
        return True

    def _rig(self):
        self.engine._up.clear()  # objects may have come, gone or changed groups
        rig = joints.Rig(self.engine, self._raw) if self._raw else None
        self.engine.rig = rig
        self.engine.linked = rig.documents(self.doc) - {self.doc.Name} if rig else set()
        if rig:
            self.joint_note = "\n".join(rig.notes)

    def model_changed(self):
        self._rig()
        self.engine.reapply()

    joints = property(lambda self: self.engine.rig.joints if self.engine.rig else {})

    def joint_value(self, name):
        return self.engine.rig.value(self.state.joints, name)

    def slide(self, joints=None, spread=0):
        """Show other joint values {name: value} or another spread, for every mouse step.
        Not an undo step until slid() is called."""
        s = self.state
        if joints:
            now = dict(s.joints)
            for n, v in joints.items():
                j = self.joints.get(n)
                if j is None:
                    continue  # its parts are gone since
                now[n] = j.clamp(v)
                if abs(now[n] - j.start) < 1e-9:
                    del now[n]
            s = s._replace(joints=now)
        if spread != 0:
            s = s._replace(spread=spread if spread and spread.percent > 0 else None)
        self.engine.state = s
        self.engine.place()
        self.engine._dragging = True  # from the second step on the nodes are known

    def slid(self):
        """The slider was let go: one undo step."""
        self.engine._dragging = False
        self.row = None
        self.commit(self.state)

    def set_joints(self, values):
        self.slide(values)
        self.slid()

    def reset_joints(self):
        self.commit(self.state._replace(joints={}))

    def set_spread(self, percent, up=False, each=False, only_selected=False):
        self.slide(spread=self.spread_for(percent, up, each, only_selected))
        self.slid()

    def spread_for(self, percent, up, each, only_selected):
        return Spread(percent, up, each, tuple(self.keys) if only_selected and self.keys else None)

    def raw_joint(self, name):
        return next(x for x in self._raw if x["name"] == name)

    def write_joint(self, old_name, raw):
        """Make a joint (old_name None) or change one, in the file next to the model."""
        path = self._joint_file()
        data = joints.load(path)
        joints.change(data, old_name, raw)
        layouts.store(path, data)
        new = raw["name"]
        if old_name and new != old_name:
            for i, s in enumerate(self.history):
                if old_name in s.joints:
                    self.history[i] = s._replace(joints={new if k == old_name else k: v for k, v in s.joints.items()})
            self.engine.state = self.history[self.at]
        self.read_joints(again=True)

    def delete_joint(self, name):
        path = self._joint_file()
        data = joints.load(path)
        joints.remove(data, name)
        layouts.store(path, data)
        self.read_joints(again=True)

    # --------------------------------------------------------------------- moving
    def begin_move(self):
        """Remember where the selected parts are; then call moved_by() as often as needed."""
        s, e = self.state, self.engine
        self._from = [(k, e.frame(k).multiply(e.before(k)), s.moves.get(k, App.Placement())) for k in self.keys]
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
            return self.engine.place_of(key, original).Base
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
        # joints of which every part is selected, or sits inside a selected part
        inside = lambda k: k in keys or not keys.isdisjoint(parts.carriers(self.doc, k))
        still = {}
        for n, v in self.state.joints.items():
            mine = [k for k, seat in self.engine.rig.seats.items() if seat[2] == n] if self.engine.rig else []
            if not mine or not all(inside(k) for k in mine):
                still[n] = v
        self.commit(self.state._replace(moves={k: v for k, v in self.state.moves.items() if k not in gone}, joints=still))

    def put_everything_back(self):
        """The view as FreeCAD draws the model. One undo step, so Undo brings the try-out back."""
        self.engine._dragging = False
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
        missing += ["joint " + n for n in state.joints if n not in self.joints]
        state = state._replace(joints={n: self.joints[n].clamp(v) for n, v in state.joints.items() if n in self.joints})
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
