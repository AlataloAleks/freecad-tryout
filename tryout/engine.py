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
"""
from collections import namedtuple

import FreeCAD as App
from pivy import coin

from . import parts

# moves: {key: App.Placement}, displacement in the frame of the App::Part that
#        holds the part (the model's frame when there is none).
# hidden, clear, shown: frozensets of keys ("shown": hidden in the model, drawn here)
# Step 2 (joints, spread apart) should also only produce such a State.
State = namedtuple("State", "moves hidden clear shown")
EMPTY = State({}, frozenset(), frozenset(), frozenset())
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
        name, index = parts.split(key)
        self.root = self.transform = self.switch = None
        vp = getattr(doc.getObject(name), "ViewObject", None)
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


class Engine:
    def __init__(self, doc):
        self.doc = doc
        self.state = EMPTY
        self._moved = {}   # key: [node, original value, value we wrote]
        self._switched = {}  # key: [node, original whichChild, value we wrote]
        self._clear = {}   # key: (root, material)
        self._boxes = {}   # key: corners of the untouched part in its own frame

    # ------------------------------------------------------------- change the view
    def apply(self, state):
        """Make the view show this state. Parts that do not exist are skipped."""
        old, self.state = self.state, state
        for key in set(old.moves) - set(state.moves):
            self._unmove(key)
        for key, disp in state.moves.items():
            self.set_move(key, disp)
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
        self._boxes.clear()
        self.apply(self.state)

    def set_move(self, key, disp):
        """Direct move, also used for every mouse step while dragging."""
        rec = self._moved.get(key)
        if rec is None or not self._dragging:
            node = Nodes(self.doc, key).transform if parts.exists(self.doc, key) else None
            if node is None:
                self._moved.pop(key, None)
                return
            now = _read(node)
            if rec is None or not _same(rec[0], node) or now != rec[2]:
                rec = self._moved[key] = [node, now, now]
        p = disp.multiply(_placement(rec[1]))
        _write(rec[0], (tuple(p.Base), p.Rotation.Q))
        rec[2] = _read(rec[0])

    _dragging = False  # True: nodes are known to be current, skip the look-up

    def _unmove(self, key):
        rec = self._moved.pop(key, None)
        if rec and _read(rec[0]) == rec[2]:
            _write(rec[0], rec[1])

    def _set_switch(self, key, which):
        node = Nodes(self.doc, key).switch if parts.exists(self.doc, key) else None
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
        root = Nodes(self.doc, key).root if parts.exists(self.doc, key) else None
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
        node = rec[0] if rec else Nodes(self.doc, key).transform
        if node is None:
            return App.Placement()
        if original and rec and _read(node) == rec[2]:
            return _placement(rec[1])
        return _placement(_read(node))

    def frame(self, key, original=False):
        """World placement of what carries the part (as drawn, or as in the model)."""
        name, index = parts.split(key)
        up = [p.Name for p in parts.geo_parents(self.doc.getObject(name))]
        if index is not None:
            up.insert(0, name)
        out = App.Placement()
        for n in reversed(up):
            out = out.multiply(self._value(n, original))
        return out

    def drawn_from_model(self, key):
        """Matrix that takes a point of the part in the model to where it is drawn."""
        now = self.frame(key).multiply(self._value(key, False))
        return now.multiply(self.frame(key, True).multiply(self._value(key, True)).inverse())

    def corners(self, key, original=False):
        """8 corners of the part's box in world coordinates ([] when it draws nothing)."""
        if key not in self._boxes:
            self._boxes[key] = self._measure(key)
        p = self.frame(key, original).multiply(self._value(key, original))
        return [p.multVec(c) for c in self._boxes[key]]

    def _measure(self, key):
        n = Nodes(self.doc, key)
        if n.root is None:
            return []
        which = n.switch.whichChild.getValue() if n.switch is not None else 0
        if which == -1:
            return []
        act = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100))
        act.apply(n.root)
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
            return self.frame(keys[0], original).multiply(self._value(keys[0], original)).Base if keys else App.Vector()
        b = App.BoundBox()
        for p in pts:
            b.add(p)
        return b.Center

    def is_drawn(self, key):
        """Is the part (and what carries it) switched on in the view right now?"""
        name, index = parts.split(key)
        up = [key] + ([name] if index is not None else []) + [p.Name for p in parts.geo_parents(self.doc.getObject(name))]
        for k in up:
            sw = Nodes(self.doc, k).switch
            if sw is None or sw.whichChild.getValue() == -1:
                return False
        return True

    def drop(self, name):
        """The object is being deleted: forget its nodes without touching them."""
        for d in (self._moved, self._switched, self._clear, self._boxes):
            for k in [k for k in d if parts.split(k)[0] == name]:
                del d[k]
