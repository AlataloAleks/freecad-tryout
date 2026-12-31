# SPDX-License-Identifier: LGPL-2.1-or-later
"""Making a joint, or changing one: click the parts that move, click the axis, fill in
the names and limits. Writes only the joints file next to the model."""
import FreeCAD as App
from PySide import QtCore, QtWidgets

from . import holes, joints, layouts, parts
from .widgets import SMALL, NumberField

W = QtWidgets
ASK = {"parts": "Click the parts that move, also inside a linked file. Click again to take one out.",
       "axis": "Click a hole, a round face or a straight edge to turn about or slide along."}


class Making:
    def __init__(self, control, name=None):
        self.c, self.name = control, name
        self.s = s = control.session
        self.raw = s.raw_joint(name) if name else {}
        self.step = None
        self.point = self.direction = None  # in the model's axes, as in the model
        self.lost = [p for p in self.raw.get("parts", ()) if not parts.exists(s.doc, p)]
        self.keys = [p for p in self.raw.get("parts", ()) if p not in self.lost] if name else list(s.keys)
        if name:
            self.point, self.direction = s.engine.rig.axes[name]
        self.form = Form(self)

    def show(self):
        """The first question. A selected link is asked about: maybe only a part of it moves."""
        self.c.panel.joint_box.show_form(self.form)
        doc = self.s.doc
        whole_link = len(self.keys) == 1 and parts.target(parts.find(doc, self.keys[0])[0]) is not None
        self.set_step(None if self.name else "axis" if self.keys and not whole_link else "parts")

    def close(self):
        """Asks nothing of the document: it may be gone already."""
        self.step = None
        if self.c.overlay:
            self.c.overlay.clear_marks()
        self.s.pick(None)
        self.c.select([])
        self.c.panel.joint_box.show_form(None)

    def cancel(self):
        self.c.stop_making()
        self.c.changed()

    def set_step(self, step):
        self.step = step
        self.form.b_parts.setChecked(step == "parts")
        self.form.b_axis.setChecked(step == "axis")
        self.c.panel.say(ASK.get(step, ""))
        self.c.select(self.keys)
        self.mark()
        self.form.refresh()

    # ----------------------------------------------------------------- mouse in the view
    def clicked(self, px):
        m = self.c.mouse
        if self.step == "parts":
            key = m.key_at(m.part_info(px), deep=True)
            if key is not None:
                self.toggle(self.s.units(key, self.c.level)[1])
        elif self.step == "axis":
            found = self.axis_at(px)
            if found:
                self.take_axis(*found)
                self.set_step(None)
                return
            info = m.info(px)
            piece = m.key_at(info, deep=True) if info else None
            if piece and not str(info.get("Component", "")).startswith(("Face", "Edge", "Vertex")):
                self.take_axis(piece, App.Vector(info["x"], info["y"], info["z"]), None)
                self.set_step(None)
                self.c.panel.say("This part has no round faces or edges to find an axis on. The point is taken: type the direction, and the exact point if you know it.", True)
                return
            self.c.panel.say("No hole, round face or straight edge there. Try another place, or type the axis below.", True)

    def toggle(self, keys):
        doc = self.s.doc
        if set(keys) <= set(self.keys):
            self.keys = [k for k in self.keys if k not in keys]
        else:
            up = {c for k in keys for c in parts.carriers(doc, k)}
            self.keys = parts.without_nested(doc, [k for k in self.keys if k not in up and k not in keys] + list(keys))
        self.c.select(self.keys)
        self.form.refresh()

    def axis_at(self, px):
        """(part, point, direction) as drawn"""
        m = self.c.mouse
        h = m.hole_at(px)
        if h:
            return h.piece, h.centre, h.axis
        info, r = m.info(px), 5 * m.vp.devicePixelRatioF()
        found = info and holes.axis_under(self.s.engine, info)
        for a, b in ((0, r), (0, -r), (r, 0), (-r, 0)) if info and not found else ():  # an edge close by
            near = m.info((px[0] + a, px[1] + b))
            if near and str(near.get("Component", "")).startswith("Edge"):
                found = holes.axis_under(self.s.engine, near)
                if found:
                    break
        return found

    def take_axis(self, piece, point, direction):
        back = self.s.engine.drawn_from_model(piece).inverse()
        self.point = back.multVec(point)
        if direction is not None:
            d = back.Rotation.multVec(direction)
            self.direction = d * -1 if max(d, key=abs) < 0 else d
        elif self.direction is None:
            self.direction = App.Vector(0, 0, 1)

    def hover(self, px):
        if self.step == "axis":
            self.c.overlay.clear_marks()
            found = self.axis_at(px)
            if found:
                self.c.overlay.mark_axis(found[1], found[2], self._size(), self.form.turning())

    def _size(self):
        c = self.s.engine.corners(self.keys[0]) if self.keys else []
        return max([15.0] + [(a - b).Length * 0.6 for a in c for b in c[:1]])

    def mark(self):
        o = self.c.overlay
        if o:
            o.clear_marks()
            if self.point is not None and self.direction is not None and self.direction.Length > 1e-9:
                m = self.s.engine.drawn_from_model(self.keys[0]) if self.keys else App.Placement()
                o.mark_axis(m.multVec(self.point), m.Rotation.multVec(self.direction), self._size(), self.form.turning())

    # ------------------------------------------------------------------------- the file
    def save(self):
        if not self.keys:
            raise layouts.LayoutError("Click the parts that move first.")
        if self.point is None:
            raise layouts.LayoutError("Click the axis first.")
        f, e, doc = self.form, self.s.engine, self.s.doc
        within = self.raw.get("within")
        if not self.name:  # the axis stays on the part when the part gets another place in the model
            first = self.keys[0]
            within = first if not parts.is_plain_group(parts.find(doc, first)[0]) else None
        if within:
            back = e.place_of(within, True).inverse()
            point, direction = back.multVec(self.point), back.Rotation.multVec(self.direction)
        else:
            point, direction = self.point, self.direction
        raw = dict(self.raw)
        raw.update(name=f.name.text().strip(), group=f.group.currentText().strip(), kind="turning" if f.turning() else "sliding",
                   within=within, point=layouts._r(point, 4), direction=layouts._r(direction),
                   limits=[f.low.value(), f.high.value()], start=f.start.value(), parts=self.keys + self.lost,
                   parent=f.parent.currentData())
        if not self.name:
            raw = {k: v for k, v in raw.items() if v or k not in ("within", "parent", "group")}
        self.s.write_joint(self.name, raw)
        self.c.stop_making()
        self.c.changed()
        self.c.panel.say("Saved: %s" % raw["name"])


