# SPDX-License-Identifier: LGPL-2.1-or-later
"""The workbench "Try out": only the 3D view and the panel, and afterwards every toolbar and
dock panel exactly as before, in the window and in the settings. What happens over a restart
is in test_restart.sh."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import clean, control, panel, workbench  # noqa: E402

V, W, Qt = App.Vector, QtWidgets, QtCore.Qt
ME = workbench.NAME
S = {}
mw = Gui.getMainWindow()


def go(name, wait=0.4):
    Gui.activateWorkbench(name)
    pump(wait)


def dock(name):
    return mw.findChild(W.QDockWidget, name)


def bar(name):
    return mw.findChild(W.QToolBar, name)


def seen():
    """Toolbars and docks one can see, without our panel."""
    return sorted(w.objectName() for w in mw.findChildren(W.QToolBar) + mw.findChildren(W.QDockWidget)
                  if w.isVisible() and w.windowTitle() != "Try out")


def settings():
    """Without two entries that FreeCAD itself changes: the window state is written only when it
    quits, and Std_TaskView says whether the Tasks overlay happened to show at the last switch
    (opening a model is enough). What is really on the screen is in layout()."""
    return {k: v for k, v in saved_layout().items() if "MainWindowState" not in k and "Std_TaskView" not in k}


def note():
    S["layout"], S["saved"] = layout(), settings()


def same(what, saved_only=False):
    d = differences(S["saved"], settings())
    if not saved_only:
        d += differences(S["layout"], layout())
    return check(not d, what + "".join("\n      " + x for x in d[:12]))


def unusual_layout():
    """Not FreeCAD's own: things off, on, moved, resized and floating."""
    go("PartDesignWorkbench")
    bar("Edit").hide()
    bar("Macro").show()
    mw.addToolBar(Qt.LeftToolBarArea, bar("View"))
    mw.insertToolBarBreak(bar("Structure"))
    dock("Report view").show()
    dock("Selection view").show()
    dock("Selection view").setFloating(True)
    dock("Selection view").setGeometry(700, 400, 300, 200)
    pump(0.2)
    mw.resizeDocks([dock("Model")], [333], Qt.Horizontal)
    mw.resizeDocks([dock("Report view")], [177], Qt.Vertical)
    pump(0.3)
    go("PartWorkbench")
    go("PartDesignWorkbench")
    note()
    go("PartWorkbench")
    go("PartDesignWorkbench")
    same("FreeCAD alone, to another workbench and back: the comparison itself is steady")


def on_and_back():
    go(ME)
    check(seen() == [], "on: no toolbar and no other panel is left: %s" % seen())
    check(panel.current is not None and panel.current.isVisible() and mw.menuBar().isVisible(), "the panel is open and the menu bar is there")
    check(mw.findChild(W.QMdiArea).isVisible(), "the 3D area with the document tabs is there")
    same("the settings still hold the normal layout", True)
    saved = saved_layout()["Preferences/MainWindow/MainWindowState"]
    check(saved == bytes(workbench.mode.clean.state.toBase64()).decode(), "also the window state in the settings is the normal one")
    n, f = [0], clean.CleanWindow._hold
    clean.CleanWindow._hold = lambda me: (n.__setitem__(0, n[0] + 1), f(me))
    pump(1)
    clean.CleanWindow._hold = f
    check(n[0] == 0, "and nothing runs on in the background: %d" % n[0])
    click(middle(workbench.mode.bar.back))
    pump(0.4)
    check(Gui.activeWorkbench().name() == "PartDesignWorkbench", "Back to FreeCAD goes to the workbench of before")
    check(panel.current is None, "the panel is closed again")
    same("everything exactly as before")


