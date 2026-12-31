# SPDX-License-Identifier: LGPL-2.1-or-later
"""View-only moving, hiding and see-through for one document.

THE RULE: nothing here writes to a document object or a view provider property.
Only values in the Coin scene graph (what is drawn) are changed:
  move         the SoTransform that FreeCAD itself fills from the Placement
  hide         whichChild of the part's display switch
  see-through  an extra SoMaterial in front of the part's scene
So Placement, expressions, Visibility and the "modified" flag stay as they are,
and saving writes the originals.

FreeCAD writes the original value into these nodes again when the object is
touched (a recompute, a new Placement). reapply() notices that the node no longer
holds our value, takes the new value as the original and puts ours on top.

A part inside a linked file is drawn from the nodes of that other file. Joints move
those nodes, so every link to that file and its own window show the same pose until
the panel is closed. Its document is not touched either.
"""
from collections import namedtuple

import FreeCAD as App
from pivy import coin

from . import parts
from .spread import full

# moves: {key: App.Placement}, displacement by hand in the frame of the App::Part that
#        holds the part (the model's frame when there is none).
# hidden, clear, shown: frozensets of keys ("shown": hidden in the model, drawn here)
# joints: {joint name: value}, only those that are not at their start
# spread: spread.Spread or None
# A part is drawn at  spread * by hand * joint * place in the model.
State = namedtuple("State", "moves hidden clear shown joints spread", defaults=({}, None))
EMPTY = State({}, frozenset(), frozenset(), frozenset())
NOWHERE = App.Placement()
CLEARNESS = 0.75


def _is(node, cls):
    return node.isOfType(cls.getClassTypeId())


def _kids(node):
    return list(node.getChildren() or [])


def _same(a, b):
    return a is not None and b is not None and int(a.this) == int(b.this)


def _read(t):
    return tuple(t.translation.getValue().getValue()), tuple(t.rotation.getValue().getValue())


def _placement(v):
    return App.Placement(App.Vector(*v[0]), App.Rotation(*v[1]))


def _write(t, v):
    t.translation.setValue(*v[0])
    t.rotation.setValue(*v[1])


class Nodes:
    """The three Coin nodes of one part, looked up fresh from FreeCAD."""

    def __init__(self, doc, key):
        o, index = parts.find(doc, key)
        self.root = self.transform = self.switch = None
        vp = getattr(o, "ViewObject", None)
        root = getattr(vp, "RootNode", None)
        if root is None:
            return
        kids = _kids(root)
        switch = next((c for c in kids if _is(c, coin.SoSwitch)), None)
        if index is None:
            self.root, self.switch = root, switch
            self.transform = next((c for c in kids if _is(c, coin.SoTransform)), None)
            return
        if switch is None or not switch.getNumChildren():
            return
        pieces = [c for c in _kids(switch.getChild(0)) if _is(c, coin.SoSwitch)]
        if index >= len(pieces) or not pieces[index].getNumChildren():
            return
        self.switch, self.root = pieces[index], pieces[index].getChild(0)
        for n in [self.root] + _kids(self.root):
            if _is(n, coin.SoGroup):
                self.transform = next((c for c in _kids(n) if _is(c, coin.SoTransform)), None)
                if self.transform is not None:
                    return


class Moved:
    """One transform node that does not hold FreeCAD's own value now."""

    def __init__(self, node, value, where):
        self.node, self.original, self.written, self.where, self.owner = node, value, value, where, None


_held = {}  # {address of the node: Moved}, for all documents: two models can show the same file


def _record(node):
    rec = _held.get(int(node.this))
    return rec if rec and _read(node) == rec.written else None


