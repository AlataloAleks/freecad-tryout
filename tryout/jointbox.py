# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Joints and Spread apart sections of the panel."""
from PySide import QtCore, QtWidgets

from .widgets import NumberField, Slider

W = QtWidgets


def _column(widget):
    box = W.QVBoxLayout(widget)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(5)
    return box


class JointBox(W.QWidget):
    """A slider and a number for every joint, in groups that fold."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.rows = {}   # joint name: (slider, number)
        self.folds = {}  # group: header button
        self.open = {}   # (document, group): bool
        self.made_for = None
        self.form = None
        box = _column(self)
        self.head = W.QLabel("<b>Joints</b>")
        self.head.setContentsMargins(0, 6, 0, 0)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(QtCore.Qt.PlainText)
        self.note.setStyleSheet("color: #c25700")
        self.list = W.QWidget()
        _column(self.list)
        self.reset = panel._button("Reset joints", "All joints back to where they are in the model",
                                   lambda: panel.c.do(panel.c.session.reset_joints) if panel.c.session else None)
        self.new = panel._button("New joint …", "Let parts turn or slide with a slider", lambda: panel.c.guard(panel.c.start_making))
        r = W.QHBoxLayout()
        r.setSpacing(5)
        r.addWidget(self.reset)
        r.addWidget(self.new)
        for w in (self.head, self.note, self.list):
            box.addWidget(w)
        box.addLayout(r)

    def show_form(self, form):
        if self.form is not None:
            self.layout().removeWidget(self.form)
            self.form.hide()
            self.form.deleteLater()
        self.form = form
        if form is not None:
            self.layout().addWidget(form)
            form.show()
            QtCore.QTimer.singleShot(50, lambda: self.panel.widget().ensureWidgetVisible(form) if form is self.form else None)

    def refresh(self):
        s = self.panel.c.session
        joints = s.joints if s else {}
        want = (s.doc.Name if s else None, [(j.name, j.group, j.kind, j.low, j.high, j.start) for j in joints.values()])
        if want != self.made_for:
            self.made_for = want
            self._build(s, joints)
        for name, (slider, number) in self.rows.items():
            v = s.joint_value(name)
            slider.show_value(v)
            number.show_value(v)
        note = s.joint_note if s else ""
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.head.setVisible(bool(joints or note or self.form))
        self.list.setVisible(bool(joints) and self.form is None)
        self.reset.setVisible(bool(joints) and self.form is None)
        self.reset.setEnabled(bool(s and s.state.joints))
        self.new.setVisible(self.form is None)
        self.new.setEnabled(bool(s))

    def _build(self, s, joints):
        box = self.list.layout()
        while box.count():
            w = box.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.rows, self.folds = {}, {}
        groups = {}
        for j in joints.values():
            groups.setdefault(j.group, []).append(j)
        for i, (g, js) in enumerate(groups.items()):
            holder = W.QWidget()
            inner = _column(holder)
            if g:
                spot = (s.doc.Name, g)
                is_open = self.open.get(spot, len(joints) <= 6 or i == 0)
                fold = W.QToolButton()
                fold.setText(g)
                fold.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
                fold.setAutoRaise(True)
                fold.setCheckable(True)
                fold.setChecked(is_open)
                fold.setMinimumHeight(28)
                fold.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)

                def turn(on, fold=fold, holder=holder, spot=spot):
                    self.open[spot] = on
                    fold.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
                    holder.setVisible(on)
                fold.toggled.connect(turn)
                box.addWidget(fold)
                box.addWidget(holder)
                turn(is_open)
                self.folds[g] = fold
            else:
                box.addWidget(holder)
            for j in js:
                inner.addWidget(self._row(j))

    def _row(self, j):
        w = W.QWidget()
        r = W.QHBoxLayout(w)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(5)
        t = W.QLabel()
        t.setFixedWidth(84)
        t.setText(t.fontMetrics().elidedText(j.name, QtCore.Qt.ElideRight, 84))
        tip = "%s: %g to %g%s, in the model %g%s" % (j.name, j.low, j.high, j.unit, j.start, j.unit)
        slider, number = Slider(j.low, j.high), NumberField(j.unit, 1, j.low, j.high)
        for x in (t, slider, number):
            x.setToolTip(tip)
        number.setFixedWidth(74)
        slider.moved.connect(lambda v, n=j.name: self._slide(n, v))
        slider.let_go.connect(lambda: self.panel.c.slid())
        number.valueChanged.connect(lambda v, n=j.name: self.panel.c.do(self.panel.c.session.set_joints, {n: v}) if self.panel.c.session else None)
        more = W.QToolButton()
        more.setText("…")
        more.setToolTip("Change or delete this joint")
        more.setMinimumHeight(32)
        more.setAutoRaise(True)
        more.clicked.connect(lambda *_, n=j.name, b=more: self._menu(n, b))
        r.addWidget(t)
        r.addWidget(slider, 1)
        r.addWidget(number)
        r.addWidget(more)
        self.rows[j.name] = (slider, number)
        self.panel.b["more " + j.name] = more
        return w

    def _slide(self, name, value):
        self.panel.c.slide(joints={name: value})
        if self.panel.c.session and name in self.rows and name in self.panel.c.session.joints:
            self.rows[name][1].show_value(self.panel.c.session.joint_value(name))

    def _menu(self, name, button):
        m = W.QMenu(self)
        m.addAction("Change …").triggered.connect(lambda *_: self.panel.c.guard(self.panel.c.start_making, name))
        m.addAction("Delete …").triggered.connect(lambda *_: self.panel.c.guard(self.delete, name))
        m.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        m.popup(button.mapToGlobal(QtCore.QPoint(0, button.height())))

    def delete(self, name):
        if W.QMessageBox.question(self, "Delete joint", "Delete the joint %s? The parts stay." % name,
                                  W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) == W.QMessageBox.Yes:
            self.panel.c.do(self.panel.c.session.delete_joint, name)


class SpreadBox(W.QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        box = _column(self)
        head = W.QLabel("<b>Spread apart</b>")
        head.setContentsMargins(0, 6, 0, 0)
        box.addWidget(head)
        r = W.QHBoxLayout()
        self.slider, self.number = Slider(0, 100), NumberField(" %", 0, 0, 100)
        self.number.setFixedWidth(74)
        for x in (self.slider, self.number):
            x.setToolTip("Pull the parts away from each other. 0 % is where they are now")
        r.addWidget(self.slider, 1)
        r.addWidget(self.number)
        box.addLayout(r)
        self.way = panel._choice([(0, "All directions", "Away from the middle"), (1, "Up only", "Lift them off each other, the lowest stays")], lambda *_: self._again(), "spread ", box)
        self.by = panel._choice([(0, "Groups", "Whole groups stay together"), (1, "Each part", "Every part by itself")], lambda *_: self._again(), "spread ", box)
        self.only = W.QCheckBox("Selected parts only")
        self.only.setToolTip("Spread what is selected now, the rest stays")
        self.only.toggled.connect(lambda *_: self._again(True))
        box.addWidget(self.only)
        self.slider.moved.connect(self._slide)
        self.slider.let_go.connect(lambda: panel.c.slid())
        self.number.valueChanged.connect(lambda v: self._set(v))

    def _wanted(self, percent, fresh=False):
        """The new spread, or None after telling what is missing."""
        c = self.panel.c
        s = c.session
        x = s.spread_for(percent, bool(self.way.checkedId()), bool(self.by.checkedId()), self.only.isChecked())
        if self.only.isChecked():
            now = s.state.spread
            if now and now.keys is not None and not fresh:
                x = x._replace(keys=now.keys)  # another selection does not change a spread that is on
            elif not x.keys:
                self.panel.say("Select the parts to spread first.", True)
                return None
        return x

    def _slide(self, percent):
        c = self.panel.c
        x = self._wanted(percent) if c.session else None
        if x is not None:
            c.slide(spread=x)
            self.number.show_value(percent)

    def _set(self, percent, fresh=False):
        c = self.panel.c
        x = self._wanted(percent, fresh) if c.session else None
        if x is not None:
            c.slide(spread=x)
            c.slid()

    def _again(self, fresh=False):
        s = self.panel.c.session
        if s and s.state.spread:
            self._set(s.state.spread.percent, fresh)

    def refresh(self):
        s = self.panel.c.session
        self.setEnabled(bool(s))
        x = s.state.spread if s else None
        self.slider.show_value(x.percent if x else 0)
        self.number.show_value(x.percent if x else 0)
        if x:
            self.way.button(int(x.up)).setChecked(True)
            self.by.button(int(x.each)).setChecked(True)
            self.only.blockSignals(True)
            self.only.setChecked(x.keys is not None)
            self.only.blockSignals(False)
