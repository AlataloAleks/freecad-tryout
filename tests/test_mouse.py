# SPDX-License-Identifier: LGPL-2.1-or-later
"""The same tool with real mouse and key events sent to the X server.
TRYOUT_ARG = navigation style, default Gui::BlenderNavigationStyle."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import panel  # noqa: E402

V = App.Vector
near = lambda a, b, tol=0.01: (V(*a) - V(*b)).Length < tol
S = {}


def push(text):
    b = S["p"].b[text]
    S["p"].widget().ensureWidgetVisible(b)
    pump(0.1)
    click(middle(b))


def sel():
    return [(x.ObjectName, tuple(x.SubElementNames)) for x in Gui.Selection.getSelectionEx("", 0)]


def top(k, at=0.3):
    """A spot on the top face of a part, off its middle (there may be a hole)."""
    c = S["s"].engine.corners(k)
    z = max(p.z for p in c)
    ps = [p for p in c if abs(p.z - z) < 1e-6]
    m = sum(ps, V()) / len(ps)
    return m + (max(ps, key=lambda p: p.x * 10 + p.y) - m) * (2 * at)


def at(k):
    return S["s"].engine.centre([k])


def start():
    S["doc"], _ = make_model()
    Gui.getDocument(S["doc"].Name).Modified = False
    S["tree"], S["drawn"] = tree(S["doc"]), drawn(S["doc"])
    Gui.activateWorkbench("PartWorkbench")
    pump(0.3)
    mw = Gui.getMainWindow()
    a = [(tb, a) for tb in mw.findChildren(QtWidgets.QToolBar) for a in tb.actions() if a.text() == "Try out"][0]
    click(middle(a[0].widgetForAction(a[1])))
    pump(0.4)
    S["p"] = panel.current
    check(S["p"] is not None, "toolbar button opens the panel")
    S["s"] = S["p"].c.session
    view().viewIsometric()
    view().fitAll()
    pump(0.3)


def picking():
    s = S["s"]
    click(screen(top("Lug")))
    check(s.keys == ["Lug"] and sel() == [("Lug", ("",))] or sel() == [("Lug", ())], "click takes the link, not a face: %s" % sel())
    check(S["p"].name.text() == "Lug", "panel shows the name")
    click(screen(top("LinkInPart")))
    check(s.keys == ["LinkInPart"], "click a link inside an App::Part: %s" % sel())
    key("Control_L", 1)
    click(screen(top("Plate", 0.4)))
    key("Control_L", 0)
    check(s.keys == ["LinkInPart", "Plate"], "Ctrl+click adds: %s %s" % (s.keys, sel()))
    vp = view().graphicsView().viewport()
    o = vp.mapToGlobal(QtCore.QPoint(30, vp.height() - 30))
    click((o.x(), o.y()))
    check(s.keys == [] and sel() == [], "click beside the model: nothing selected")
    push("Group")
    click(screen(top("Lug")))
    check(set(s.keys) == {"Lug", "Body"} and S["p"].name.text() == "Deep", "Group: whole group: %s" % s.keys)
    push("Bigger group")
    check(set(s.keys) == {"Lug", "Body", "MeshPart"} and S["p"].name.text() == "Outer", "Bigger group")
    a = {k: at(k) for k in s.keys}
    p = screen(top("Body"))
    drag(p, (p[0] + 60, p[1] - 120))
    d = [at(k) - a[k] for k in a]
    check(d[0].Length > 5 and all(near(x, d[0]) for x in d), "drag moves the whole group together: %s" % d[0])
    picture("group.png")
    push("Undo")
    check(drawn(S["doc"]) == S["drawn"], "Undo button")
    push("Part")


def dragging():
    s = S["s"]
    S["p"].c.pick(None)
    p = top("Lug")
    q = screen(p)
    a = at("Lug")
    drag(q, (q[0] - 150, q[1] - 90))
    n = screen(p + at("Lug") - a)
    check(abs(n[0] - q[0] + 150) <= 2 and abs(n[1] - q[1] + 90) <= 2, "part follows the mouse: off by %s px" % ((n[0] - q[0] + 150, n[1] - q[1] + 90),))
    b = at("Lug")
    i = S["p"].c.mouse.info(S["p"].c.mouse.on_screen(p + b - a))
    check(i and i["Object"] == "Lug", "FreeCAD picks it at the new place")
    click(screen(p + b - a))
    check(s.keys == ["Lug"] and near(at("Lug"), b), "click on the moved part selects it, does not move it")
    # arrows
    o = S["p"].c.overlay
    for i, name in enumerate("XYZ"):
        b, h = at("Lug"), o.handle_points()[("move", i)]
        u, w = screen(h[1]), screen(h[0])
        k = 60 / max(1, ((u[0] - w[0]) ** 2 + (u[1] - w[1]) ** 2) ** 0.5)
        drag(u, (u[0] + (u[0] - w[0]) * k, u[1] + (u[1] - w[1]) * k))
        d = at("Lug") - b
        check(d[i] > 3 and abs(d[(i + 1) % 3]) + abs(d[(i + 2) % 3]) < 1e-3, "arrow %s moves only along %s: %s" % (name, name, d))
        push("Undo")
    for i, name in enumerate("XYZ"):
        h = o.handle_points()[("turn", i)]
        drag(screen(h[1]), screen(h[3]))
        turn = s.offset()[1]
        r = s.engine.drawn_from_model("Lug").Rotation.Axis
        check(10 < turn < 40 and r[i] > 0.999, "ring %s turns about %s, the way the mouse goes: %.0f deg" % (name, name, turn))
        push("Undo")
    # steps
    push("Put this back")
    push("snap 5")
    q = screen(top("Lug"))
    drag(q, (q[0] - 83, q[1] + 41), release=False)
    d = s.offset()[0]
    check(d.Length > 4 and all(abs(x / 5 - round(x / 5)) < 1e-4 for x in d), "snap 5 mm: %s" % d)
    check(o.marks.getNumChildren() > 0, "snap mark is shown")
    key("Escape")
    pump(0.2)
    check(near(s.offset()[0], (0, 0, 0)), "Escape breaks the drag off")
    button(1, 0)
    pump(0.2)
    push("snap Off")
    # fields and step buttons
    f = S["p"].fields[1]
    click(middle(f), 1)
    f.selectAll()
    for c in ("1", "2", "Return"):
        key(c)
    pump(0.2)
    check(near(s.offset()[0], (0, 12, 0)), "typing a distance: %s" % s.offset()[0])
    push("step 10 mm")
    push("−Z")
    check(near(s.offset()[0], (0, 12, -10)), "minus button")
    push("Put everything back")
    check(drawn(S["doc"]) == S["drawn"], "Put everything back button")


def view_control():
    s = S["s"]
    cam = lambda: (view().getCameraOrientation().Q, view().getCameraNode().height.getValue())
    style = view().getNavigationType()
    p = screen(top("Plate"))
    a = cam()
    click(p, 4)
    check(cam()[1] != a[1], "wheel zooms over a part (%s)" % style)
    click(p, 5)
    a = cam()
    if "Blender" in style:
        drag(p, (p[0] + 90, p[1] + 40), n=2)
        check(cam()[0] != a[0], "middle button turns the view over a part")
        x, a = view().getCameraNode().position.getValue().getValue(), cam()
        key("Shift_L", 1)
        drag(p, (p[0] + 90, p[1] + 40), n=2)
        key("Shift_L", 0)
        check(view().getCameraNode().position.getValue().getValue() != x and cam()[0] == a[0], "Shift + middle button shifts the view")
    elif "Gesture" in style or "Inventor" in style:
        vp = view().graphicsView().viewport()
        o = vp.mapToGlobal(QtCore.QPoint(40, vp.height() - 60))
        drag((o.x(), o.y()), (o.x() + 90, o.y() - 60))
        check(cam()[0] != a[0], "left button beside the model still turns the view")
        a = cam()
        view().viewIsometric()
        view().fitAll()
        pump(0.8)
        q = screen(top("Plate"))
        a, c0 = cam(), at("Plate")
        drag(q, (q[0] + 50, q[1] + 20))
        check(cam()[0] == a[0] and not near(at("Plate"), c0), "left button on a part moves the part, not the view: %s %s" % (at("Plate") - c0, cam()[0] == a[0]))
        s.put_everything_back()
    check(drawn(S["doc"]) == S["drawn"], "turning and zooming moves no part")
    view().viewIsometric()
    view().fitAll()
    pump(0.3)
    vp = view().graphicsView().viewport()
    o = vp.mapToGlobal(QtCore.QPoint(vp.width() - 72, 45))
    a = cam()
    click((o.x(), o.y()))
    pump(1)
    check(cam()[0] != a[0], "navigation cube still works")
    view().viewIsometric()
    view().fitAll()
    pump(0.3)


def box():
    s = S["s"]
    s.pick("Body")
    s.shift(V(200, 0, 0))
    S["p"].c.changed()
    view().fitAll()
    pump(0.3)
    q = [screen(p) for p in s.engine.corners("Body")]
    x0, x1, y0, y1 = min(p[0] for p in q) - 12, max(p[0] for p in q) + 12, min(p[1] for p in q) - 12, max(p[1] for p in q) + 12
    S["p"].c.pick(None)
    q = screen(top("Plate", 0.4))
    key("Shift_L", 1)
    drag(q, (q[0] - 6, q[1] - 6))
    check(s.keys == ["Plate"] and not s.state.moves.get("Plate"), "Shift: a box also starts on a part (right to left takes what it touches): %s" % s.keys)
    drag((x0, y0), (x1, y1))
    key("Shift_L", 0)
    check(s.keys == ["Body"], "box selects the moved part where it is drawn: %s" % s.keys)
    s.put_everything_back()
    S["p"].c.changed()
    view().fitAll()
    pump(0.2)


def holes():
    s, p = S["s"], S["p"]
    view().viewIsometric()
    view().fitAll()
    pump(0.2)
    push("Hole to hole")
    edge = V(10 + 2.5, 70, 48)
    mouse_to(*screen(edge))
    pump(0.3)
    check(p.c.overlay.marks.getNumChildren() == 1, "hole under the mouse is marked")
    click(screen(edge + V(0.4, 0, 0)))
    check(p.c.hole_step == 2 and s.keys == ["Lug"], "first hole taken: %s" % p.msg.text())
    t = V(60 + 2.9, 15, 6)
    mouse_to(*screen(t))
    pump(0.3)
    check(p.c.overlay.marks.getNumChildren() == 2, "both holes are marked")
    picture("holes_before.png")
    click(screen(t))
    c = at("Lug")
    check(near(c, (60, 15, 44)), "hole axes line up, height kept: %s, %s" % (c, p.msg.text()))
    picture("holes_after.png")
    push("Next hole")
    check(near(at("Lug"), (80, 15, 44)), "next hole: %s" % at("Lug"))
    push("Previous hole")
    push("Previous hole")
    check(near(at("Lug"), (40, 15, 44)), "previous hole twice: %s" % at("Lug"))
    push("Previous hole")
    push("Previous hole")
    check(near(at("Lug"), (20, 15, 44)) and "last hole" in p.msg.text(), "end of the row is told")
    push("Put everything back")
    push("Hole to hole")
    click(screen(edge + V(0.4, 0, 0)))
    click(screen(V(100 + 4, 15, 5)))
    check(near(at("Lug"), (100, 15, 44)) and s.row and len(s.row.centres) == 5, "click on a countersink: %s, %s" % (at("Lug"), p.msg.text()))
    import Part
    from tryout.holes import _round_face, _rings
    r = Part.makeBox(20, 20, 5)
    r = r.makeFillet(4, [e for e in r.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.9])
    check(not any(_round_face(x) for x in r.Faces) and not _rings(r), "a rounded corner is not a hole")
    n = paints_after(lambda: s.shift(V(0, 0, 5)))
    check(n > 0, "the view repaints by itself after a move: %d" % n)
    push("Put everything back")
    # a turned hole: the smallest turn
    s.pick("Lug")
    s.turn(0, 90)
    from tryout.holes import Hole, line_up
    s.move(line_up(Hole("Lug", at("Lug"), V(0, 1, 0), 2.5), Hole("Plate", V(20, 15, 6), V(0, 0, 1), 2.5)))
    r = s.engine.drawn_from_model("Lug").Rotation.multVec(V(0, 0, 1))
    check(abs(abs(r.z) - 1) < 1e-6 and near(at("Lug"), (20, 15, 44)), "turned part is turned upright: %s" % r)
    s.put_everything_back()


def layout_buttons():
    """The dialogs, answered with keys while they are open."""
    s, p = S["s"], S["p"]
    said = []

    def answer(keys, then=()):
        def go():
            w = QtWidgets.QApplication.activeModalWidget()
            said.append(w.windowTitle() if w else None)
            for k in keys:
                key(k)
            if then:
                QtCore.QTimer.singleShot(400, lambda: [key(k) for k in then])
        QtCore.QTimer.singleShot(700, go)

    push("Save …")
    check("Save the model first" in p.msg.text(), "unsaved model: %s" % p.msg.text())
    s.layout_file = os.path.join(OUT, "mouse.layouts.json")
    if os.path.exists(s.layout_file):
        os.remove(s.layout_file)
    s.pick("Lug")
    s.shift(V(0, 0, 25))
    answer(["h", "i", "Return"])
    push("Save …")
    pump(0.2)
    check(s.layout_names() == ["hi"] and said == ["Save layout"], "Save with a name: %s" % s.layout_names())
    push("Put everything back")
    push("Open")
    check(near(at("Lug"), (10, 70, 69)), "Open: %s" % p.msg.text())
    answer(["h", "o", "Return"])
    push("Rename …")
    pump(0.2)
    check(s.layout_names() == ["ho"], "Rename: %s" % s.layout_names())
    answer(["Return"])
    push("Delete")
    pump(0.2)
    check(said[-1] == "Delete layout" and s.layout_names() == ["ho"], "Delete asks first, Return means No")
    answer(["Tab", "Return"])
    push("Delete")
    pump(0.2)
    if s.layout_names():  # Yes may come before No
        answer(["Left", "Return"])
        push("Delete")
        pump(0.2)
    check(s.layout_names() == [], "Delete after Yes")
    s.layout_file = None
    push("Put everything back")


def other_tools():
    s, p = S["s"], S["p"]
    p.drag.setChecked(False)
    pump(0.1)
    p.c.pick(None)
    click(screen(top("Plate", 0.4)))
    check(sel() and sel()[0][1] and sel()[0][1][0].startswith("Face"), "Drag off: FreeCAD selects the face as always: %s" % sel())
    check(s.keys == ["Plate"], "and the panel knows the part")
    p.drag.setChecked(True)
    Gui.Selection.clearSelection()
    pump(0.1)
    tw = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget) if w.isVisible() and w.findItems("ArrayPlain", QtCore.Qt.MatchRecursive)][0]
    it = tw.findItems("ArrayPlain", QtCore.Qt.MatchRecursive)[0]
    r = tw.visualItemRect(it)
    q = tw.viewport().mapToGlobal(QtCore.QPoint(r.left() + 30, r.center().y()))
    click((q.x(), q.y()))
    check(s.keys == ["ArrayPlain"], "click in the tree: %s" % s.keys)
    push("See-through")
    push("Hide")
    push("Show all")
    check(drawn(S["doc"]) == S["drawn"], "Hide, See-through, Show all buttons")
    check(tree(S["doc"]) == S["tree"] and not Gui.getDocument(S["doc"].Name).Modified, "model unchanged and not modified after all this")
    a = screen(top("Lug"))
    drag(a, (a[0] + 40, a[1] - 40), release=False)
    App.closeDocument(S["doc"].Name)
    pump(0.3)
    button(1, 0)
    pump(0.3)
    check(p.c.session is None, "document closed in the middle of a drag")


run(start, picking, dragging, view_control, box, holes, layout_buttons, other_tools)
