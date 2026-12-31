# SPDX-License-Identifier: LGPL-2.1-or-later
"""For tests inside hidden_freecad.sh: real mouse events (XTEST), pictures, a test model."""
import ctypes as C
import faulthandler
import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

ADDON, OUT = os.environ["TRYOUT_ADDON"], os.environ["TRYOUT_OUT"]
log_file = open(os.path.join(OUT, "log.txt"), "w")
results = []
faulthandler.enable(log_file)
faulthandler.dump_traceback_later(65, exit=True, file=log_file)  # never hang


def log(*a):
    print(*a, file=log_file, flush=True)


def check(ok, text):
    results.append((bool(ok), text))
    log("ok  " if ok else "FAIL", text)
    return ok


def pump(seconds=0.05):
    end = time.time() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.time() >= end:
            return
        time.sleep(0.002)


# --------------------------------------------------------------------------- mouse
_x, _t = C.CDLL("libX11.so.6"), C.CDLL("libXtst.so.6")
_x.XOpenDisplay.restype = C.c_void_p
_d = C.c_void_p(_x.XOpenDisplay(None))


def _send(f, *a):
    f(_d, *a, C.c_ulong(0))
    _x.XFlush(_d)


def mouse_to(x, y):
    _send(_t.XTestFakeMotionEvent, -1, int(x), int(y))


def button(n, down):
    _send(_t.XTestFakeButtonEvent, n, int(down))


def key(name, down=None):
    mask = {"Shift_L": 1, "Control_L": 4}.get(name)
    if mask:  # Xwayland takes modifiers from its compositor, not from XTEST keys: set them directly
        _x.XkbLockModifiers(C.c_void_p(_d.value), C.c_uint(0x100), C.c_uint(mask), C.c_uint(mask if down else 0))
        _x.XFlush(_d)
        pump(0.05)
        return
    code = _x.XKeysymToKeycode(_d, C.c_ulong(_x.XStringToKeysym(name.encode())))
    for d in ((1, 0) if down is None else (down,)):
        _send(_t.XTestFakeKeyEvent, code, int(d))


def click(p, n=1):
    mouse_to(*p)
    pump(0.06)
    button(n, 1)
    pump(0.03)
    button(n, 0)
    pump(0.1)


