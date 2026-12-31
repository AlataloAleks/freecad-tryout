# SPDX-License-Identifier: LGPL-2.1-or-later
"""One FreeCAD start of test_restart.sh; TRYOUT_ARG says which. The layout of the first
start must still be there after quitting, and after a kill, in the workbench Try out."""
import json
import os
import signal
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
FOUND = os.path.join(os.environ["TRYOUT_OUT"], "found.cfg")  # the settings file as it was before this start
CFG = os.path.join(os.environ["FREECAD_USER_HOME"], "user.cfg")
from helper import *  # noqa: E402,F403
from tryout import panel, workbench  # noqa: E402

STEP = os.environ["TRYOUT_ARG"]
os.environ["TRYOUT_ARG"] = ""  # helper takes it for a navigation style
ME, PD = workbench.NAME, "PartDesignWorkbench"
NOTE = os.path.join(OUT, "normal.json")
Qt = QtCore.Qt
mw = Gui.getMainWindow()


def go(name, wait=0.5):
    Gui.activateWorkbench(name)
    pump(wait)


def start_with(name):
    App.ParamGet("User parameter:BaseApp/Preferences/General").SetString("AutoloadModule", name)


def seen():
    return sorted(w.objectName() for w in mw.findChildren(QtWidgets.QToolBar) + mw.findChildren(QtWidgets.QDockWidget)
                  if w.isVisible() and w.windowTitle() != "Try out")


def on_disk(file=CFG):
    """Which toolbars and docks are on, in the settings file. Not the lengths of the overlays along
    their edges: FreeCAD works them out from the window and writes them down some time later."""
    along = ("OverlayTop/Width", "OverlayBottom/Width", "OverlayLeft/Height", "OverlayRight/Height")
    return {k: v for k, v in saved_layout(file).items() if "MainWindowState" not in k and "Std_TaskView" not in k and not k.endswith(along)}


def as_normal(what):
    with open(NOTE) as f:
        normal = json.load(f)
    d = differences(normal["layout"], layout())
    check(not d, what + ": every toolbar and panel as before" + "".join("\n      " + x for x in d[:12]))
    return normal


def file_is_normal(what, like, file=CFG):
    """like: "quit", "start" or "save", what FreeCAD alone writes then (it is not quite the same)."""
    with open(NOTE) as f:
        d = differences(json.load(f)[like], on_disk(file))
    check(not d, what + ": the settings file holds the normal layout" + "".join("\n      " + x for x in d[:12]))


def arrange():
    """An unusual layout, then a normal quit."""
    go(PD)
    for n, on in (("Edit", False), ("Macro", True)):
        t = mw.findChild(QtWidgets.QToolBar, n)
        t.setVisible(on)
    mw.addToolBar(Qt.LeftToolBarArea, mw.findChild(QtWidgets.QToolBar, "View"))
    mw.findChild(QtWidgets.QDockWidget, "Report view").show()
    pump(0.2)
    mw.resizeDocks([mw.findChild(QtWidgets.QDockWidget, "Model")], [333], Qt.Horizontal)
    pump(0.2)
    check(mw.findChild(QtWidgets.QToolBar, "Macro").isVisible(), "an unusual layout is set up")
    start_with(PD)


def normal():
    """How FreeCAD brings that back by itself: this is the yardstick. Then into Try out and quit."""
    after_plain_quit, after_start = on_disk(FOUND), on_disk()
    go("NoneWorkbench")  # FreeCAD writes some of its settings only at a change of workbench
    go(PD)
    App.saveParameter()
    with open(NOTE, "w") as f:
        json.dump({"layout": layout(), "quit": after_plain_quit, "start": after_start, "save": on_disk()}, f)
    check("Macro" in seen() and "Edit" not in seen() and "Report view" in seen(), "FreeCAD itself keeps the unusual layout: %s" % seen())
    go(ME)
    check(seen() == [], "in Try out: nothing else is shown")


def after_quit():
    """Was closed in Try out. Look, then into Try out again, settings to the disk, kill."""
    file_is_normal("closed in Try out", "quit", FOUND)
    as_normal("started again")
    go(ME)
    mw.resize(mw.width() - 100, mw.height() - 50)
    pump(0.3)
    App.saveParameter()
    file_is_normal("saved while in Try out", "save")


def after_kill():
    """Was killed in Try out. Then Try out becomes the start-up workbench."""
    file_is_normal("killed in Try out", "save", FOUND)
    as_normal("started again")
    start_with(ME)


def started_in():
    """Starts in Try out."""
    check(Gui.activeWorkbench().name() == ME and seen() == [], "starts in Try out, nothing else is shown: %s" % seen())
    check(panel.current is not None and panel.current.isVisible(), "the panel is open")
    App.saveParameter()
    file_is_normal("started in Try out", "start")


def started_in_again():
    """Was killed after starting in Try out; starts there once more. Back must work."""
    check(Gui.activeWorkbench().name() == ME and seen() == [], "starts in Try out again: %s" % seen())
    workbench.back()
    pump(0.6)
    check(Gui.activeWorkbench().name() == PD, "Back goes to the workbench of before the restart: %s" % Gui.activeWorkbench().name())
    as_normal("back")


def quit_normally():
    log("quits")
    QtCore.QTimer.singleShot(0, mw.close)


def kill():
    log("is killed")
    os.kill(os.getpid(), signal.SIGKILL)


run(globals()[STEP], end=kill if STEP in ("after_quit", "started_in") else quit_normally)
