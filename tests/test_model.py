# SPDX-License-Identifier: LGPL-2.1-or-later
"""The model must not change; undo, layouts, closing, errors. Calls the tool directly."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import control, layouts, panel, parts  # noqa: E402

V = App.Vector
near = lambda a, b, tol=1e-3: (V(*a) - V(*b)).Length < tol
S = {}


def start():
    S["doc"], S["step"] = make_model()
    d = S["doc"]
    S["file"] = os.path.join(OUT, "try test.FCStd")
    d.saveAs(S["file"])
    Gui.getDocument(d.Name).Modified = False
    S["tree"], S["drawn"] = tree(d), drawn(d)
    S["p"] = panel.toggle()
    pump(0.3)
    S["s"] = S["p"].c.session
    check(S["s"] is not None and S["s"].doc == d, "panel opens on the active document")


def everything_moves():
    d, s = S["doc"], S["s"]
    kinds = {"Plate": "plain part", "Lug": "App::Link with expression", "ArrayShown": "link array", "ArrayShown#1": "App::LinkElement",
             "ArrayPlain#2": "piece of a plain array", "Box": "App::Part", "InPart": "part in a turned App::Part", "LinkInPart": "link in a group in an App::Part",
             "Body": "PartDesign body", "MeshPart": "mesh", S["step"]: "imported STEP"}
    for k, word in kinds.items():
        s.pick(k)
        a = s.engine.centre(s.keys)
        s.shift(V(7, -3, 200))
        b = s.engine.centre(s.keys)
        check(near(b - a, (7, -3, 200)), "%s moves: %s" % (word, b - a))
        check(near(s.offset()[0], (7, -3, 200)), "%s: distance from the start" % word)
        s.turn(2, 30)
        check(abs(s.offset()[1] - 30) < 1e-3 and near(s.engine.centre(s.keys), b, 0.5), "%s turns about its middle" % word)
        s.undo()
        # does FreeCAD's picking follow?
        view().fitAll()
        pump(0.05)
        top = s.engine.centre(s.keys) + V(0, 0, max(c.z for c in s.engine.corners(k)) - b.z)
        if k in ("Plate", "ArrayShown", "Box") or "Lug" in k or "#" in k or k == "LinkInPart":
            top = max(s.engine.corners(k), key=lambda c: c.dot(V(1, -1, 1)))  # the corner towards the viewer
            top = top + (b - top) * 0.02
        i = S["p"].c.mouse.info(S["p"].c.mouse.on_screen(top))
        hit = S["p"].c.mouse.key_at(i)
        check(hit == k or (hit and k in ("ArrayShown", "Box")), "%s: picking finds it at the new place (%s)" % (word, hit))
        s.undo()
        check(drawn(d) == S["drawn"], "%s: undo puts the view back exactly" % word)
    check(tree(d) == S["tree"], "placements, visibility and expressions unchanged")
    check(not Gui.getDocument(d.Name).Modified, "document not modified")


def groups():
    s = S["s"]
    lv = parts.levels(S["doc"], "Lug")
    check([x[0] for x in lv] == ["Lug", "Deep", "Outer"] and set(lv[2][1]) == {"Lug", "Body", "MeshPart"}, "groups in groups: %s" % lv)
    s.pick("Lug", 2)
    before = {k: s.engine.centre([k]) for k in s.keys}
    s.shift(V(0, 0, 50))
    check(all(near(s.engine.centre([k]) - c, (0, 0, 50)) for k, c in before.items()), "whole group moves together")
    s.turn(0, 90)
    check(not near(s.engine.centre(["Lug"]) - before["Lug"], (0, 0, 50)), "group turns as one")
    s.put_back()
    check(drawn(S["doc"]) == S["drawn"], "Put this back works for a group")
    s.pick("LinkInPart", 9)
    check(s.keys == ["Box"], "biggest group is the App::Part")
    s.pick("Box")
    s.shift(V(10, 0, 0))
    s.pick("InPart")
    s.shift(V(0, 0, 5))
    check(near(s.offset()[0], (10, 0, 5)), "part moved inside a moved App::Part: %s" % s.offset()[0])
    s.put_everything_back()
    check(drawn(S["doc"]) == S["drawn"], "Put everything back")
    s.pick("Plate")
    s.set_offset(0, 12.5)
    s.set_offset(2, -4)
    check(near(s.offset()[0], (12.5, 0, -4)), "exact distances")
    s.put_everything_back()


def showing():
    s, d = S["s"], S["doc"]
    s.pick("Plate")
    s.hide()
    check(not s.engine.is_drawn("Plate") and d.Plate.ViewObject.Visibility, "hidden in the view, Visibility still true")
    s.show_all()
    s.pick("ArrayShown#1")
    s.show_only()
    seen = [k for k in s.everything() if s.engine.is_drawn(k)]
    check(seen == ["ArrayShown"] and s.engine.is_drawn("ArrayShown#1") and not s.engine.is_drawn("ArrayShown#0"), "show only one piece: %s" % seen)
    s.undo()
    s.pick("LinkInPart")
    s.show_only()
    seen = [k for k in s.everything() if s.engine.is_drawn(k)]
    check(seen == ["LinkInPart"], "show only a part inside an App::Part: %s" % seen)
    s.show_all()
    check(drawn(d) == S["drawn"], "Show all")
    s.pick("Lug", 1)
    s.toggle_clear()
    check(s.state.clear == {"Lug", "Body"}, "see-through on")
    s.toggle_clear()
    check(drawn(d) == S["drawn"], "see-through off leaves nothing behind")
    check(not Gui.getDocument(d.Name).Modified and tree(d) == S["tree"], "still not modified")


def saving():
    s, d = S["s"], S["doc"]
    s.pick("Lug")
    s.shift(V(0, 0, 99))
    s.pick("Plate")
    s.hide()
    s.pick("Body")
    s.toggle_clear()
    copy = os.path.join(OUT, "copy.FCStd")
    d.saveCopy(copy)
    d.save()
    check(s.engine.is_drawn("Lug") and not s.engine.is_drawn("Plate"), "try-out still shown after saving")
    e = App.openDocument(copy)
    pump(0.3)
    a, b = tree(e), S["tree"]
    check(a == b, "saved copy, opened again: same placements, visibility, expressions")
    check(S["p"].c.session.doc == e, "panel follows to the second document")
    S["p"].c.session.pick("Plate")
    S["p"].c.session.shift(V(5, 0, 0))
    check("Plate" not in s.state.moves, "second document has its own state")
    App.closeDocument(e.Name)
    pump(0.3)
    check(S["p"].c.session is s, "back to the first document after closing the second")
    check(near(d.Lug.Placement.Base, (0, 60, 40)), "Placement of the moved link untouched")


def recompute():
    s, d = S["s"], S["doc"]
    d.Params.set("A1", "50")
    d.recompute()
    pump(0.2)
    check(near(s.engine.centre(["Lug"]), (10, 70, 50 + 4 + 99)), "model changed while moved: the move stays on top: %s" % s.engine.centre(["Lug"]))
    d.Plate.ViewObject.Visibility = False
    d.Plate.ViewObject.Visibility = True
    pump(0.1)
    check(s.engine.is_drawn("Plate"), "FreeCAD's own show wins over Hide")
    s.put_everything_back()
    check(near(s.engine.centre(["Lug"]), (10, 70, 54)), "put back goes to the new model position")
    d.Params.set("A1", "40")
    d.recompute()
    pump(0.2)
    check(drawn(d) == S["drawn"], "view as at the start")
    Gui.getDocument(d.Name).Modified = False


def layout_files():
    s, d = S["s"], S["doc"]
    s.pick("InPart")
    s.shift(V(1, 2, 3))
    s.turn(1, 33)
    s.pick("ArrayPlain#1")
    s.shift(V(0, 0, 30))
    s.pick("Plate")
    s.hide()
    s.pick("Body")
    s.toggle_clear()
    want, centres = drawn(d), [s.engine.centre([k]) for k in ("InPart", "ArrayPlain#1")]
    s.save_layout("One")
    f = os.path.join(OUT, "try test.layouts.json")
    check(os.path.exists(f), "layout file next to the model")
    s.put_everything_back()
    check(s.open_layout("One") == [], "layout opens")
    check(all(near(a, s.engine.centre([k])) for a, k in zip(centres, ("InPart", "ArrayPlain#1"))), "layout: same places")
    check({k: v[1:] for k, v in drawn(d).items()} == {k: v[1:] for k, v in want.items()}, "layout: same hidden and see-through")
    s.rename_layout("One", "Two")
    check(s.layout_names() == ["Two"], "rename")
    data = json.load(open(f))
    data["layouts"][0]["parts"] += [{"part": "Gone", "label": "Old bracket", "move": [1, 2, 3]}, {"part": "Plate", "label": "Plate", "move": "x"}]
    data["joints"] = {"later": 1}
    json.dump(data, open(f, "w"))
    check(s.open_layout("Two") == ["Old bracket", "Plate"], "missing and broken entries are named")
    s.save_layout("Three")
    check(json.load(open(f))["joints"] == {"later": 1}, "unknown entries in the file are kept")
    s.delete_layout("Two")
    check(s.layout_names() == ["Three"], "delete")
    open(f, "w").write("{broken")
    S["p"].c.do(s.save_layout, "Four")
    check(open(f).read() == "{broken" and "Cannot read" in S["p"].msg.text(), "a broken file is not overwritten: " + S["p"].msg.text())
    os.remove(f)
    s.put_everything_back()
    n = App.newDocument("Unsaved")
    pump(0.2)
    S["p"].c.do(S["p"].c.session.save_layout, "x")
    check("Save the model first" in S["p"].msg.text(), "unsaved model: " + S["p"].msg.text())
    App.closeDocument(n.Name)
    pump(0.2)


def deleting_and_errors():
    s, d, p = S["s"], S["doc"], S["p"]
    s.pick("MeshPart")
    s.shift(V(0, 0, 10))
    s.pick("Plate")
    s.shift(V(0, 0, 10))
    d.removeObject("MeshPart")
    pump(0.2)
    s.undo()
    s.undo()
    s.redo()
    s.redo()
    check("Plate" in s.state.moves, "undo and redo after a part was deleted")
    old = s.engine.set_move
    s.engine.set_move = lambda *a: 1 / 0
    p.c.do(s.shift, V(1, 0, 0))
    s.engine.set_move = old
    check(s.state.moves == {} and "went wrong" in p.msg.text(), "error inside the tool: view put back, user told")
    s.undo()
    check("Plate" in s.state.moves, "Undo brings the try-out back after an error")
    d.Plate.ViewObject.Document.setEdit(d.Plate, 1)
    pump(0.3)
    check(near(s.engine.centre(["Plate"]), (60, 15, 3)), "while FreeCAD edits the part it is at its true place")
    Gui.activeDocument().resetEdit()
    pump(0.3)
    check(near(s.engine.centre(["Plate"]), (60, 15, 13)), "and moved again afterwards")


def closing():
    s, d = S["s"], S["doc"]
    want = {k: v for k, v in S["drawn"].items() if k != "MeshPart"}
    S["p"].close()
    pump(0.3)
    check(drawn(d) == want, "closing the panel puts the view back")
    check(panel.current is None and control.sessions[d.Name] is s, "panel gone, undo kept")
    S["p"] = panel.toggle()
    pump(0.2)
    S["p"].c.do(s.undo)
    check("Plate" in s.state.moves, "Undo after opening the panel again")
    App.closeDocument(d.Name)
    pump(0.5)
    check(S["p"].c.session is None and not control.sessions, "document closed with the panel open and parts moved")
    e, _ = make_model("Second")
    pump(0.3)
    check(S["p"].c.session and S["p"].c.session.doc == e, "panel takes the next document")
    S["p"].c.session.pick("Plate")
    S["p"].c.session.shift(V(0, 0, 10))
    S["p"].close()
    App.closeDocument(e.Name)
    pump(0.3)


def button_everywhere():
    for wb in ("PartWorkbench", "PartDesignWorkbench", "DraftWorkbench"):
        Gui.activateWorkbench(wb)
        pump(0.3)
        mw = Gui.getMainWindow()
        tools = [a.text() for tb in mw.findChildren(QtWidgets.QToolBar) for a in tb.actions()]
        menus = [a.text() for m in mw.menuBar().actions() if m.menu() for a in m.menu().actions()]
        check(any("Try out" in t for t in tools) and any("Try out" in t for t in menus), "button and menu entry in " + wb)


run(start, everything_moves, groups, showing, saving, recompute, layout_files, deleting_and_errors, closing, button_everywhere)
