# SPDX-License-Identifier: LGPL-2.1-or-later
"""Close and open models again and again with the panel open. After every step the panel
must follow the model that is in front, and a real click in its view must pick a part.

Why: a new 3D view can get the memory address of a closed one. If anything here still held
the Python object of the old window, PySide would hand that one out for the new window,
"already deleted", and the panel would stay without a model."""
import gc
import os
import sys

sys.path.insert(0, os.path.join(os.environ["TRYOUT_ADDON"], "tests"))
from helper import *  # noqa: E402,F403
from tryout import control, panel  # noqa: E402
from tryout.mouse import Mouse  # noqa: E402

V = App.Vector
S = {"n": 0, "bad": []}


def small():
    S["n"] += 1
    d = App.newDocument("Small%d" % S["n"])
    for i in range(2):
        o = d.addObject("Part::Box", "B%d" % i)
        o.Placement.Base = V(40 * i, 0, 0)
    d.recompute()
    view().viewTop()
    view().fitAll()
    pump(0.15)
    return d


def follows(d, what):
    """The panel is on d, and clicking works there."""
    p = S["p"]
    s = p.c.session
    ok = s is not None and s.doc == d and p.c.mouse is not None
    if ok:
        click(screen(s.engine.centre(["B1"]) + V(0, 0, 5)))
        ok = s.keys == ["B1"]
    ok = ok and "wrong" not in p.msg.text()
    if not ok:
        S["bad"].append("%s %s: session %s, selected %s, %r" % (what, d.Name, s and s.doc.Name, s and s.keys, p.msg.text()))
    return ok


def nothing(what):
    p = S["p"]
    if p.c.session is not None or control.sessions or p.c._later.isActive() or "wrong" in p.msg.text():
        S["bad"].append("%s: still %s, waiting %s, %r" % (what, list(control.sessions), p.c._later.isActive(), p.msg.text()))


def front(d):
    Gui.getMainWindow().setActiveWindow(Gui.getDocument(d.Name).mdiViewsOfType("Gui::View3DInventor")[0])
    pump(0.1)


def move(s):
    s.pick("B0")
    s.shift(V(0, 0, 10))


def turn(s):
    s.joint_file = os.path.join(OUT, "closing.joints.json")
    if os.path.exists(s.joint_file):
        os.remove(s.joint_file)
    s.write_joint(None, {"name": "Lid", "kind": "turning", "point": [0, 0, 0], "direction": [1, 0, 0], "limits": [0, 90], "start": 0, "parts": ["B0"]})
    s.slide({"Lid": 45})  # the slider is still held


def shut(d):
    App.closeDocument(d.Name)
    pump(0.15)


def verdict(what, rounds):
    check(not S["bad"], "%s, %d rounds%s" % (what, rounds, ": %d bad, first: %s" % (len(S["bad"]), S["bad"][0]) if S["bad"] else ""))
    S["bad"] = []


def one_after_another():
    # no 0.7 s of animation for every "fit all"; only in the test's own settings
    App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseNavigationAnimations", False)
    S["p"] = panel.toggle()
    pump(0.3)
    for i in range(12):
        d = small()
        if follows(d, "opened"):
            (move, turn)[i % 2](S["p"].c.session)
        shut(d)
        nothing("closed the last one")
    verdict("close the only model with a part moved or a joint turned, open the next", 12)


def two_open():
    for i in range(10):
        a, b = small(), small()
        follows(b, "second of two")
        if i % 2:  # close the one in front
            shut(b)
            follows(a, "left after closing the one in front")
            shut(a)
        else:  # close the one behind, by way of its own window
            front(a)
            follows(a, "brought to the front")
            front(b)
            shut(a)
            follows(b, "in front while the other was closed")
            shut(b)
        nothing("both closed")
    verdict("close one of two models, then the other", 10)


def windows():
    d = small()
    for i in range(8):
        Gui.runCommand("Std_ViewCreate")
        pump(0.15)
        follows(d, "second window")
        s = S["p"].c.session
        s.put_everything_back()
        if i % 2:  # in the middle of a drag
            q = screen(s.engine.centre(["B1"]) + V(0, 0, 5))
            drag(q, (q[0] + 60, q[1] + 40), release=False)
        Gui.runCommand("Std_CloseActiveWindow")
        pump(0.15)
        button(1, 0)
        pump(0.05)
        follows(d, "after closing one of two windows")
    verdict("open and close a second window of one model", 8)
    shut(d)


def let_go():
    d = small()
    gc.collect()
    n = [x for x in gc.get_objects() if isinstance(x, Mouse)]
    check(len(n) == 1, "no mouse handler of a closed window is kept: %d alive" % len(n))
    del n
    c = S["p"].c
    S["p"].close()
    shut(d)
    check(not c._later.isActive() and c.mouse is None, "panel closed: nothing waits any more")
    shut(small())
    check(c.session is None and not control.sessions and not c._later.isActive(), "and it does not react to other models")


run(one_after_another, two_open, windows, let_go)
