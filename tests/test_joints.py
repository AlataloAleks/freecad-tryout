# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints and Spread apart: the numbers, the file, undo, layouts, linked files. Calls the
tool directly; the mouse is in test_joint_mouse.py."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import control, layouts, panel, parts  # noqa: E402

V, P, R = App.Vector, App.Placement, App.Rotation
near = lambda a, b, tol=1e-3: (V(*a) - V(*b)).Length < tol
S = {}


def tip(t, s, e, r, x=0.0):
    """Where the tool's own origin is, worked out by hand: sines and cosines only.
    s counts from 10 (start of the shoulder), plus lifts the arm."""
    a, b = math.radians(s - 10), math.radians(s - 10 + e)
    out = 100 * math.cos(a) + 80 * math.cos(b) + r * math.sin(b)
    up = 88 + 100 * math.sin(a) + 80 * math.sin(b) - r * math.cos(b)
    w = math.radians(20 + t)
    return V(20 + out * math.cos(w), 10 + out * math.sin(w), up)


def all_state():
    return [(tree(d), drawn(d), Gui.getDocument(d.Name).Modified) for d in (S["doc"], S["src"])]


def open_arm(name, nested):
    S["doc"], S["src"] = make_arm(name, nested)
    S["before"] = all_state()
    if S.get("p") is None:
        S["p"] = panel.toggle()
    pump(0.3)
    S["s"] = S["p"].c.session
    S["file"] = open(S["s"]._joint_file()).read()
    check(S["s"].doc == S["doc"] and list(S["s"].joints) == ["Turn", "Shoulder", "Elbow", "Reach"] and not S["s"].joint_note,
          "%s: joints are read: %s %s" % (name, list(S["s"].joints), S["s"].joint_note))


def close_docs():
    a, b = S["doc"].Name, S["src"].Name
    App.closeDocument(a)
    App.closeDocument(b)
    pump(0.2)


def chain(end=""):
    s, e = S["s"], S["s"].engine
    tool = "ArmLink/Tool" + end
    worst = 0
    for pose in ((0, 10, 0, 0), (0, 70, 0, 0), (30, 55, -60, 25), (-120, 110, 100, 40), (90, -30, -150, 10)):
        s.set_joints(dict(zip(("Turn", "Shoulder", "Elbow", "Reach"), pose)))
        worst = max(worst, (e.place_of(tool).Base - tip(*pose)).Length)
    check(worst < 1e-3, "four joints in a chain, 5 poses: tool at most %.6f mm from the formula" % worst)
    # and is it really drawn there?
    s.set_joints(dict(Turn=30, Shoulder=55, Elbow=-60, Reach=25))
    view().viewFront()
    view().fitAll()
    pump(0.2)
    m = S["p"].c.mouse
    place = e.place_of(tool)
    seen = [parts.label(S["doc"], m.key_at(i, deep=True) or "") for z in (-40, 10) for i in (m.part_info(m.on_screen(place.multVec(V(0, 20, z)))),) if i]
    check("Tool" in seen, "the view finds the tool at its new place: %s" % seen)
    view().viewIsometric()
    view().fitAll()
    check(S["before"][0][0] == tree(S["doc"]) and S["before"][1][0] == tree(S["src"]), "nothing in the two documents changed")
    check(not any(Gui.getDocument(d.Name).Modified for d in (S["doc"], S["src"])), "neither is modified")
    s.reset_joints()
    check(all_state() == S["before"], "Reset joints: the view is exactly as before")


def flat():
    open_arm("Arm", False)
    chain()