def by_hand():
    go(ME)
    bar("View").toggleViewAction().trigger()     # View > Toolbars
    bar("Clipboard").toggleViewAction().trigger()  # is off in the normal layout
    dock("Python console").toggleViewAction().trigger()
    pump(0.6)  # longer than FreeCAD takes to apply its settings
    check(seen() == ["Clipboard", "Python console", "View"], "what is switched on by hand stays, and only that: %s" % seen())
    same("the settings are still the normal ones", True)
    bar("View").toggleViewAction().trigger()
    pump(0.4)
    check("View" not in seen(), "and it can be switched off again")
    tree = workbench.mode.bar.tree
    click(middle(tree))
    pump(0.4)
    check(dock("Model").isVisible() and tree.isChecked(), "Model tree shows the tree")
    dock("Model").toggleViewAction().trigger()
    pump(0.4)
    check(not dock("Model").isVisible() and not tree.isChecked(), "closed another way: the button knows")
    b = mw.findChild(W.QToolButton, "toggleBottomPanelsButton")
    dock("Python console").toggleViewAction().trigger()
    pump(0.2)
    click(middle(b))
    pump(0.4)
    check(dock("Report view").isVisible(), "the panel button in the status bar works")
    workbench.back()
    pump(0.4)
    same("everything as before")


def back_and_forth():
    for i in range(24):  # FreeCAD alone: it also writes down whether the Tasks overlay shows at that moment
        go(("PartWorkbench", "PartDesignWorkbench")[i % 2], (0, 0, 0.02, 0.12, 0.05)[i % 5])
    pump(0.4)
    d = differences(S["saved"], settings())
    log("     FreeCAD alone, 24 fast switches, settings:", d or "the same")
    go("PartWorkbench")
    go("PartDesignWorkbench")
    note()
    for i in range(24):
        go((ME, "PartWorkbench", ME, "PartDesignWorkbench")[i % 4], (0, 0, 0.02, 0.12, 0.05)[i % 5])
    pump(0.4)
    check(Gui.activeWorkbench().name() == "PartDesignWorkbench" and workbench.mode.clean is None and panel.current is None, "24 fast switches: off, panel closed")
    same("everything as before")


def another_workbench():
    # Not Draft: without Try out too, its status bar tools show or hide a while after a switch
    go("MeshWorkbench", 1)
    go("PartDesignWorkbench", 0.5)  # the first time, new toolbars change the layout
    go("PartWorkbench")
    go("PartDesignWorkbench")
    note()
    go("MeshWorkbench", 0.5)
    direct = layout()
    go("PartDesignWorkbench", 0.5)
    go(ME)
    go("MeshWorkbench", 0.6)  # View > Workbench, not the Back button
    d = differences(direct, layout())
    check(not d, "leaving to a third workbench: its layout is as without Try out" + "".join("\n      " + x for x in d[:12]))
    go("PartDesignWorkbench", 0.5)
    same("and the one of before is as it was")


def toolbar_that_comes_later():
    go(ME)
    t = mw.addToolBar("Another add-on")
    t.setObjectName("AnotherAddOn")
    t.addAction("Hello")
    pump(0.3)
    check(not t.isVisible(), "a toolbar that another add-on makes now is not shown")
    workbench.back()
    pump(0.4)
    check(t.isVisible(), "it is there after going back")
    mw.removeToolBar(t)
    t.setParent(None)
    t.deleteLater()
    pump(0.3)
    same("the rest is as before")


def closed_with_x():
    go(ME)
    p = panel.current
    x = [b for b in p.findChildren(W.QAbstractButton) if b.objectName() == "qt_dockwidget_closebutton"][0]
    click(middle(x))
    pump(0.5)
    check(Gui.activeWorkbench().name() == "PartDesignWorkbench" and panel.current is None, "the X of the panel goes back too")
    same("everything as before")
    go(ME)
    Gui.runCommand("TryOut_Panel")  # View > Try out
    pump(0.5)
    check(Gui.activeWorkbench().name() == "PartDesignWorkbench", "so does View > Try out")
    same("everything as before")


def panel_was_open():
    p = panel.toggle()
    pump(0.3)
    mw.resizeDocks([p], [420], Qt.Horizontal)
    pump(0.3)
    a, where = layout(), p.geometry().getRect()
    d, _ = make_model()
    s = p.c.session
    s.pick("Lug")
    p.c.do(s.shift, V(0, 0, 25))
    go(ME)
    check(panel.current is p and workbench.mode.bar.isVisible(), "a panel that is open already is taken")
    check(s.state.moves, "going in leaves the try-out as it is")
    workbench.back()
    pump(0.4)
    check(panel.current is p and p.isVisible() and workbench.mode.bar is None and s.state.moves, "it stays open, with the try-out")
    App.closeDocument(d.Name)
    pump(0.5)
    x = differences(a, layout())
    check(not x and p.geometry().getRect() == where, "everything as before, the panel too: %s %s %s" % (where, p.geometry().getRect(), x[:5]))
    p.close()
    pump(0.4)


