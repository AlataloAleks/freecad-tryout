# SPDX-License-Identifier: LGPL-2.1-or-later
"""Only the 3D view: hides FreeCAD's toolbars and dock panels and brings them back as they were.

The saved layout is never the hidden one. FreeCAD writes its layout settings when it is
closed and when the workbench changes. While things are hidden here, every such write is
answered at once with the values from before. So quitting, a crash or a kill cannot lose
the normal layout, and nothing has to be repaired at the next start."""
import FreeCAD as App
import FreeCADGui as Gui
import shiboken6
from PySide import QtCore, QtWidgets

from .panel import Panel

ROOT = "User parameter:BaseApp/"
SET = {"Boolean": "SetBool", "String": "SetString", "Integer": "SetInt", "Unsigned Long": "SetUnsigned", "Float": "SetFloat"}
REMOVE = {"Boolean": "RemBool", "String": "RemString", "Integer": "RemInt", "Unsigned Long": "RemUnsigned", "Float": "RemFloat"}
DOCKS = "MainWindow/DockWindows"
GROUPS = ("MainWindow/Toolbars", DOCKS, *(DOCKS + "/Overlay" + x for x in ("Left", "Right", "Top", "Bottom")))
WINDOW = "Preferences/MainWindow"  # of this group only the entry MainWindowState


class Guard:
    """Keeps the saved layout settings at the values they have now."""

    def __init__(self, state):
        window = App.ParamGet(ROOT + WINDOW)
        window.SetString("MainWindowState", state)
        self.kept = [(App.ParamGet(ROOT + g), None) for g in GROUPS] + [(window, "MainWindowState")]
        self.saved = [self._read(*k) for k in self.kept]
        for group, _ in self.kept:
            group.Attach(self)

    @staticmethod
    def _read(group, only):
        return {(c[0], c[1]): c[2] for c in group.GetContents() or [] if c[0] in SET and only in (None, c[1])}

    def onChange(self, _group, _name):
        for (group, only), saved in zip(self.kept, self.saved):
            now = self._read(group, only)
            for kind, name in now:
                if (kind, name) not in saved:
                    getattr(group, REMOVE[kind])(name)
            for (kind, name), v in saved.items():
                if now.get((kind, name)) != v:
                    getattr(group, SET[kind])(name, v)

    def stop(self):
        for group, _ in self.kept:
            group.Detach(self)


FULL = 16777215  # Qt: no limit


class Overlays:
    """Dock panels in FreeCAD's overlay mode sit in tab widgets on top of the 3D view. FreeCAD
    shows those again whenever the mouse comes near, so they are not hidden but get no width.
    The Tasks panel is there by default and shows itself when there is a task: if it is alone,
    it is left as it is; if it shares its place, the place opens while there is a task."""

    def __init__(self, mw):
        self.mw = mw
        self.closed = {}  # {tab widget: sizes of what is in it}
        self.shared = None
        self.timer = QtCore.QTimer(interval=250)
        self.timer.timeout.connect(self._task)

    def tabs(self):
        return [t for t in self.mw.findChildren(QtWidgets.QTabWidget) if t.metaObject().className() == "Gui::OverlayTabWidget"]

    def holder(self, dock):
        return next((t for t in self.tabs() if t.isAncestorOf(dock)), None)

    def close_all(self):
        tasks = self.mw.findChild(QtWidgets.QDockWidget, "Tasks")
        for t in self.tabs():
            inside = t.findChildren(QtWidgets.QDockWidget)
            if tasks in inside and len(inside) == 1:
                continue
            if tasks in inside:
                self.shared = t
                self.timer.start()
            self.set(t, False)

    def set(self, t, on):
        if on and t in self.closed:
            t.setMaximumWidth(FULL)
            geometry, sizes = self.closed.pop(t)
            t.setGeometry(geometry)
            for s, z in sizes:
                s.setSizes(z)
        elif not on and t not in self.closed:
            self.closed[t] = (t.geometry(), [(s, s.sizes()) for s in t.findChildren(QtWidgets.QSplitter)])
            t.setMaximumWidth(0)

    def _task(self):
        if shiboken6.isValid(self.shared) and Gui.Control.activeDialog() and self.shared in self.closed:
            self.set(self.shared, True)

    def open_all(self):
        self.timer.stop()
        for t in list(self.closed):
            if shiboken6.isValid(t):
                self.set(t, True)