def undo_and_layouts():
    s, d = S["s"], S["doc"]
    n = s.at
    for v in range(10, 60, 5):
        s.slide({"Shoulder": v})
    s.slid()
    check(s.at == n + 1 and abs(s.joint_value("Shoulder") - 55) < 1e-9, "one drag of a slider is one undo step")
    s.undo()
    check(all_state() == S["before"], "undo")
    s.redo()
    check(s.joint_value("Shoulder") == 55, "redo")
    s.set_joints({"Elbow": 9999})
    check(s.joint_value("Elbow") == 150, "never past a limit")
    s.save_layout("Up")
    where = s.engine.place_of("ArmLink/Tool")
    s.put_everything_back()
    check(all_state() == S["before"], "Put everything back")
    check(s.open_layout("Up") == [] and near(s.engine.place_of("ArmLink/Tool").Base, where.Base, 1e-4), "a layout keeps the joints")
    f = s._file()
    data = json.load(open(f))
    data["layouts"].append({"name": "Old", "parts": [{"part": "Table", "label": "Table", "move": [0, 0, 5]}]})
    data["layouts"].append({"name": "Strange", "parts": [], "joints": {"Shoulder": 40, "Wing": 3, "Elbow": "x"}, "spread": "much"})
    json.dump(data, open(f, "w"))
    check(s.open_layout("Old") == [] and s.state.joints == {} and near(s.offset()[0] if s.set_keys(["Table"]) else s.offset()[0], (0, 0, 5)), "a layout without joints still opens")
    check(s.open_layout("Strange") == ["joint Wing"] and s.state.joints == {"Shoulder": 40.0}, "a joint that is gone is named")
    s.put_everything_back()


def with_other_things():
    s, e, d = S["s"], S["s"].engine, S["doc"]
    tool = "ArmLink/Tool"
    s.set_joints(dict(Shoulder=55, Elbow=-60))
    a = e.place_of(tool)
    s.pick("ArmLink")
    s.shift(V(50, 0, 30))
    check(near(e.place_of(tool).Base - a.Base, (50, 0, 30)), "the whole arm moved by hand takes the legs' pose along")
    s.turn(2, 90)
    q = e.place_of("ArmLink").multiply(e.place_of("ArmLink", True).inverse())
    s.set_joints(dict(Reach=20))
    check(near(e.place_of(tool).Base, q.multVec(tip(0, 55, -60, 20))), "joints go on working in the arm that was moved and turned")
    s.hide()
    check(not e.is_drawn("ArmLink") and not e.is_drawn(tool), "hidden with the arm")
    s.set_joints(dict(Reach=0))
    s.show_all()
    s.toggle_clear()
    s.set_joints(dict(Reach=5))
    s.toggle_clear()
    s.put_back()
    check(s.state.joints == {} and all_state() == S["before"], "Put this back: the arm and the joints in it")
    s.put_everything_back()
    # a joint for loose parts of the open model, moved by hand as well
    raw = {"name": "Lid", "kind": "turning", "point": [-100, 0, 0], "direction": [0, -1, 0], "limits": [0, 90], "start": 0, "parts": ["Table"], "note": "mine"}
    s.write_joint(None, dict(raw))
    s.pick("Table")
    s.shift(V(0, 0, 40))
    s.set_joints({"Lid": 90})
    p = e.place_of("Table")
    check(near(p.multVec(V(420, 0, 10)), (-100, -110, 460)), "by hand and joint together: %s" % p.multVec(V(420, 0, 10)))
    now = e.centre(["Table"])
    s.shift(V(5, 0, 0))
    check(near(e.centre(["Table"]) - now, (5, 0, 0)), "moving by hand while the joint is turned goes where the mouse goes")
    s.put_everything_back()
    s.write_joint("Lid", dict(s.raw_joint("Lid"), name="Flap", limits=[0, 45], parent="Turn"))
    s.set_joints({"Flap": 90})
    check(s.joint_value("Flap") == 45 and s.joints["Flap"].parent == "Turn" and s.raw_joint("Flap")["note"] == "mine", "joint renamed, new limits and parent; unknown entries stay")
    s.write_joint("Turn", dict(s.raw_joint("Turn"), name="Swing"))
    check(s.joints["Flap"].parent == "Swing" and s.joints["Shoulder"].parent == "Swing", "the joints it carries follow a new name")
    try:
        s.write_joint("Swing", dict(s.raw_joint("Swing"), parent="Reach"))
        check(False, "a circle must be refused")
    except layouts.LayoutError as x:
        check("cannot" in str(x), "a circle is refused: %s" % x)
    s.write_joint("Swing", dict(s.raw_joint("Swing"), name="Turn"))
    s.delete_joint("Shoulder")
    check(s.joints["Elbow"].parent == "Turn" and "Shoulder" not in s.joints, "deleted; what it carried moves with its parent")
    s.delete_joint("Flap")
    s.put_everything_back()
    open(s._joint_file(), "w").write(S["file"])
    s.read_joints(again=True)


