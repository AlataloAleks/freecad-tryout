# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quit FreeCAD with the panel open and a part moved: no question, no crash.
TRYOUT_ARG=control: without the panel, only reads o.Mesh; shows FreeCAD's own crash.
Good when the script prints "freecad ended with 0" and no "asked: <QMessageBox ...>" line."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403


def go():
    from tryout import panel
    d, _ = make_model()
    d.saveAs(os.path.join(OUT, "quit.FCStd"))
    log("modified after saving from a script, before the panel is open:", Gui.getDocument(d.Name).Modified)
    Gui.runCommand("Std_Save")  # what the user does; a script's save leaves the flag on
    log("modified after Save:", Gui.getDocument(d.Name).Modified)
    if os.environ["TRYOUT_ARG"] == "control":
        d.MeshPart.Mesh
        QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)
        return
    p = panel.toggle()
    pump(0.3)
    s = p.c.session
    s.pick("Lug")
    s.shift(App.Vector(0, 0, 30))
    s.toggle_clear()
    s.set_spread(30)
    make_arm()  # and a joint inside a linked file
    p.c.attach()
    p.c.session.set_joints({"Shoulder": 80})
    for d2 in App.listDocuments().values():  # saved by a script: the flag is still on, take it off
        Gui.getDocument(d2.Name).Modified = False
    log("joints:", p.c.session.state.joints)
    log("moved:", list(s.state.moves), "modified:", Gui.getDocument(d.Name).Modified)
    QtCore.QTimer.singleShot(1500, lambda: (log("asked:", QtWidgets.QApplication.activeModalWidget()), log_file.flush()))
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, go)
