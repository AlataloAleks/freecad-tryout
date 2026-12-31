# SPDX-License-Identifier: LGPL-2.1-or-later
"""The workbench "Try out": only the 3D view and the panel."""
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from .command import ICON

NAME = "TryOutWorkbench"
TREES = ("Model", "Combo View", "Tree view")  # what the model tree is called, depending on the settings
W = QtWidgets


class Bar(W.QWidget):
    """The buttons on top of the panel while the workbench is on."""

    def __init__(self, panel):
        super().__init__()
        box = W.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 4)
        box.setSpacing(5)
        self.back = panel._button("← Back to FreeCAD", "All toolbars and panels come back, in the workbench you came from", back)
        self.back.setStyleSheet("font-weight: bold")
        box.addWidget(self.back)
        self.open = panel._button("Open a file …", "FreeCAD, STEP, STL and all else FreeCAD can open", lambda: Gui.runCommand("Std_Open"))
        self.tree = panel._button("Model tree", "Show or hide the tree with all parts of the model", lambda: None, True)
        panel._row(self.open, self.tree, box=box)
        self.dock = next((d for n in TREES for d in Gui.getMainWindow().findChildren(W.QDockWidget, n)), None)
        self.tree.setVisible(self.dock is not None)
        if self.dock is not None:
            self.tree.clicked.connect(self._tree)
            self.dock.visibilityChanged.connect(self._tree_changed)

    def _tree(self, on):
        mode.clean.want(self.dock, on)
        self._tree_changed()
        if on:
            self.dock.raise_()

    def _tree_changed(self, *_):
        if mode.clean:
            self.tree.setChecked(mode.clean.is_on(self.dock))


class Mode(QtCore.QObject):
    """The state of the workbench: on or off."""

    def __init__(self):
        super().__init__()
        self.clean = self.bar = None
        self.was_open = False
        self.waiting = self.at_start = False
        # FreeCAD shows the toolbars once more right after it has switched a workbench on
        self._soon = QtCore.QTimer(self, singleShot=True, interval=0)
        self._soon.timeout.connect(self._enter)

    def enter(self):
        self.at_start = not Gui.getMainWindow().isVisible()
        self._soon.start()

    def _enter(self):
        """Hide everything else and open the panel."""
        if self.clean is not None:
            return
        mw = Gui.getMainWindow()
        if not mw.isVisible():  # start-up workbench: FreeCAD has not put its layout up yet
            if not self.waiting:
                self.waiting = True
                mw.installEventFilter(self)
            return
        self._stop_waiting()
        from . import clean, panel
        try:
            self.was_open = panel.current is not None
            self.clean = clean.CleanWindow(self.at_start)
            p = panel.current or panel.toggle()
            p.gone.connect(self._panel_closed)
            self.bar = Bar(p)
            p.box.insertWidget(0, self.bar)
            p.widget().verticalScrollBar().setValue(0)
        except Exception:
            App.Console.PrintError("Try out: " + traceback.format_exc())
            self.leave()

    def leave(self):
        """Everything as before."""
        self._soon.stop()
        self._stop_waiting()
        if self.clean is None:
            return
        from . import panel
        it, self.clean = self.clean, None
        p = panel.current
        try:
            if p is not None:
                p.gone.disconnect(self._panel_closed)
                if self.bar is not None:
                    self.bar.hide()
                    self.bar.deleteLater()
                if not self.was_open:
                    p.close()  # puts the view back; Undo brings the try-out back
                    it.mw.removeDockWidget(p)
        except Exception:
            App.Console.PrintError("Try out: " + traceback.format_exc())
        finally:
            self.bar = None
            it.show()

    def _panel_closed(self):
        """The X of the panel: without it there is nothing to try out with, so go back."""
        self.bar = None
        QtCore.QTimer.singleShot(0, back)

    def eventFilter(self, _obj, ev):
        if ev.type() == QtCore.QEvent.Show:
            self._soon.start()
        return False

    def _stop_waiting(self):
        if self.waiting:
            self.waiting = False
            Gui.getMainWindow().removeEventFilter(self)


mode = Mode()


def on():
    return Gui.activeWorkbench().name() == NAME


def settings():
    return App.ParamGet("User parameter:BaseApp/Preferences/Mod/TryOut")


def back():
    """To the workbench that was on before Try out."""
    if not on():
        return
    there = Gui.listWorkbenches()
    for name in (settings().GetString("Before"), "PartDesignWorkbench", "PartWorkbench", *sorted(there)):
        if name in there and name not in (NAME, "NoneWorkbench"):
            Gui.activateWorkbench(name)
            return


class TryOutWorkbench(Gui.Workbench):
    MenuText = "Try out"
    ToolTip = "Only the 3D view: move, hide and look through parts without changing the model"
    Icon = ICON

    def Initialize(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"

    def Activated(self):
        # FreeCAD writes the name of the new workbench only after this
        before = App.ParamGet("User parameter:BaseApp/Preferences/General").GetString("LastModule")
        if before and before != NAME:
            settings().SetString("Before", before)
        mode.enter()

    def Deactivated(self):
        mode.leave()  # before FreeCAD saves which toolbars are on


def install():
    Gui.addWorkbench(TryOutWorkbench())