def recompute():
    s, e, d = S["s"], S["s"].engine, S["doc"]
    path, raw = s._joint_file(), json.load(open(s._joint_file()))
    s.set_joints({"Elbow": 45})
    S["src"].Lower.Placement.Base = V(100, 0, 98)  # the model itself changes
    S["src"].recompute()
    pump(0.2)
    check(near(e.place_of("ArmLink/Lower", True).Base - e.place_of("ArmLink/Upper", True).Base, (100 * math.cos(math.radians(20)), 100 * math.sin(math.radians(20)), 10)), "a change of the model is noticed")
    S["src"].Lower.Placement.Base = V(100, 0, 88)
    S["src"].recompute()
    pump(0.2)
    check(abs(e.place_of("ArmLink/Lower").Rotation.Angle) > 0.7, "the joint is still on top")
    s.reset_joints()
    check([x[1] for x in all_state()] == [x[1] for x in S["before"]], "and goes back exactly")
    # the file is changed by hand while the model is open
    raw["joints"][0]["limits"] = [-10, 10]
    json.dump(raw, open(path, "w"))
    os.utime(path, (1, 1))
    S["p"].c.view_changed()
    pump(0.2)
    check(s.joints["Turn"].high == 10, "a changed joints file is read again")
    for d2 in (S["doc"], S["src"]):
        Gui.getDocument(d2.Name).Modified = False
    S["before"] = all_state()


def broken():
    s = S["s"]
    path = s._joint_file()
    good = open(path).read()

    def put(text):
        open(path, "w").write(text if isinstance(text, str) else json.dumps(text))
        s.read_joints(again=True)
        S["p"].refresh()
        return s.joint_note
    note = put('{"format": "tryout-joints", "joints": [')
    check("Cannot read Arm.joints.json" in note and not s.joints and S["p"].joint_box.note.isVisible(), "broken file: %s" % note)
    try:
        s.write_joint(None, {"name": "X", "point": [0, 0, 0], "direction": [0, 0, 1], "limits": [0, 1], "parts": ["Table"]})
        check(False, "a broken file must not be overwritten")
    except layouts.LayoutError:
        check(open(path).read().endswith("["), "a broken file is not overwritten")
    for text in ('[]', '{"format": "tryout-joints", "joints": 5}', '{"format": "tryout-joints", "joints": [{"names": 1}]}', '\x00\xff'):
        check("Cannot read" in put(text), "clear message: %s" % s.joint_note)
    data = json.loads(good)
    js = {j["name"]: j for j in data["joints"]}
    js["Turn"]["limits"] = [10]
    js["Shoulder"]["direction"] = [0, 0, 0]
    js["Elbow"]["parent"] = "Reach"
    js["Reach"]["parts"] = ["ArmLink/Tool", "ArmLink/Claw", "Nowhere"]
    note = put(data)
    check(list(s.joints) == ["Elbow", "Reach"] and all(x in note for x in ("Turn is left out", "Shoulder is left out", "circle", "ArmLink/Claw, Nowhere")), "what is wrong is named, the rest works: " + note.replace("\n", " | "))
    s.set_joints({"Reach": 10})
    s.put_everything_back()
    data = json.loads(good)
    data["joints"][0]["start"] = 500
    data["joints"].append(dict(data["joints"][1]))
    note = put(data)
    check("outside the limits" in note and "two joints" in note, note.replace("\n", " | "))
    check(put(good) == "" and len(s.joints) == 4, "repaired file")
    check(all_state() == S["before"], "view as before")


