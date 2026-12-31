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


run(pictures)