def nothing_lost():
    d, _ = make_model()
    before, nodes = tree(d), drawn(d)
    go(ME)
    s = panel.current.c.session
    click(screen(s.engine.centre(["MeshPart"])))
    check(s.keys == ["MeshPart"], "clicking works in the workbench")
    panel.current.c.do(s.shift, V(0, 0, 30))
    panel.current.c.do(s.hide)
    was = s.state
    workbench.back()
    pump(0.4)
    check(drawn(d) == nodes and tree(d) == before, "going back puts the view back; the model never changed")
    go(ME)
    panel.current.c.do(panel.current.c.session.undo)
    check(panel.current.c.session.state == was, "Undo after coming back brings the try-out back")
    App.closeDocument(d.Name)
    pump(0.4)
    check(panel.current.c.session is None and panel.current.empty.isVisible() and "wrong" not in panel.current.msg.text(), "last model closed: the panel says how to open one")
    workbench.back()
    pump(0.4)


def no_model():
    go(ME)
    p = panel.current
    check(p.name.text() == "Open a model" and p.empty.isVisible() and not p.msg.text(), "no model open: %r" % p.empty.text())
    for name, b in p.b.items():
        if b.isEnabled() and b.isVisible() and name not in ("← Back to FreeCAD", "Open a file …", "Model tree"):
            b.click()
    check(not p.msg.text(), "every button that can be pressed then does no harm: %r" % p.msg.text())
    found = []

    def look():
        w = W.QApplication.activeModalWidget()
        found.append(type(w).__name__)
        if w:
            w.close()
    QtCore.QTimer.singleShot(1200, look)
    click(middle(workbench.mode.bar.open))
    pump(1.4)
    check(found and found[0] != "NoneType", "Open a file asks for a file: %s" % found)
    workbench.back()
    pump(0.4)


def task():
    d, _ = make_model()
    go("PartWorkbench")
    go("PartDesignWorkbench")
    a = layout()
    go(ME)

    class Task:
        form = W.QLabel("a task")
    Gui.Control.showDialog(Task())
    pump(0.6)
    check(Task.form.isVisible(), "a task of FreeCAD can be seen: %s" % seen())
    Gui.Control.closeDialog()
    pump(0.4)
    workbench.back()
    pump(0.5)
    x = differences(a, layout())
    check(not x, "everything as before" + "".join("\n      " + y for y in x[:8]))
    # the Model panel in FreeCAD's overlay
    m = dock("Model")
    b = [x for x in m.titleBarWidget().children() if x.objectName() == "OBTN Overlay"][0]
    click(middle(b))
    pump(0.6)
    check(m.parent() is not mw, "the Model panel is in the overlay now")
    go("PartWorkbench")
    go("PartDesignWorkbench")
    a = layout()
    go(ME, 1)  # FreeCAD builds its overlay once more, up to half a second after the switch
    n, f = [0], clean.CleanWindow._hold
    clean.CleanWindow._hold = lambda me: (n.__setitem__(0, n[0] + 1), f(me))
    pump(1)
    clean.CleanWindow._hold = f
    check(m.visibleRegion().isEmpty() and n[0] == 0, "overlay: not there either, and quiet: %d" % n[0])
    v = view().graphicsView().viewport()
    q = v.mapToGlobal(QtCore.QPoint(3, v.height() // 2))
    mouse_to(q.x(), q.y())  # near the edge FreeCAD lets an overlay come out
    pump(0.7)
    check(m.visibleRegion().isEmpty(), "overlay: it does not come out at the edge")
    click(middle(workbench.mode.bar.tree))
    pump(0.5)
    check(not m.visibleRegion().isEmpty() and workbench.mode.bar.tree.isChecked(), "overlay: Model tree shows it")
    workbench.back()
    pump(0.6)
    x = differences(a, layout())
    check(not x, "overlay: everything as before" + "".join("\n      " + y for y in x[:8]))
    App.closeDocument(d.Name)


run(unusual_layout, on_and_back, by_hand, back_and_forth, another_workbench, toolbar_that_comes_later, closed_with_x,
    panel_was_open, nothing_lost, no_model, task)
