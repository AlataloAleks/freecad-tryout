# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints and Spread apart with real mouse and key events: sliders, New joint, change, delete."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import panel, parts  # noqa: E402

V = App.Vector
near = lambda a, b, tol=0.01: (V(*a) - V(*b)).Length < tol
S = {}


def show(w):
    S["p"].widget().ensureWidgetVisible(w)
    pump(0.15)
    return middle(w)


def push(text):
    click(show(S["p"].b[text]))


def slide(slider, share, release=True, steps=12):
    """Take the handle of a slider and drag it to a share of its length."""
    show(slider)
    o = QtWidgets.QStyleOptionSlider()
    slider.initStyleOption(o)
    h = slider.style().subControlRect(QtWidgets.QStyle.CC_Slider, o, QtWidgets.QStyle.SC_SliderHandle, slider)
    g = slider.mapToGlobal(QtCore.QPoint(0, 0))
    y = g.y() + h.center().y()
    drag((g.x() + h.center().x(), y), (g.x() + slider.width() * share, y), steps=steps, release=release)


def type_in(field, text):
    click(show(field), 1)
    field.selectAll()
    for ch in text:
        key({"-": "minus", ".": "period", " ": "space"}.get(ch, ch))
    key("Return")
    pump(0.15)


def start():
    S["doc"], S["src"] = make_arm()
    Gui.activateWorkbench("PartWorkbench")
    pump(0.3)
    S["before"] = [(tree(d), drawn(d)) for d in (S["doc"], S["src"])]
    S["p"] = panel.toggle()
    pump(0.4)
    S["s"] = S["p"].c.session
    view().viewIsometric()
    view().fitAll()
    pump(0.3)
    texts = [x.text() for x in S["p"].findChildren(QtWidgets.QLabel)]
    check(any("Try out %s" % panel.version() in t and panel.version() for t in texts), "version in the panel: " + panel.version())


def sliders():
    s, box = S["s"], S["p"].joint_box
    n = s.at
    slider, number = box.rows["Shoulder"]
    slide(slider, 0.8)
    v = s.joint_value("Shoulder")
    check(60 < v < 115 and s.at == n + 1, "slider dragged to %.1f, one undo step" % v)
    check(abs(number.value() - v) < 0.06, "the number follows")
    type_in(number, "42.5")
    check(abs(s.joint_value("Shoulder") - 42.5) < 1e-6, "typed: %.2f" % s.joint_value("Shoulder"))
    push("Undo")
    check(abs(s.joint_value("Shoulder") - v) < 1e-6, "Undo")
    push("Reset joints")
    check(not s.state.joints and [(tree(d), drawn(d)) for d in (S["doc"], S["src"])] == S["before"], "Reset joints")
    slider.setFocus()
    n = s.at
    for i in range(5):
        key("Right")
        pump(0.03)
    pump(0.6)
    check(abs(s.joint_value("Shoulder") - 15) < 1e-6 and s.at == n + 1, "five times the arrow key: %.1f, one undo step" % s.joint_value("Shoulder"))
    click(show(box.folds["Tool"]))
    check(not box.rows["Reach"][0].isVisible(), "a group folds")
    click(show(box.folds["Tool"]))
    push("Put everything back")
    slide(slider, 0.7, release=False)
    t, k = time.time(), 0
    while time.time() - t < 1:
        slider.setValue(slider.value() + (1 if k % 2 else -1) * 30)
        view().graphicsView().viewport().repaint()
        k += 1
    log("SPEED %.1f ms for a step of a slider with drawing" % (1000.0 / k))
    button(1, 0)
    pump(0.2)
    push("Put everything back")


def by_hand():
    """Dragging the arm in the view while a joint is turned."""
    s, m = S["s"], S["p"].c.mouse
    s.set_joints({"Shoulder": 80})
    S["p"].c.changed()
    pump(0.2)
    e = s.engine
    q = e.place_of("ArmLink/Upper").multVec(V(50, -5, 0))
    a = e.place_of("ArmLink/Tool").Base
    p = screen(q)
    check(m.key_at(m.part_info(m.on_screen(q))) == "ArmLink", "the turned arm is picked where it is drawn")
    drag(p, (p[0] + 80, p[1] - 30))
    b = e.place_of("ArmLink/Tool").Base
    check(s.keys == ["ArmLink"] and (b - a).Length > 10, "dragged %.0f mm with its pose" % (b - a).Length)
    push("Put this back")
    check([(tree(d), drawn(d)) for d in (S["doc"], S["src"])] == S["before"], "Put this back")


