# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures for the README, of the plain test model, made with real mouse events.
They land in the "out" folder of TRYOUT_WORK; copy them to screenshots/ after a look."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import panel  # noqa: E402

V = App.Vector


def pictures():
    d, step = make_model("Example")
    for name, colour in (("Plate", (0.75, 0.77, 0.8)), ("LugSource", (0.95, 0.6, 0.2)), ("InPart", (0.35, 0.6, 0.85)),
                         ("Body", (0.4, 0.7, 0.45)), (step, (0.8, 0.4, 0.4))):
        d.getObject(name).ViewObject.ShapeColor = colour
    Gui.activateWorkbench("PartWorkbench")
    p = panel.toggle()
    pump(0.3)
    c, s, b = p.c, p.c.session, p.b
    view().viewIsometric()
    view().fitAll()
    pump(1)
    picture("1_panel.png")
    top = lambda k: screen(s.engine.centre([k]) + V(6, 0, 4))
    q = top("Lug")
    drag(q, (q[0] - 60, q[1] - 90))
    check(s.keys == ["Lug"], "part dragged")
    picture("2_part_dragged.png")
    s.put_everything_back()
    c.set_level(1)
    q = screen(s.engine.centre(["Body"]) + V(0, 0, 7.5))
    drag(q, (q[0] + 40, q[1] - 110))
    check(set(s.keys) == {"Lug", "Body"}, "group moved")
    picture("3_group_moved.png")
    s.put_everything_back()
    c.set_level(0)
    s.pick("Plate")
    c.do(s.toggle_clear)
    s.pick("ArrayPlain")
    c.do(s.toggle_clear)
    c.pick(None)
    picture("4_see_through.png")
    s.put_everything_back()
    c.changed()
    click(middle(b["Hole to hole"]))
    click(screen(V(10 + 2.9, 70, 48)))
    mouse_to(*screen(V(60 + 2.9, 15, 6)))
    pump(0.3)
    picture("5a_hole_to_hole_marks.png")
    click(screen(V(60 + 2.9, 15, 6)))
    check((s.engine.centre(["Lug"]) - V(60, 15, 44)).Length < 0.01, "holes lined up")
    picture("5b_hole_to_hole_done.png")
    App.closeDocument(d.Name)


def arm():
    d, src = make_arm("Example")
    p = panel.current
    p.c.attach()
    s = p.c.session
    s.set_joints(dict(Turn=-25, Shoulder=70, Elbow=-65, Reach=20))
    p.c.changed()
    p.widget().ensureWidgetVisible(p.joint_box)
    view().fitAll()
    picture("6_joints.png")
    App.closeDocument(d.Name)
    App.closeDocument(src.Name)
    pump(0.2)


def apart():
    """A box with a seal, a lid and four pins."""
    import Part
    d = App.newDocument("Example2")
    corners = [(x, y) for x in (8, 72) for y in (8, 52)]
    pins = lambda s: s.cut(Part.makeCompound([Part.makeCylinder(2.5, 80, V(x, y, -10)) for x, y in corners]))
    room = Part.makeBox(52, 32, 40, V(14, 14, 4))
    for n, shape, colour in (("Box", pins(Part.makeBox(80, 60, 25).cut(room)), (0.35, 0.6, 0.85)),
                             ("Board", Part.makeBox(48, 28, 3, V(16, 16, 10)), (0.4, 0.7, 0.45)),
                             ("Seal", pins(Part.makeBox(80, 60, 2, V(0, 0, 25)).cut(room)), (0.3, 0.3, 0.32)),
                             ("Lid", pins(Part.makeBox(80, 60, 5, V(0, 0, 27))), (0.95, 0.6, 0.2))):
        o = d.addObject("Part::Feature", n)
        o.Shape, o.ViewObject.ShapeColor = shape, colour
    for i, (x, y) in enumerate(corners):
        o = d.addObject("Part::Feature", "Pin%d" % (i + 1))
        o.Shape = Part.makeCylinder(2.4, 22, V(x, y, 10)).fuse(Part.makeCylinder(4.5, 4, V(x, y, 32)))
        o.ViewObject.ShapeColor = (0.75, 0.77, 0.8)
    d.recompute()
    p = panel.current
    p.c.attach()
    p.c.session.set_spread(100, up=True, each=True)
    p.c.changed()
    p.widget().ensureWidgetVisible(p.spread_box)
    view().viewIsometric()
    view().fitAll()
    picture("7_spread_apart.png")
    App.closeDocument(d.Name)


def workbench():
    if panel.current:
        panel.current.close()
    d, src = make_arm("Example3")
    Gui.activateWorkbench("TryOutWorkbench")
    pump(0.6)
    s = panel.current.c.session
    s.set_joints(dict(Turn=-25, Shoulder=60, Elbow=-50, Reach=15))
    s.pick("Table")
    panel.current.c.changed()
    view().viewIsometric()
    view().fitAll()
    pump(0.8)
    picture("8_workbench.png")
    Gui.activateWorkbench("PartDesignWorkbench")
    pump(0.3)


run(pictures, arm, apart, workbench)