class CleanWindow(QtCore.QObject):
    """Hides everything when it is made; show() brings everything back.

    FreeCAD applies its saved layout to the window again soon after every change in these
    settings, so it would show the toolbars again. That is why hiding is kept up here: only
    what the user switches on by hand (View > Toolbars, View > Panels, a right click, or the
    Model tree button) stays, until show()."""

    def __init__(self, at_start=False):
        super().__init__()
        self.mw = Gui.getMainWindow()
        self.state = self.mw.saveState()
        if at_start:  # the saved one also knows the places of toolbars that are not made yet
            saved = App.ParamGet(ROOT + WINDOW).GetString("MainWindowState")
            self.state = QtCore.QByteArray.fromBase64(saved.encode()) if saved else self.state
        self.guard = Guard(bytes(self.state.toBase64()).decode())
        self.by_freecad = {name for _, name in self.guard.saved[0]}  # toolbars of which FreeCAD remembers on and off
        self.wanted = []  # what the user switched on
        self.was = []     # (toolbar or dock, was it on)
        self.overlays = Overlays(self.mw)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=0)
        self._soon.timeout.connect(self._hold)
        for w in self._bars() + self._docks():
            self._take(w)
        self.overlays.close_all()
        self.bottom = self.mw.findChild(QtWidgets.QToolButton, "toggleBottomPanelsButton")  # in the status bar
        if self.bottom:
            self.bottom.clicked.connect(self._bottom_panels)
        self.mw.installEventFilter(self)
        self._hold()

    # ---------------------------------------------------------------------- what there is
    def _bars(self):
        return self.mw.findChildren(QtWidgets.QToolBar)

    def _docks(self, overlaid=False):
        return [d for d in self.mw.findChildren(QtWidgets.QDockWidget)
                if not isinstance(d, Panel) and (d.parent() is not self.mw) == overlaid]

    # --------------------------------------------------------------------------- hiding
    def _take(self, w):
        self.was.append((w, not w.isHidden()))
        w.installEventFilter(self)
        w.toggleViewAction().triggered.connect(self._by_hand)

    def _by_hand(self, on):
        action = self.sender()
        for w, _ in self.was:
            if shiboken6.isValid(w) and w.toggleViewAction() is action:
                self.want(w, on)

    def _bottom_panels(self, *_):
        for w in self._docks():
            if w.objectName() in ("Report view", "Python console"):
                self.want(w, not w.isHidden())

    def want(self, w, on):
        """The user switches a toolbar or a dock on or off."""
        tab = self.overlays.holder(w)
        if tab is not None:
            self.overlays.set(tab, on)
            return
        self.wanted = [x for x in self.wanted if x is not w] + ([w] if on else [])
        w.setVisible(on)

    def is_on(self, dock):
        tab = self.overlays.holder(dock)
        return not dock.isHidden() if tab is None else tab not in self.overlays.closed

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent) and obj is not self.mw or \
                ev.type() == QtCore.QEvent.ChildAdded and obj is self.mw:
            self._soon.start()  # not now: FreeCAD or Qt is in the middle of it
        return False

    def _hold(self):
        """A toolbar that another add-on makes later is hidden too. A dock panel that comes
        later stays: somebody opened it."""
        known = [w for w, _ in self.was]
        for w in self._bars():
            if w not in known:
                self._take(w)
        over = self._docks(True)
        for w, _ in self.was:
            if shiboken6.isValid(w) and w not in over:
                on = w in self.wanted or w.objectName() == "Tasks" and bool(Gui.Control.activeDialog())
                if w.isHidden() == on:
                    w.setVisible(on)

    # -------------------------------------------------------------------------- showing
    def show(self):
        """Called when FreeCAD has set up the next workbench already, from the guarded
        settings: its own toolbars are right by now, and are left as they are."""
        self._soon.stop()
        self.mw.removeEventFilter(self)
        if self.bottom:
            self.bottom.clicked.disconnect(self._bottom_panels)
        there = [(w, shown) for w, shown in self.was if shiboken6.isValid(w)]
        for w, _ in there:
            w.removeEventFilter(self)
            w.toggleViewAction().triggered.disconnect(self._by_hand)
        over = self._docks(True)
        ours = [(w, shown) for w, shown in there if w not in over and
                (w.objectName() not in self.by_freecad or not isinstance(w, QtWidgets.QToolBar))]
        done = [w for w, _ in ours]
        after = ours + [(w, not w.isHidden()) for w in self._bars() if w not in done]
        # places and sizes. Qt finds docks by name and would pull those in the overlay out of it
        over = [(d, d.objectName()) for d in over]
        for d, _ in over:
            d.setObjectName("")
        try:
            self.mw.restoreState(self.state)
        finally:
            for d, name in over:
                d.setObjectName(name)
        for w, shown in after:
            if w.isHidden() == shown:
                w.setVisible(shown)
        self.overlays.open_all()
        self.guard.stop()  # last: showing and hiding is written down as well