class Form(W.QFrame):
    def __init__(self, making):
        super().__init__()
        self.m = m = making
        s, raw, guard = m.s, m.raw, m.c.guard
        self.setFrameShape(W.QFrame.StyledPanel)
        box = W.QVBoxLayout(self)
        box.setSpacing(5)
        box.setContentsMargins(6, 6, 6, 6)
        self.title = W.QLabel("<b>%s</b>" % ("Change joint" if m.name else "New joint"))
        box.addWidget(self.title)

        def button(text, tip, f, check=False):
            b = W.QPushButton(text)
            b.setToolTip(tip)
            b.setMinimumHeight(32)
            b.setStyleSheet(SMALL)
            b.setCheckable(check)
            b.setFocusPolicy(QtCore.Qt.TabFocus)
            b.clicked.connect(lambda *_: guard(f))
            m.c.panel.b["joint " + text] = b
            return b

        def row(*widgets):
            r = W.QHBoxLayout()
            r.setSpacing(5)
            for w in widgets:
                r.addWidget(W.QLabel(w) if isinstance(w, str) else w)
            box.addLayout(r)
            return r

        self.b_parts = button("Parts", "Click the parts that move", lambda: m.set_step(None if m.step == "parts" else "parts"), True)
        self.b_axis = button("Axis", "Click a hole, round face or straight edge", lambda: m.set_step(None if m.step == "axis" else "axis"), True)
        row(self.b_parts, self.b_axis)
        self.which = W.QLabel()
        self.which.setWordWrap(True)
        self.which.setTextFormat(QtCore.Qt.PlainText)
        box.addWidget(self.which)
        self.kinds = [button("Turning", "The parts turn about the axis (degrees)", self._kind, True),
                      button("Sliding", "The parts slide along the axis (mm)", self._kind, True)]
        g = W.QButtonGroup(self)
        for b in self.kinds:
            g.addButton(b)
        self.kinds[raw.get("kind") == "sliding"].setChecked(True)
        row(*self.kinds, button("Other way", "Plus becomes minus", self._flip))
        self.numbers = []
        for word, tip in (("Point", "A point on the axis, in the model's axes"), ("Along", "Direction of the axis: 0, 0, 1 is up")):
            fs = [NumberField("", 4 if word == "Along" else 3) for _ in range(3)]
            for f in fs:
                f.setToolTip(tip)
                f.setMinimumWidth(40)
                f.valueChanged.connect(lambda *_: guard(self._typed))
            self.numbers += fs
            t = W.QLabel(word)
            t.setFixedWidth(42)
            row(t, *fs)
        old = [j.name for j in s.joints.values() if j.name != m.name]
        n = 1
        while "Joint %d" % n in s.joints:
            n += 1
        self.name = W.QLineEdit(m.name or "Joint %d" % n)
        self.group = W.QComboBox()
        self.group.setEditable(True)
        self.group.addItems([""] + sorted({j.group for j in s.joints.values() if j.group}))
        self.group.setCurrentText(raw.get("group", ""))
        self.parent = W.QComboBox()
        self.parent.addItem("nothing", None)
        for x in old:
            self.parent.addItem(x, x)
        self.parent.setCurrentIndex(max(0, self.parent.findData(raw.get("parent"))))
        for text, w, tip in (("Name", self.name, "For example Left knee"), ("Group", self.group, "Joints with the same group stand together, for example Left leg"),
                             ("Carried by", self.parent, "The joint that takes this one along, for example the hip carries the knee")):
            w.setToolTip(tip)
            w.setMinimumHeight(32)
            t = W.QLabel(text)
            t.setFixedWidth(70)
            r = row(t, w)
            r.setStretch(1, 1)
        lo, hi = raw.get("limits", (-90, 90))
        self.low, self.high, self.start = NumberField(), NumberField(), NumberField()
        for f, v, tip in ((self.low, lo, "Lowest number"), (self.high, hi, "Highest number"), (self.start, raw.get("start", 0), "The number for the position as it is in the model")):
            f.setValue(v)
            f.setToolTip(tip)
        row("From", self.low, "to", self.high)
        row("In the model it stands at", self.start)
        row(button("Save joint", "Keep this joint in the file next to the model", m.save), button("Cancel", "Leave everything as it was", m.cancel))
        self._units()

    def turning(self):
        return self.kinds[0].isChecked()

    def _units(self):
        for f in (self.low, self.high, self.start):
            f.setSuffix("°" if self.turning() else " mm")

    def _kind(self):
        self._units()
        self.m.mark()

    def _flip(self):
        if self.m.direction is not None:
            self.m.direction = self.m.direction * -1
            self.refresh()
            self.m.mark()

    def _typed(self):
        v = [f.value() for f in self.numbers]
        self.m.point, self.m.direction = App.Vector(*v[:3]), App.Vector(*v[3:])
        self.m.mark()

    def refresh(self):
        doc, m = self.m.s.doc, self.m
        names = [parts.label(doc, k) for k in m.keys]
        more = " and %d more" % (len(names) - 6) if len(names) > 6 else ""
        self.which.setText("Moves: " + (", ".join(names[:6]) + more if names else "nothing yet"))
        if m.point is not None:
            for f, v in zip(self.numbers, list(m.point) + list(m.direction)):
                f.show_value(v)