def new_joint():
    """All with the mouse, on parts inside the linked file, without the joints file."""
    s, p = S["s"], S["p"]
    path = s._joint_file()
    os.rename(path, path + ".away")
    p.c.view_changed()
    pump(0.3)
    box = p.joint_box
    check(not s.joints and not box.head.isVisible() and box.new.isVisible(), "no joints: no Joints section, only New joint")
    e = s.engine
    spot = {"Upper": V(50, -5, 6), "Lower": V(40, 7, 6), "Tool": V(0, 20, -40)}
    at = lambda n: screen(e.place_of("ArmLink/" + n).multVec(spot[n]))
    view().viewFront()
    view().fitAll()
    pump(0.4)
    push("New joint …")
    pump(0.2)
    f = p.c.making.form
    check(f.isVisible() and p.c.making.step == "parts", "New joint asks for the parts: " + p.msg.text())
    for n in ("Lower", "Tool", "Upper", "Upper"):
        click(at(n))
    check(set(p.c.making.keys) == {"ArmLink/Lower", "ArmLink/Tool"}, "parts inside the linked file clicked, one taken out again: %s" % p.c.making.keys)
    picture("new_joint_parts.png")
    push("joint Axis")
    hole = e.place_of("ArmLink/Upper").multVec(V(100, -5, 0))
    mouse_to(*screen(hole))
    pump(0.3)
    check(p.c.overlay.marks.getNumChildren() > 0, "the axis shows under the mouse")
    click(screen(hole))
    want = e.place_of("ArmLink/Upper").multVec(V(100, 0, 0))
    d = p.c.making.direction
    check(p.c.making.point is not None and d is not None and (p.c.making.point - want).cross(d).Length < 1e-4 and near(V(d).cross(V(0, 1, 0)), (0, 0, V(d).cross(V(0, 1, 0)).z)), "hole clicked: axis through %s along %s" % (p.c.making.point, d))
    picture("new_joint_axis.png")
    f.name.selectAll()
    click(show(f.name))
    f.name.selectAll()
    for ch in "bend":
        key(ch)
    f.low.setValue(-45)
    type_in(f.high, "60")
    push("joint Save joint")
    pump(0.3)
    check(list(s.joints) == ["bend"] and (s.joints["bend"].low, s.joints["bend"].high) == (-45, 60) and p.c.making is None, "saved: %s %s" % (json.load(open(path))["joints"], p.msg.text()))
    a = e.place_of("ArmLink/Tool").Base
    slide(box.rows["bend"][0], 0.9)
    b = e.place_of("ArmLink/Tool").Base
    check(abs((b - want).Length - (a - want).Length) < 1e-3 and (b - a).Length > 30, "the new slider turns both parts about that hole: %.1f mm" % (b - a).Length)
    push("Reset joints")
    # the second one carries the first: a part of the model itself and the bar; a straight edge as axis
    push("New joint …")
    click(at("Upper"))
    push("joint Axis")
    edge = e.place_of("ArmLink/Upper").multVec(V(50, -5, 12))
    click(screen(edge))
    d = p.c.making.direction
    check(d is not None and near(V(d).cross(e.place_of("ArmLink").Rotation.multVec(V(1, 0, 0))), (0, 0, 0), 1e-6), "straight edge clicked: along %s" % d)
    click(show(p.b["joint Sliding"]))
    p.c.making.form.name.setText("Slide")
    p.c.making.form.group.setCurrentText("Arm")
    push("joint Save joint")
    pump(0.2)
    check(list(s.joints) == ["bend", "Slide"] and s.joints["Slide"].kind == "sliding", "a sliding joint: " + p.msg.text())
    # change the first: carried by the second
    p.c.start_making("bend")
    pump(0.2)
    fm = p.c.making.form
    fm.parent.setCurrentIndex(fm.parent.findData("Slide"))
    fm.name.setText("Elbow")
    push("joint Save joint")
    pump(0.2)
    check(s.joints["Elbow"].parent == "Slide", "changed: name and what carries it " + p.msg.text())
    a = e.place_of("ArmLink/Tool").Base
    s.set_joints({"Slide": 30})
    check(abs((e.place_of("ArmLink/Tool").Base - a).Length - 30) < 1e-3, "carried along")
    s.reset_joints()
    p.c.changed()
    # the menu and the question before deleting
    click(show(p.b["more Slide"]))
    pump(0.2)
    m = QtWidgets.QApplication.activePopupWidget()
    check(m is not None and [x.text() for x in m.actions()] == ["Change …", "Delete …"], "menu of a joint")
    QtCore.QTimer.singleShot(400, lambda: key("Escape"))
    m.close()
    p.joint_box.delete("Slide")
    check("Slide" in s.joints, "Escape in the question keeps the joint")
    s.delete_joint("Slide")
    p.c.changed()
    check(list(s.joints) == ["Elbow"] and s.joints["Elbow"].parent is None, "deleted")
    # breaking off
    push("New joint …")
    push("joint Cancel")
    check(p.c.making is None and list(s.joints) == ["Elbow"] and box.new.isVisible() and box.rows["Elbow"][0].isVisible(), "Cancel: the sliders are back")
    # wrong: no parts
    push("New joint …")
    push("joint Save joint")
    check(p.c.making is not None and "first" in p.msg.text(), "told what is missing: " + p.msg.text())
    p.c.view.getViewer() if hasattr(p.c.view, "getViewer") else None
    push("joint Cancel")
    os.replace(path + ".away", path)
    p.c.view_changed()
    pump(0.3)
    check(len(s.joints) == 4, "the first joints are back")
    check([(tree(d), drawn(d)) for d in (S["doc"], S["src"])] == S["before"], "models and views as before")
    view().viewIsometric()
    view().fitAll()