def drag(a, b, n=1, steps=12, release=True, wait=0.01):
    mouse_to(*a)
    pump(0.12)
    button(n, 1)
    pump(0.05)
    for i in range(1, steps + 1):
        mouse_to(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        pump(wait)
    pump(0.05)
    if release:
        button(n, 0)
        pump(0.1)


class Paints(QtCore.QObject):
    """Counts how often the 3D view is drawn."""
    n = 0

    def eventFilter(self, o, e):
        self.n += e.type() == QtCore.QEvent.Paint
        return False


def paints_after(f):
    w, c = view().graphicsView().viewport(), Paints()
    pump(0.3)
    w.installEventFilter(c)
    f()
    pump(0.3)
    w.removeEventFilter(c)
    return c.n


def view():
    return Gui.activeDocument().activeView()


def screen(v):
    """World point -> pixel on the X screen."""
    vp = view().graphicsView().viewport()
    from tryout import lens
    q = lens.to_pixel(view(), v)
    o = vp.mapToGlobal(QtCore.QPoint(0, 0))
    return round(o.x() + q[0]), round(o.y() + vp.height() - 1 - q[1])


def middle(w):
    p = w.mapToGlobal(w.rect().center())
    return p.x(), p.y()


def picture(name):
    pump(0.3)
    # from the window itself: the hidden screen hands out old frames now and then
    Gui.getMainWindow().grab().save(os.path.join(OUT, name))


# --------------------------------------------------------------------------- model
def tree(doc):
    """Everything that must not change: placements, visibility, expressions."""
    out = {}
    for o in doc.Objects:
        d = {p: str(getattr(o, p).toMatrix()) if hasattr(getattr(o, p), "toMatrix") else str(getattr(o, p))
             for p in ("Placement", "LinkPlacement", "PlacementList", "VisibilityList", "ExpressionEngine", "Visibility") if hasattr(o, p)}
        if o.ViewObject:
            d["shown"] = o.ViewObject.Visibility
            d["look"] = str([getattr(o.ViewObject, p, None) for p in ("Transparency", "DisplayMode", "OverrideMaterial")])
        out[o.Name] = d
    return out


def drawn(doc):
    """What the Coin nodes hold: must be exactly as before after putting back."""
    from tryout.engine import Nodes, _read
    out = {}
    for o in doc.Objects:
        n = Nodes(doc, o.Name)
        if n.root is not None:
            out[o.Name] = (n.transform and _read(n.transform), n.switch and n.switch.whichChild.getValue(), n.root.getNumChildren())
    return out


def make_model(name="TryTest"):
    """One of each: plain part, link, both kinds of link array, App::Part, groups in
    groups, body, mesh, imported STEP, expression on a placement."""
    import Import
    import Mesh
    import Part
    V = App.Vector
    d = App.newDocument(name)
    plate = Part.makeBox(120, 30, 6)
    for i in range(5):
        plate = plate.cut(Part.makeCylinder(2.5, 10, V(20 + 20 * i, 15, -1)))
        if i == 4:  # countersunk
            plate = plate.cut(Part.makeCone(2.5, 5, 2.5, V(100, 15, 3.5)))
    src = d.addObject("Part::Feature", "Plate")
    src.Shape = plate
    lug = Part.makeBox(20, 20, 8).cut(Part.makeCylinder(2.5, 20, V(10, 10, -5)))
    s2 = d.addObject("Part::Feature", "LugSource")
    s2.Shape = lug
    sheet = d.addObject("Spreadsheet::Sheet", "Params")
    sheet.set("A1", "40")
    sheet.setAlias("A1", "Raise")
    d.recompute()
    link = d.addObject("App::Link", "Lug")
    link.LinkedObject = s2
    link.Placement.Base = V(0, 60, 0)
    link.setExpression("Placement.Base.z", "Params.Raise")
    for n, show, y in (("ArrayShown", True, 100), ("ArrayPlain", False, 140)):
        a = d.addObject("App::Link", n)
        a.LinkedObject = s2
        a.ShowElement = show
        a.ElementCount = 3
        places = [App.Placement(V(30 * i, 0, 0), App.Rotation()) for i in range(3)]
        if show:
            for e, p in zip(a.ElementList, places):
                e.Placement = p
        else:
            a.PlacementList = places
        a.Placement.Base = V(0, y, 0)
    part = d.addObject("App::Part", "Box")
    part.Placement = App.Placement(V(0, 180, 0), App.Rotation(V(0, 0, 1), 90))
    inner = d.addObject("Part::Box", "InPart")
    part.addObject(inner)
    inner2 = d.addObject("App::Link", "LinkInPart")
    inner2.LinkedObject = s2
    inner2.Placement.Base = V(0, 20, 0)
    sub = d.addObject("App::DocumentObjectGroup", "GroupInPart")
    part.addObject(sub)
    sub.addObject(inner2)
    body = d.addObject("PartDesign::Body", "Body")
    pad = body.newObject("PartDesign::AdditiveBox", "Pad")
    pad.Length = pad.Width = pad.Height = 15
    body.Placement.Base = V(150, 0, 0)
    mesh = d.addObject("Mesh::Feature", "MeshPart")
    mesh.Mesh = Mesh.createBox(15, 15, 15)
    mesh.Placement.Base = V(157, 47, 7)
    step = os.path.join(OUT, "in.step")
    Part.makeCone(10, 5, 20, V(158, 88, 0)).exportStep(step)
    before = set(o.Name for o in d.Objects)
    Import.insert(step, d.Name)
    new = [o for o in d.Objects if o.Name not in before and hasattr(o, "Shape")][0]
    new.Label = "FromStep"
    outer = d.addObject("App::DocumentObjectGroup", "Outer")
    deep = d.addObject("App::DocumentObjectGroup", "Deep")
    outer.addObject(deep)
    deep.addObjects([link, body])
    outer.addObject(mesh)
    s2.ViewObject.Visibility = False
    d.recompute()
    pump(0.2)
    view().viewIsometric()
    view().fitAll()
    pump(0.3)
    return d, new.Name


def make_arm(name="Arm", nested=False):
    """A simple arm of four parts: a post, two bars and a slide with a tool, with holes on
    the axes. In a file of its own (App::Part "Arm"); shown by a link in the model that is
    returned. nested: every part sits in the App::Part of the one before. Joint file included."""
    import json
    import Part
    V = App.Vector
    src = App.newDocument(name + "Parts")
    arm = src.addObject("App::Part", "Arm")

    def add(n, shape, colour, holder, at=V()):
        o = src.addObject("Part::Feature", n)
        o.Shape = shape
        o.ViewObject.ShapeColor = colour
        holder.addObject(o)
        o.Placement.Base = at
        return o
    hole = lambda s, x, z, r=4: s.cut(Part.makeCylinder(r, 200, V(x, -100, z), V(0, 1, 0)))
    bar = lambda l: hole(hole(Part.makeBox(l + 24, 10, 24, V(-12, -5, -12)), 0, 0), l, 0)
    post = Part.makeBox(60, 60, 8, V(-30, -40, 0)).fuse(hole(Part.makeBox(24, 10, 92, V(-12, -20, 8)), 0, 88)).removeSplitter()
    # turning post (about Z), shoulder at z 88, elbow 100 further, slide 80 further
    seats = [V(0, 0, 0), V(0, 0, 88), V(100, 0, 88), V(180, 0, 88)]
    shapes = [post, bar(100), bar(80).translated(V(0, 12, 0)), Part.makeBox(10, 10, 60, V(-5, 20, -45))]
    colours = [(0.75, 0.77, 0.8), (0.95, 0.6, 0.2), (0.35, 0.6, 0.85), (0.4, 0.7, 0.45)]
    names = ["Post", "Upper", "Lower", "Tool"]
    holder, base = arm, V()
    for n, s, c, p in zip(names, shapes, colours, seats):
        if nested:
            q = src.addObject("App::Part", n + "Joint")
            holder.addObject(q)
            q.Placement.Base = p - base
            holder, base = q, p
            add(n, s, c, q)
        else:
            add(n, s, c, arm, p)
    src.recompute()
    src.saveAs(os.path.join(OUT, name + " parts.FCStd"))
    d = App.newDocument(name)
    path = os.path.join(OUT, name + ".FCStd")
    d.saveAs(path)  # a link to another file needs this
    table = d.addObject("Part::Box", "Table")
    table.Length, table.Width, table.Height = 420, 220, 10
    table.Placement.Base = V(-100, -110, -10)
    table.ViewObject.ShapeColor = (0.85, 0.8, 0.7)
    link = d.addObject("App::Link", "ArmLink")
    link.LinkedObject = arm
    link.Placement = App.Placement(V(20, 10, 0), App.Rotation(V(0, 0, 1), 20))
    d.recompute()
    d.save()
    end = "Joint" if nested else ""
    rows = [("Turn", "Arm", "turning", V(0, 0, 0), V(0, 0, 1), -180, 180, 0, "Post", None),
            ("Shoulder", "Arm", "turning", V(0, 0, 88), V(0, -1, 0), -30, 120, 10, "Upper", "Turn"),
            ("Elbow", "Arm", "turning", V(100, 0, 88), V(0, -1, 0), -150, 150, 0, "Lower", "Shoulder"),
            ("Reach", "Tool", "sliding", V(180, 0, 88), V(0, 0, -1), 0, 40, 0, "Tool", "Elbow")]
    js = [{"name": a, "group": g, "kind": k, "within": "ArmLink", "point": list(p), "direction": list(v), "limits": [lo, hi], "start": st,
           "parts": ["ArmLink/" + part + end], "parent": up} for a, g, k, p, v, lo, hi, st, part, up in rows]
    with open(os.path.join(OUT, name + ".joints.json"), "w") as f:
        json.dump({"format": "tryout-joints", "version": 1, "joints": js}, f, indent=1)
    for x in (src, d):
        Gui.getDocument(x.Name).Modified = False
    App.setActiveDocument(d.Name)
    Gui.activateView("Gui::View3DInventor", True)
    pump(0.2)
    view().viewIsometric()
    view().fitAll()
    pump(0.3)
    return d, src


def layout():
    """Every toolbar and dock panel, and the saved settings about them. Not our own panel."""
    import json
    mw, W = Gui.getMainWindow(), QtWidgets
    out = {}
    for t in mw.findChildren(W.QToolBar):
        out["toolbar " + t.objectName()] = [t.isHidden(), t.isVisible(), str(mw.toolBarArea(t)), t.geometry().getRect() if t.isVisible() else None,
                                            t.isFloating(), mw.toolBarBreak(t), type(t.parent()).__name__]
    for d in mw.findChildren(W.QDockWidget):
        if d.windowTitle() != "Try out":
            out["dock " + d.objectName()] = [d.isHidden(), d.isVisible(), str(mw.dockWidgetArea(d)), d.geometry().getRect() if d.isVisible() else None,
                                             d.isFloating(), sorted(x.objectName() for x in mw.tabifiedDockWidgets(d)), type(d.parent()).__name__]
    for t in mw.findChildren(W.QTabWidget):
        if t.metaObject().className() == "Gui::OverlayTabWidget":
            out["overlay " + t.objectName()] = [t.isHidden(), t.isVisible(), t.geometry().getRect() if t.isVisible() else None, [t.tabText(i) for i in range(t.count())]]
    out["3D area"] = mw.centralWidget().geometry().getRect()
    out["menu bar"] = mw.menuBar().isVisible()
    out["status bar"] = mw.statusBar().isVisible()
    return json.loads(json.dumps(out))


def saved_layout(file=None):
    """The settings about toolbars and dock panels, now in FreeCAD or in a user.cfg on the disk."""
    import xml.etree.ElementTree as X
    if file is None:
        file = os.path.join(OUT, "settings.xml")
        App.ParamGet("User parameter:BaseApp").Export(file)
    out = {}

    def walk(e, path):
        for x in e:
            p = path + [x.get("Name") or ""]
            if x.tag == "FCParamGroup" or x.tag == "FCParameters":
                walk(x, p)
            elif "/MainWindow/Toolbars/" in "/".join(p) or "/MainWindow/DockWindows/" in "/".join(p) or p[-2:] == ["MainWindow", "MainWindowState"]:
                out["/".join(p[-3:])] = x.get("Value") or x.text
    walk(X.parse(file).getroot(), ["", ""])
    return out


def differences(a, b):
    return ["%s: %s -> %s" % (k, str(a.get(k))[:150], str(b.get(k))[:150]) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def run(*tests, end=None):
    """Run after FreeCAD is up, one FreeCAD for the whole file, then quit, or do end().
    TRYOUT_ONLY=start,holes runs only these."""
    only = [x for x in os.environ.get("TRYOUT_ONLY", "").split(",") if x]
    tests = [t for t in tests if not only or t.__name__ in only]

    def go():
        t0 = time.time()
        try:
            mw = Gui.getMainWindow()
            mw.showMaximized()
            App.ParamGet("User parameter:BaseApp/Preferences/View").SetString("NavigationStyle", os.environ.get("TRYOUT_ARG") or "Gui::BlenderNavigationStyle")
            pump(0.5)
            for t in tests:
                log("--- %s (%.0f s)" % (t.__name__, time.time() - t0))
                try:
                    t()
                except Exception:
                    check(False, t.__name__ + " stopped:\n" + traceback.format_exc()[-500:])
                    picture("stopped_%s.png" % t.__name__)
        finally:
            rv = Gui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
            err = [x for x in (rv.toPlainText() if rv else "").splitlines()]
            for i, x in enumerate(err):
                if "Try out: Traceback" in x:
                    log("REPORT", "\n".join(err[i:i + 14]))
            bad = [t for ok, t in results if not ok]
            log("%d checks, %d failed, %.0f s" % (len(results), len(bad), time.time() - t0))
            if end:
                end()
            else:
                os._exit(1 if bad else 0)
    QtCore.QTimer.singleShot(1500, go)