def links():
    s, e, d, src = S["s"], S["s"].engine, S["doc"], S["src"]
    two = d.addObject("App::Link", "Second")
    two.LinkedObject = src.Arm
    two.Placement.Base = V(0, 300, 0)
    d.recompute()
    pump(0.2)
    base = e.place_of("Second/Tool").Base
    s.set_joints({"Shoulder": 90})
    check(not near(e.place_of("Second/Tool").Base, base, 5), "a second link to the same file shows the same pose (known, in the README)")
    s.reset_joints()
    check(near(e.place_of("Second/Tool").Base, base, 1e-9), "and goes back")
    s.set_joints({"Shoulder": 90})
    d.ArmLink.ViewObject.Visibility = False
    pump(0.2)
    s.set_joints({"Shoulder": 60, "Reach": 10})
    check(not e.is_drawn("ArmLink"), "hidden link: sliders do no harm")
    d.ArmLink.ViewObject.Visibility = True
    pump(0.2)
    # the window of the arm itself
    s.set_joints({"Shoulder": 90})
    Gui.setActiveDocument(src.Name)
    v = Gui.getDocument(src.Name).mdiViewsOfType("Gui::View3DInventor")
    if v:
        Gui.getMainWindow().setActiveWindow(v[0])
    pump(0.4)
    check(S["p"].c.session.doc == src and drawn(src) == S["before"][1][1], "in the window of the linked file its parts stand as in the model")
    S["p"].c.session.pick("Tool")
    S["p"].c.session.shift(V(0, 0, 33))
    Gui.setActiveDocument(d.Name)
    Gui.getMainWindow().setActiveWindow(Gui.getDocument(d.Name).mdiViewsOfType("Gui::View3DInventor")[0])
    pump(0.4)
    check(S["p"].c.session is s and abs(e.place_of("ArmLink/Tool").Rotation.Angle) > 0.5, "back in the model the pose is there again")
    S["p"].close()
    pump(0.2)
    check(drawn(src) == S["before"][1][1] and not Gui.getDocument(src.Name).Modified and tree(src) == S["before"][1][0], "panel closed: the linked file is exactly as before, in every window")
    S["p"] = panel.toggle()
    pump(0.2)
    s = S["s"] = S["p"].c.session
    s.set_joints({"Shoulder": 90})
    d.removeObject("ArmLink")
    pump(0.3)
    check(not s.joints and "Not in the model" in s.joint_note and drawn(src) == S["before"][1][1], "link deleted: %s" % s.joint_note)
    d.undo() if d.UndoCount else None
    S["p"].refresh()
    close_docs()
    check(S["p"].c.session is None or S["p"].c.session.doc not in (d, src), "documents closed")


def nested():
    open_arm("Deep", True)
    chain("Joint")
    s, d, src = S["s"], S["doc"], S["src"]
    s.set_joints({"Shoulder": 90})
    App.closeDocument(src.Name)  # the linked file goes first
    pump(0.3)
    s.set_joints({"Shoulder": 20})
    check(True, "closing the linked file first: %s" % s.joint_note)
    App.closeDocument(d.Name)
    pump(0.3)


def stack():
    """Up only: parts inside and on top of each other come free."""
    import Part
    d = App.newDocument("Stack")
    for i, (w, z, h) in enumerate(((60, 0, 40), (50, 5, 4), (40, 9, 10), (30, 12, 5))):
        o = d.addObject("Part::Feature", "B%d" % i)
        o.Shape = Part.makeBox(w, w, h, V(-w / 2, -w / 2, z))
    d.recompute()
    pump(0.3)
    s = S["p"].c.session
    s.set_spread(100, up=True, each=True)
    z = sorted((min(c.z for c in p), max(c.z for c in p)) for p in (s.engine.corners(k) for k in s.everything()))
    check(all(a[1] < b[0] for a, b in zip(z, z[1:])), "Up only, 4 parts in each other: all free, %s" % [(round(a), round(b)) for a, b in z])
    App.closeDocument(d.Name)
    d = App.newDocument("Lid")
    for n, b in (("Screw", Part.makeCylinder(3, 30, V(10, 10, 8))), ("Lid", Part.makeBox(60, 60, 5, V(0, 0, 25))), ("Case", Part.makeBox(60, 60, 25)), ("Board", Part.makeBox(30, 30, 3, V(5, 5, 9)))):
        d.addObject("Part::Feature", n).Shape = b
    d.recompute()
    pump(0.3)
    s = S["p"].c.session
    s.set_spread(100, up=True, each=True)
    order = sorted(s.everything(), key=lambda k: s.engine.centre([k]).z)
    check(order == ["Case", "Board", "Lid", "Screw"], "Up only, the way it comes apart: %s" % order)
    App.closeDocument(d.Name)
    pump(0.2)