def spread():
    s, box = S["s"], S["p"].spread_box
    n = s.at
    slide(box.slider, 0.6)
    check(s.state.spread and 40 < s.state.spread.percent < 80 and s.at == n + 1, "Spread apart dragged: %s, one undo step" % (s.state.spread,))
    push("spread Up only")
    push("spread Each part")
    check(s.state.spread.up and s.state.spread.each, "Up only, Each part")
    push("Undo")
    check(s.state.spread.up and not s.state.spread.each and not box.by.checkedId(), "Undo also puts the buttons back")
    tick = lambda: click((show(box.only)[0] - box.only.width() // 2 + 10, show(box.only)[1]))
    tick()
    check("Select" in S["p"].msg.text(), "asks for a selection: " + S["p"].msg.text())
    if box.only.isChecked():
        tick()
    push("Put everything back")
    check([(tree(d), drawn(d)) for d in (S["doc"], S["src"])] == S["before"], "models and views as before")


def closing():
    s, c = S["s"], S["p"].c
    from tryout import control
    real, control.Mouse = control.Mouse, lambda *a: (_ for _ in ()).throw(RuntimeError("Internal C++ object (QGraphicsView) already deleted."))
    c.detach()
    c.guard(c.attach)
    check(c.session is None and "wrong" not in S["p"].msg.text(), "a view whose window is gone counts as no view: %r" % S["p"].msg.text())
    control.Mouse = real
    c.guard(c.attach)
    check(c.session is s, "and the next view is taken")
    s.set_joints({"Shoulder": 80})
    s.set_spread(50)
    S["p"].c.start_making()
    App.closeDocument(S["doc"].Name)
    pump(0.4)
    check("wrong" not in S["p"].msg.text(), "model closed while a joint is being made: %r" % S["p"].msg.text())
    check(drawn(S["src"]) == S["before"][1][1], "the linked file is as before")
    App.closeDocument(S["src"].Name)
    pump(0.4)
    check("wrong" not in S["p"].msg.text() and S["p"].c.session is None, "all closed: %r" % S["p"].msg.text())


run(start, sliders, by_hand, new_joint, spread, closing)