class Engine:
    def __init__(self, doc):
        self.doc, self.name = doc, doc.Name
        self.state = EMPTY
        self.rig = None      # joints.Rig, when the model has joints
        self.linked = set()  # names of linked documents that hold parts of joints
        self.paused = False  # True: leave the parts of linked files alone, another model is active
        self._moved = {}   # key: Moved
        self._joint = {}   # key: displacement by joints
        self._apart = {}   # key: displacement by Spread apart
        self._full = {}    # key: the same at 100 %, for self._full_for
        self._full_for = None
        self._switched = {}  # key: [node, original whichChild, value we wrote]
        self._clear = {}   # key: (root, material)
        self._up = {}      # key: what carries it, see parts.carriers
        self._boxes = {}   # key: corners of the untouched part in its own frame

    # ------------------------------------------------------------- change the view
    def apply(self, state):
        """Make the view show this state. Parts that do not exist are skipped."""
        self.state = state
        self.place()
        want = {k: 0 for k in state.shown}
        want.update({k: -1 for k in state.hidden})
        for key in set(self._switched) - set(want):
            self._unswitch(key)
        for key, which in want.items():
            self._set_switch(key, which)
        for key in set(self._clear) - state.clear:
            self._unclear(key)
        for key in state.clear:
            self._set_clear(key)

    def reapply(self):
        """The model may have changed: look everything up again."""
        self._boxes.clear()
        self._up.clear()
        self._full_for = None
        self.apply(self.state)

    def place(self):
        """Every part to where the state says: by hand, by joints and spread apart."""
        s, before = self.state, set(self._moved)
        self._joint = self.rig.displacements(s.joints) if self.rig and s.joints else {}
        if self.paused:
            self._joint = {k: v for k, v in self._joint.items() if "/" not in k}
        self._apart = {}
        if s.spread and s.spread.percent > 0:
            share = s.spread.percent / 100.0
            self._apart = {k: App.Placement(p.Base * share, App.Rotation()) for k, p in self._spread_full(s.spread).items()}
        want = set(s.moves) | set(self._joint) | set(self._apart)
        for key in set(self._moved) - want:
            self._unmove(key)
        for key in want:
            self.set_move(key, s.moves.get(key, NOWHERE))
        for key in before | want:  # a box changes with the parts inside it
            for k in self._carriers(key):
                self._boxes.pop(k, None)

    def _carriers(self, key):
        if key not in self._up:
            self._up[key] = parts.carriers(self.doc, key)
        return self._up[key]

    def _where(self, key):
        o, _ = parts.find(self.doc, key)
        return (o.Document.Name, o.Name) if o is not None else ("", "")

    def _spread_full(self, spread):
        """Measured with the view at rest, so 0 to 100 % is the same way every time."""
        what = spread._replace(percent=0)
        if self._full_for != what:
            everything = [o.Name for o in self.doc.Objects if parts.is_thing(o)]
            dragging, self._dragging = self._dragging, False
            for key in list(self._moved):
                self._unmove(key)
            self._boxes.clear()
            self._full, self._full_for = full(self, everything, spread), what
            self._dragging = dragging
        return self._full

    def before(self, key):
        """What goes on top of a move by hand."""
        return self._apart.get(key, NOWHERE)

    def set_move(self, key, hand):
        """Direct move, also used for every mouse step while dragging."""
        rec = self._moved.get(key)
        if rec is None or not self._dragging:
            node = Nodes(self.doc, key).transform
            if node is None:
                self._moved.pop(key, None)
                return
            rec = _record(node)
            if rec is None:
                rec = _held[int(node.this)] = Moved(node, _read(node), self._where(key))
            rec.owner = self
            self._moved[key] = rec
        p = hand
        if key in self._apart:
            p = self._apart[key].multiply(p)
        if key in self._joint:
            p = p.multiply(self._joint[key])
        p = p.multiply(_placement(rec.original))
        _write(rec.node, (tuple(p.Base), p.Rotation.Q))
        rec.written = _read(rec.node)

    _dragging = False  # True: nodes are known to be current, skip the look-up

    def _unmove(self, key):
        rec = self._moved.pop(key, None)
        if rec and rec.owner is self:
            if _read(rec.node) == rec.written:
                _write(rec.node, rec.original)
            if _held.get(int(rec.node.this)) is rec:
                del _held[int(rec.node.this)]

    def _set_switch(self, key, which):
        node = Nodes(self.doc, key).switch
        if node is None:
            self._switched.pop(key, None)
            return
        now, rec = node.whichChild.getValue(), self._switched.get(key)
        if rec is None or not _same(rec[0], node) or now != rec[2]:
            rec = self._switched[key] = [node, now, now]
        if now != which:
            node.whichChild.setValue(which)
        rec[2] = which

    def _unswitch(self, key):
        node, original, ours = self._switched.pop(key)
        if node.whichChild.getValue() == ours:
            node.whichChild.setValue(original)

    def forget_visibility(self, key):
        """The user changed Visibility in FreeCAD: theirs counts from now on."""
        self._switched.pop(key, None)
        s = self.state
        self.state = s._replace(hidden=s.hidden - {key}, shown=s.shown - {key})

    def _set_clear(self, key):
        root = Nodes(self.doc, key).root
        rec = self._clear.get(key)
        if rec and _same(rec[0], root) and root.findChild(rec[1]) >= 0:
            return
        if rec:
            self._unclear(key)
        if root is None:
            return
        m = coin.SoMaterial()
        m.transparency.setValue(CLEARNESS)
        for f in ("ambientColor", "diffuseColor", "specularColor", "emissiveColor", "shininess"):
            getattr(m, f).setIgnored(True)  # keep the part's own colours
        m.setOverride(True)
        root.insertChild(m, 0)
        self._clear[key] = (root, m)

    def _unclear(self, key):
        root, m = self._clear.pop(key)
        # FreeCAD may have copied the node into links of this part: make it harmless too
        m.transparency.setIgnored(True)
        m.setOverride(False)
        if root.findChild(m) >= 0:
            root.removeChild(m)

    # ------------------------------------------------------------------- where is it
    def _value(self, key, original):
        rec = self._moved.get(key)
        node = rec.node if rec else Nodes(self.doc, key).transform
        if node is None:
            return App.Placement()
        rec = _record(node) if original else None
        return _placement(rec.original if rec else _read(node))

    def frame(self, key, original=False):
        """World placement of what carries the part (as drawn, or as in the model)."""
        out = App.Placement()
        for k in reversed(self._carriers(key)):
            out = out.multiply(self._value(k, original))
        return out

    def place_of(self, key, original=False):
        """World placement of the part itself."""
        return self.frame(key, original).multiply(self._value(key, original))

    def drawn_from_model(self, key):
        """Matrix that takes a point of the part in the model to where it is drawn."""
        return self.place_of(key).multiply(self.place_of(key, True).inverse())

    def corners(self, key, original=False):
        """8 corners of the part's box in world coordinates ([] when it draws nothing)."""
        if key not in self._boxes:
            box = self._measure(key)
            if not box:
                return []  # not kept: it may be switched on later
            self._boxes[key] = box
        p = self.place_of(key, original)
        return [p.multVec(c) for c in self._boxes[key]]

    def _measure(self, key):
        n = Nodes(self.doc, key)
        if n.root is None:
            return []
        which = n.switch.whichChild.getValue() if n.switch is not None else 0
        ours = self._switched.get(key)
        if which == -1 and ours and ours[2] == -1 != ours[1]:
            n.switch.whichChild.setValue(ours[1])  # hidden here only: it still has a size
        elif which == -1:
            return []
        act = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100))
        act.apply(n.root)
        if which == -1:
            n.switch.whichChild.setValue(-1)
        b = act.getXfBoundingBox()
        if b.isEmpty():
            return []
        # the box was measured in the carrying frame, turned as drawn: go to the part's frame
        inv = self._value(key, False).inverse()
        m = App.Matrix(*[x for r in zip(*b.getTransform().getValue()) for x in r])
        lo, hi = b.getMin().getValue(), b.getMax().getValue()
        return [inv.multVec(m.multVec(App.Vector(x, y, z))) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]

    def centre(self, keys, original=False):
        pts = [c for k in keys for c in self.corners(k, original)]
        if not pts:
            return self.place_of(keys[0], original).Base if keys else App.Vector()
        b = App.BoundBox()
        for p in pts:
            b.add(p)
        return b.Center

    def is_drawn(self, key):
        """Is the part (and what carries it) switched on in the view right now?"""
        for k in [key] + parts.carriers(self.doc, key):
            sw = Nodes(self.doc, k).switch
            if sw is None or sw.whichChild.getValue() == -1:
                return False
        return True

    def drop(self, document, name=None):
        """The object, or the whole document, is going away: forget its nodes, do not touch them."""
        self._up.clear()
        gone = lambda where: where[0] == document and name in (None, where[1])
        for k in [k for k, r in self._moved.items() if gone(r.where)]:
            del self._moved[k]
        for n in [n for n, r in _held.items() if gone(r.where)]:
            del _held[n]
        if document == self.name:
            if name is None:  # the linked files stay open: their parts go back
                for k in list(self._moved):
                    self._unmove(k)
            for d in (self._switched, self._clear, self._boxes):
                for k in [k for k in d if name in (None, parts.split(k)[0])]:
                    del d[k]