def spread():
    d, step = make_model("Apart")
    pump(0.2)
    s = S["s"] = S["p"].c.session
    t0, d0 = tree(d), drawn(d)
    e = s.engine
    everything = [k for k in s.everything() if e.corners(k)]
    at = {k: e.centre([k]) for k in everything}
    mid = e.centre(everything)
    s.set_spread(50, each=True)
    ok = all((e.centre([k]) - mid).Length >= (at[k] - mid).Length - 1e-6 for k in everything)
    moved = [k for k in everything if (e.centre([k]) - at[k]).Length > 1]
    check(ok and len(moved) >= len(everything) - 1, "each part goes away from the middle: %d of %d moved" % (len(moved), len(everything)))
    half = {k: e.centre([k]) - at[k] for k in everything}
    s.set_spread(100, each=True)
    check(all(near(e.centre([k]) - at[k], half[k] * 2, 1e-3) for k in everything), "twice the percentage, twice the way")
    s.set_spread(0)
    check(drawn(d) == d0, "0 % is exactly the start")
    s.set_spread(100)
    a, b = e.centre(["Lug"]) - at["Lug"], e.centre(["Body"]) - at["Body"]
    check(near(a, b) and a.Length > 1, "whole groups stay together")
    s.set_spread(100, up=True, each=True)
    shifts = [e.centre([k]) - at[k] for k in everything]
    check(all(abs(v.x) + abs(v.y) < 1e-3 and v.z > -1e-3 for v in shifts) and max(v.z for v in shifts) > 20, "Up only goes only up: %s" % [round(v.z, 1) for v in shifts])
    s.put_everything_back()
    s.pick("Plate")
    s.shift(V(0, 0, 77))
    s.set_spread(60, each=True)
    s.pick("Lug")
    c = e.centre(["Lug"])
    s.shift(V(3, 4, 5))
    check(near(e.centre(["Lug"]) - c, (3, 4, 5)), "moving by hand while spread")
    s.turn(2, 90)
    check(near(e.centre(["Lug"]) - c, (3, 4, 5), 1e-2), "turning while spread")
    s.layout_file = os.path.join(OUT, "apart.layouts.json")
    s.save_layout("Apart")
    keep = {k: e.centre([k]) for k in everything}
    s.set_spread(0)
    check(near(e.centre(["Plate"]) - at["Plate"], (0, 0, 77)) and near(e.centre(["Lug"]) - at["Lug"], (3, 4, 5), 1e-2), "moves by hand stay when the spread is taken away")
    s.undo()
    check(near(e.centre(["Lug"]), keep["Lug"]), "undo")
    s.put_everything_back()
    s.pick("Plate")
    s.hide()
    s.open_layout("Apart")
    check(all(near(e.centre([k]), keep[k]) for k in everything), "a layout keeps the spread")
    s.put_everything_back()
    s.set_keys(["Plate", "MeshPart", "Lug"])
    s.set_spread(100, each=True, only_selected=True)
    moved = {k for k in everything if (e.centre([k]) - at[k]).Length > 1}
    check(moved == {"Plate", "MeshPart", "Lug"}, "only the selected parts: %s" % moved)
    s.set_keys(["Box"])
    s.set_spread(100, only_selected=True)
    moved = {k for k in everything if (e.centre([k]) - at[k]).Length > 1}
    check(moved == {"InPart", "LinkInPart"}, "one App::Part selected: the parts in it: %s" % moved)
    s.put_everything_back()
    check(tree(d) == t0 and drawn(d) == d0, "model and view as before")


run(flat, undo_and_layouts, with_other_things, recompute, broken, links, nested, stack, spread)
