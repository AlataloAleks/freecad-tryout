# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Try out panel."""
import os
import re

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from .control import Control
from .jointbox import JointBox, SpreadBox
from .widgets import SMALL, NumberField

W = QtWidgets

def version():
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "package.xml"), encoding="utf-8") as f:
            return re.search(r"<version>(.*?)</version>", f.read()).group(1)
    except (OSError, AttributeError):
        return ""


class Panel(W.QDockWidget):
    gone = QtCore.Signal()  # the panel is being closed

    def __init__(self, parent):
        super().__init__("Try out", parent)
        self.setObjectName("TryOutPanel")
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.b = {}
        body = W.QWidget()
        self.box = W.QVBoxLayout(body)
        self.box.setSpacing(5)
        area = W.QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        area.setWidget(body)
        self.setWidget(area)
        self._build()
        body.setMinimumWidth(290)
        self.setMinimumWidth(330)
        self.c = None
        self.c = Control(self)
        mdi = parent.findChild(W.QMdiArea)
        self._mdi = mdi
        if mdi:
            mdi.subWindowActivated.connect(self.c.view_changed)
        self.refresh()

    # -------------------------------------------------------------------- building
    def _button(self, text, tip, f, check=False):
        b = W.QPushButton(text)
        b.setToolTip(tip)
        b.setMinimumHeight(32)
        b.setCheckable(check)
        b.setFocusPolicy(QtCore.Qt.TabFocus)
        b.clicked.connect(lambda *_: f())
        self.b[text] = b
        return b

    def _row(self, *widgets, box=None):
        r = W.QHBoxLayout()
        r.setSpacing(5)
        for w in widgets:
            r.addWidget(w)
        (self.box if box is None else box).addLayout(r)
        return r

    def _head(self, text):
        t = W.QLabel("<b>%s</b>" % text)
        t.setContentsMargins(0, 6, 0, 0)
        self.box.addWidget(t)

    def _choice(self, items, f, what="", box=None):
        """Row of buttons of which one is on; returns the group."""
        g = W.QButtonGroup(self)
        bs = []
        for value, text, tip in items:
            b = W.QPushButton(text)
            b.setToolTip(tip)
            b.setMinimumHeight(32)
            b.setStyleSheet(SMALL)
            b.setCheckable(True)
            b.setFocusPolicy(QtCore.Qt.TabFocus)
            g.addButton(b, value)
            self.b[what + text] = b
            bs.append(b)
        bs[0].setChecked(True)
        g.idClicked.connect(f)
        self._row(*bs, box=box)
        return g

    def _build(self):
        S = lambda name, *a: (lambda: self.c.do(getattr(self.c.session, name), *a) if self.c.session else None)
        self.name = W.QLabel()
        self.name.setWordWrap(True)
        self.name.setTextFormat(QtCore.Qt.PlainText)
        f = self.name.font()
        f.setPointSizeF(f.pointSizeF() * 1.3)
        f.setBold(True)
        self.name.setFont(f)
        self.box.addWidget(self.name)
        self.msg = W.QLabel()
        self.msg.setWordWrap(True)
        self.msg.setTextFormat(QtCore.Qt.PlainText)
        self.box.addWidget(self.msg)
        self.empty = W.QLabel("Use File > Open, or drop a file on the window: a FreeCAD model, STEP, STL ...")
        self.empty.setWordWrap(True)
        self.box.addWidget(self.empty)
        self.all_hidden = self._button("Show the parts", "Every part of this model is switched off. Draw them, in this view only.", S("show_model_hidden"))
        self.box.addWidget(self.all_hidden)

        self.pick = self._choice([(0, "Part", "A click takes one part"), (1, "Group", "A click takes the whole group the part sits in")],
                                 lambda i: self.c.guard(self.c.set_level, i))
        self.box.addWidget(self._button("Bigger group", "Take the group around this group", lambda: self.c.guard(self.c.set_level, self.c.level + 1)))

        self._head("Show")
        self._row(self._button("Hide", "Hide the selected parts", S("hide")),
                  self._button("Show only this", "Hide everything else", S("show_only")))
        self._row(self._button("See-through", "Look through the selected parts. Click again: solid", S("toggle_clear")),
                  self._button("Show all", "Show what you hid here, and make everything solid", S("show_all")))

        self.joint_box = JointBox(self)
        self.box.addWidget(self.joint_box)
        self.spread_box = SpreadBox(self)
        self.box.addWidget(self.spread_box)

        self._head("Move")
        self.drag = W.QCheckBox("Drag parts with the left mouse button")
        self.drag.setToolTip("Off: the left button works as always in FreeCAD, for example to pick a face")
        self.drag.setChecked(True)
        self.drag.toggled.connect(lambda on: self._set_drag(on))
        self.box.addWidget(self.drag)
        self.step = self._choice([(1, "1 mm", "Step of the - and + buttons"), (5, "5 mm", "Step of the - and + buttons"), (10, "10 mm", "Step of the - and + buttons")], lambda i: None, "step ")
        self.fields = []
        for i, axis in enumerate("XYZ"):
            t = W.QLabel(axis)
            t.setStyleSheet("font-weight: bold; color: %s" % ("#d92929", "#1f9e29", "#2f62e6")[i])
            fld = NumberField()
            fld.setToolTip("Distance from the start along %s. Type a number and press Enter" % axis)
            fld.valueChanged.connect(lambda v, i=i: self.c.do(self.c.session.set_offset, i, v) if self.c.session else None)
            self.fields.append(fld)
            minus = self._button("−" + axis, "Move back along " + axis, lambda i=i: self._step(i, -1))
            plus = self._button("+" + axis, "Move along " + axis, lambda i=i: self._step(i, 1))
            for b in (minus, plus):
                b.setStyleSheet(SMALL)
            r = self._row(t, minus, fld, plus)
            r.setStretch(2, 1)
        self.turned = W.QLabel()
        self.box.addWidget(self.turned)
        self.angle = self._choice([(90, "90°", "Step of the turn buttons"), (15, "15°", "Step of the turn buttons"), (1, "1°", "Step of the turn buttons")], lambda i: None, "turn ")
        turns = [self._button(word + a, "Turn about %s, %s" % (a, "back" if sign < 0 else "forward"), lambda i=i, s=sign: self._turn(i, s))
                 for i, a in enumerate("XYZ") for sign, word in ((-1, "⟲ "), (1, "⟳ "))]
        for b in turns:
            b.setStyleSheet(SMALL)
        self._row(*turns)

        self._head("Snap")
        self.snap = self._choice([(0, "Off", "Move freely"), (1, "1", "Steps of 1 mm from the start"), (5, "5", "Steps of 5 mm from the start"),
                                  (10, "10 mm", "Steps of 10 mm from the start")], self._set_snap, "snap ")
        self.box.addWidget(self._button("Hole to hole", "Click a hole on the part that moves, then a hole on another part", self._holes, True))
        self._row(self._button("Previous hole", "One hole back in the row", lambda: self.c.guard(self.c.step_hole, -1)),
                  self._button("Next hole", "One hole further in the row", lambda: self.c.guard(self.c.step_hole, 1)))

        self._head("Back")
        self._row(self._button("Put this back", "The selected parts go back to their place", S("put_back")),
                  self._button("Put everything back", "All parts back, shown and solid", S("put_everything_back")))
        self._row(self._button("Undo", "Undo the last step in this panel", S("undo")),
                  self._button("Redo", "Do it again", S("redo")))

        self._head("Layouts")
        self.list = W.QListWidget()
        self.list.setFixedHeight(84)
        self.list.itemDoubleClicked.connect(lambda *_: self._open())
        self.list.currentRowChanged.connect(lambda *_: self._enable())
        self.box.addWidget(self.list)
        self._row(self._button("Save …", "Keep moves, hidden and see-through parts under a name", self._save),
                  self._button("Open", "Show this layout", self._open))
        self._row(self._button("Rename …", "Give this layout another name", self._rename),
                  self._button("Delete", "Delete this layout", self._delete))
        note = W.QLabel("Only the view changes, your model stays as it is. FreeCAD's own measuring still shows the original place.\nTry out " + version())
        note.setWordWrap(True)
        note.setEnabled(False)
        self.box.addWidget(note)
        self.box.addStretch(1)

    # --------------------------------------------------------------------- actions
    def _set_drag(self, on):
        self.c.drag_on = on
        self.c.changed()

    def _set_snap(self, mm):
        self.c.snap = mm

    def _step(self, axis, sign):
        from .session import AXES
        if self.c.session:
            self.c.do(self.c.session.shift, AXES[axis] * (sign * self.step.checkedId()))

    def _turn(self, axis, sign):
        if self.c.session:
            self.c.do(self.c.session.turn, axis, sign * self.angle.checkedId())

    def _holes(self):
        self.c.guard(self.c.start_holes if not self.c.hole_step else self.c.stop_holes)
        self._enable()

    def making_done(self):
        self.say("")

    def holes_done(self):
        self.b["Hole to hole"].setChecked(False)

    def _layout(self):
        i = self.list.currentItem()
        return i.text() if i else None

    def ask(self, title, text):
        name, ok = W.QInputDialog.getText(self, title, "Name:", W.QLineEdit.Normal, text)
        return name if ok else None

    def _save(self):
        if self.c.session is None or self.c.guard(lambda: self.c.session._file()) is None:
            return
        name = self.ask("Save layout", self._layout() or "Layout %d" % (self.list.count() + 1))
        if name is None:
            return
        if name.strip() in self.c.session.layout_names() and W.QMessageBox.question(
                self, "Save layout", "Replace the layout %s?" % name.strip(), W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
            return
        self.say("")
        self.c.do(self.c.session.save_layout, name)
        if not self.msg.text():
            self.say("Saved: %s" % name.strip())
        self._fill(name.strip())

    def _open(self):
        name = self._layout()
        if name:
            self.say("")
            missing = self.c.do(self.c.session.open_layout, name)
            if missing:
                self.say("Opened. Not in the model any more: " + ", ".join(missing), True)
            elif missing is not None:
                self.say("Opened: %s" % name)

    def _rename(self):
        old = self._layout()
        new = self.ask("Rename layout", old) if old else None
        if new is not None:
            self.c.do(self.c.session.rename_layout, old, new)
            self._fill(new.strip())

    def _delete(self):
        name = self._layout()
        if name and W.QMessageBox.question(self, "Delete layout", "Delete the layout %s?" % name,
                                             W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) == W.QMessageBox.Yes:
            self.c.do(self.c.session.delete_layout, name)
            self._fill()

    # --------------------------------------------------------------------- showing
    def say(self, text, warn=False):
        self.msg.setText(text)
        self.msg.setStyleSheet("color: #c25700; font-weight: bold" if warn else "")

    def _fill(self, select=None):
        names = self.c.session.layout_names() if self.c.session else []
        if names != [self.list.item(i).text() for i in range(self.list.count())]:
            self.list.clear()
            self.list.addItems(names)
        if select in names:
            self.list.setCurrentRow(names.index(select))

    def show_offset(self):
        s = self.c.session
        off, deg = s.offset() if s else ((0, 0, 0), 0)
        for i, f in enumerate(self.fields):
            f.show_value(off[i])
        self.turned.setText("Turn" + (" (now %.4g°)" % deg if deg > 1e-4 else ""))

    def _enable(self):
        c, s = self.c, self.c.session
        some = bool(s and s.keys)
        for t in ("Hide", "Show only this", "See-through", "Put this back", "−X", "+X", "−Y", "+Y", "−Z", "+Z", "⟲ X", "⟲ Y", "⟲ Z", "⟳ X", "⟳ Y", "⟳ Z"):
            self.b[t].setEnabled(some)
        for f in self.fields:
            f.setEnabled(some)
        self.b["Bigger group"].setEnabled(some and s.in_group())
        self.b["Bigger group"].setVisible(c.level > 0)
        for t in ("Previous hole", "Next hole"):
            self.b[t].setEnabled(bool(s and s.row))
        self.b["Hole to hole"].setEnabled(bool(s))
        self.b["Undo"].setEnabled(bool(s and s.can_undo))
        self.b["Redo"].setEnabled(bool(s and s.can_redo))
        self.b["Save …"].setEnabled(bool(s))
        for t in ("Open", "Rename …", "Delete"):
            self.b[t].setEnabled(bool(s and self._layout()))

    def refresh(self):
        if self.c is None:
            return
        s = self.c.session
        self.name.setText("Open a model" if s is None else s.name or "Click a part")
        self.name.setEnabled(bool(s and s.keys))
        self.empty.setVisible(s is None)
        self.all_hidden.setVisible(bool(s and s.nothing_drawn() and not s.state.hidden))
        self.pick.button(1 if self.c.level else 0).setChecked(True)
        self.joint_box.refresh()
        self.spread_box.refresh()
        self.show_offset()
        self._fill()
        self._enable()

    def closeEvent(self, ev):
        if self.c.closed:  # closed already, Qt has only not deleted it yet
            super().closeEvent(ev)
            return
        self.setObjectName("")  # a new panel may come before this one is gone
        if self._mdi:
            try:
                self._mdi.subWindowActivated.disconnect(self.c.view_changed)
            except (RuntimeError, TypeError):
                pass
        self.c.close()
        global current
        if current is self:
            current = None
        self.gone.emit()
        super().closeEvent(ev)


current = None  # the open panel


def toggle():
    """Open the panel, or close it when it is open."""
    global current
    if current is not None:
        current.close()
        return None
    mw = Gui.getMainWindow()
    current = Panel(mw)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, current)
    current.show()
    mw.resizeDocks([current], [350], QtCore.Qt.Horizontal)
    return current
