# SPDX-License-Identifier: LGPL-2.1-or-later
"""Left mouse button on a part. Everything else goes to FreeCAD untouched, so
turning, shifting and zooming the view work in every navigation style."""
import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from . import holes, lens, parts
from .overlay import AXES

E = QtCore.QEvent
CLICK = 4       # pixels the mouse may shake during a click
GRAB = 9        # pixels around an arrow
TURN_STEP = 15  # degrees when snapping is on
# styles that turn the view with the plain left button: leave empty space to them
LEFT_TURNS = ("Inventor", "Gesture", "OpenSCAD")


class Mouse(QtCore.QObject):
    def __init__(self, control, view):
        super().__init__()
        self.c = control
        self.view = view
        self.gv = view.graphicsView()
        self.vp = self.gv.viewport()
        self.off = False    # True: the view is gone or belongs to somebody else
        self.vp.destroyed.connect(self._window_gone)
        self.vp.setMouseTracking(True)
        self.vp.installEventFilter(self)
        self.gv.installEventFilter(self)
        self.press = None   # (kind, start pixel, data)
        self.dragging = False
        self.eat = False    # broken off with Escape: the button is still down
        self.band = None
        self.hover = QtCore.QTimer(singleShot=True, interval=30)
        self.hover.timeout.connect(self.c.guarded(self._hover_hole))
        self.at = None

    def remove(self):
        """Let go of the view without touching its window: it may be closed already, and
        calling a closed window can crash FreeCAD. Qt forgets a filter that is deleted.
        No Python object of the window may stay: PySide would hand it out again, as
        "already deleted", for a new window at the same place in memory."""
        self.off = True
        self.hover.stop()
        self.hover.timeout.disconnect()
        self._end_band()
        self.press, self.dragging = None, False
        self.gv = self.vp = self.view = None
        self.hover = None
        QtCore.QTimer.singleShot(0, lambda me=self: None)  # freed after this event, not during it

    def _window_gone(self, *_):
        """The window is being closed: from here on nothing may use it."""
        self.off = True
        if self.hover:
            self.hover.stop()
        self.band = self.gv = self.vp = None
        self.press, self.dragging = None, False

    # --------------------------------------------------------------------- helpers
    def pixel(self, ev):
        """Pixels as FreeCAD counts them: real ones, from the lower left corner."""
        p, r = ev.position(), self.vp.devicePixelRatioF()
        return int(round(p.x() * r)), int(round((self.vp.height() - 1 - p.y()) * r))

    def on_screen(self, v):
        return lens.to_pixel(self.view, v)

    def info(self, px):
        return self.view.getObjectInfo((int(px[0]), int(px[1])))

    def part_info(self, px):
        """What is really under the mouse. FreeCAD also takes an edge a few pixels away,
        which can belong to the neighbour, so the first face that is hit comes first."""
        first = self.info(px)
        if first and str(first.get("Component", "")).startswith(("Edge", "Vertex")):
            for i in self.view.getObjectsInfo((int(px[0]), int(px[1]))) or ():
                if not str(i.get("Component", "")).startswith(("Edge", "Vertex")):
                    return i
        return first

    def hole_at(self, px):
        """The hole under the mouse, also when the click goes through its open middle."""
        engine, r = self.c.session.engine, self.vp.devicePixelRatioF()
        around = [(0, 0)] + [(d * r * math.cos(a), d * r * math.sin(a)) for d in (8, 16) for a in (0.4, 1.97, 3.54, 5.11)]
        for dx, dy in around:
            for i in self.view.getObjectsInfo((int(px[0] + dx), int(px[1] + dy))) or ():
                h = holes.under(engine, i)
                if h:
                    if not dx:
                        return h
                    c = self.on_screen(h.centre)  # found beside the mouse: is the mouse in it?
                    size = h.radius / (lens.mm_for_pixels(self.view, h.centre, 1) or 1)
                    if math.hypot(c[0] - px[0], c[1] - px[1]) < size + 3 * r:
                        return h
                if str(i.get("Component", "")).startswith("Face"):
                    break  # a face hides what is behind it
        return None

    def key_at(self, info, deep=False):
        if not info or info.get("Document") is None:
            return None
        doc = self.c.session.doc
        top = info.get("ParentObject") or App.getDocument(info["Document"]).getObject(info["Object"])
        if top is None or top.Document.Name != doc.Name:
            return None
        return (parts.deep_key if deep else parts.key_of)(top, info.get("SubName") or "")

    def handle_at(self, px):
        o = self.c.overlay
        if o is None or o.centre is None or not self.c.drag_on:
            return None
        best, dist = None, GRAB * self.vp.devicePixelRatioF()
        for h, pts in o.handle_points().items():
            q = [self.on_screen(p) for p in pts]
            for a, b in zip(q, q[1:]):
                d = _to_segment(px, a, b)
                if d < dist:
                    best, dist = h, d
        return best

    def on_cube(self, ev):
        """FreeCAD's navigation cube keeps its corner."""
        g = App.ParamGet("User parameter:BaseApp/Preferences/View")
        if not g.GetBool("ShowNaviCube", True):
            return False
        n = App.ParamGet("User parameter:BaseApp/Preferences/NaviCube")
        size = n.GetInt("CubeSize", 132) * 1.25
        x, y = ev.position().x(), ev.position().y()
        corner = n.GetInt("CornerNaviCube", 1)  # 0 top left, 1 top right, 2 bottom left, 3 bottom right
        return (x > self.vp.width() - size if corner in (1, 3) else x < size) and \
            (y > self.vp.height() - size if corner in (2, 3) else y < size)

    def on_plane(self, px, point):
        """Where the mouse ray meets the plane through point that faces the viewer."""
        a, d = lens.ray(self.view, px)
        n = self.view.getViewDirection()
        return a + d * ((point - a).dot(n) / d.dot(n))

    # ---------------------------------------------------------------------- events
    def eventFilter(self, obj, ev):
        t = ev.type()
        if self.off or t not in _WANTED or self.c.closed:
            return False
        return bool(self.c.guard(self._event, t, ev, obj))

    def _event(self, t, ev, obj):
        if t == E.KeyPress:
            making = self.c.making and self.c.making.step
            if ev.key() == QtCore.Qt.Key_Escape and (self.press or self.c.hole_step or making):
                self.cancel()
                self.c.stop_holes()
                if making:
                    self.c.making.set_step(None)
                return True
            return False
        if obj is not self.vp or self.c.busy():
            return False
        if t == E.MouseMove:
            return self._move(ev)
        if ev.button() != QtCore.Qt.LeftButton:
            return False
        if t in (E.MouseButtonPress, E.MouseButtonDblClick):
            return self._press(ev)
        return self._release(ev)

    def _press(self, ev):
        self.press, self.dragging, self.eat = None, False, False
        mod, others = ev.modifiers(), ev.buttons() & ~QtCore.Qt.LeftButton
        ctrl, shift = mod == QtCore.Qt.ControlModifier, mod == QtCore.Qt.ShiftModifier
        making = self.c.making
        if others or not (self.c.drag_on or self.c.hole_step or making) or (mod and not ctrl and not shift):
            return False
        px = self.pixel(ev)
        if self.on_cube(ev):
            return False
        if making:
            if not making.step or self.info(px) is None:
                return False
            self.press = ("make", px, None)
            return True
        if self.c.hole_step:
            hole = self.hole_at(px)
            if hole is None and self.info(px) is None:
                return False
            self.press = ("hole", px, hole)
            return True
        handle = None if shift or ctrl else self.handle_at(px)
        if handle:
            self.press = (handle[0], px, handle[1])
            return True
        info = None if shift else self.part_info(px)
        key = self.key_at(info)
        if key is None:
            if not shift and any(w in self.view.getNavigationType() for w in LEFT_TURNS):
                return False
            self.press = ("band", px, (ev.position().toPoint(), ctrl))
            return True
        self.press = ("part", px, (key, ctrl, App.Vector(info["x"], info["y"], info["z"])))
        return True

    def _move(self, ev):
        px = self.pixel(ev)
        self.at = px
        if self.eat:
            return True
        if self.press is None:
            if (self.c.hole_step or self.c.making) and not ev.buttons():
                if not self.hover.isActive():
                    self.hover.start()
            elif not ev.buttons() and self.c.overlay:
                self.c.overlay.heat(self.handle_at(px))
            return False
        kind, start, data = self.press
        if not self.dragging:
            if math.hypot(px[0] - start[0], px[1] - start[1]) < CLICK * self.vp.devicePixelRatioF() or kind in ("hole", "make"):
                return True
            self._start(kind, start, data)
        if kind == "band":
            self.band.setGeometry(QtCore.QRect(data[0], ev.position().toPoint()).normalized())
        else:
            self.world = self._world(kind, px, data)
            self.c.dragged(self.world, snapped=self.c.snap > 0 and kind != "turn")
        return True

    def _start(self, kind, start, data):
        self.dragging = True
        s = self.c.session
        if kind == "band":
            self.band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, self.vp)
            self.band.show()
            return
        Gui.Selection.clearPreselection()
        if kind == "part" and not set(s.units(data[0], self.c.level)[1]) & set(s.keys):
            self.c.pick(data[0], add=data[1])
        self.offset0 = s.offset()[0]
        self.centre0 = self.c.overlay.centre or s.engine.centre(s.keys)
        s.begin_move()
        self.world = None

    def _world(self, kind, px, data):
        """World placement for the mouse position, counted from the start of the drag."""
        start, c = self.press[1], self.centre0
        if kind == "turn":
            q = self.on_screen(c)
            a = math.degrees(math.atan2(px[1] - q[1], px[0] - q[0]) - math.atan2(start[1] - q[1], start[0] - q[0]))
            if AXES[data].dot(self.view.getViewDirection()) > 0:
                a = -a  # looking along the axis from behind
            step = TURN_STEP if self.c.snap else 1
            a = round(((a + 180) % 360 - 180) / step) * step
            return App.Placement(App.Vector(), App.Rotation(AXES[data], a), c)
        if kind == "move":
            axis = AXES[data]
            d = axis * (self._on_axis(px, c, axis) - self._on_axis(start, c, axis))
        else:
            d = self.on_plane(px, data[2]) - self.on_plane(start, data[2])
        if self.c.snap:
            g, o = self.c.snap, self.offset0
            v = [round((o[i] + d[i]) / g) * g - o[i] for i in range(3)]
            d = App.Vector(*[v[i] if kind == "part" or i == data else 0 for i in range(3)])
        return App.Placement(d, App.Rotation())

    def _on_axis(self, px, c, axis):
        """Distance along an axis through c, nearest to the mouse ray."""
        a, u = lens.ray(self.view, px)
        w, k = c - a, axis.dot(u)
        n = 1 - k * k
        return 0.0 if n < 1e-4 else (k * u.dot(w) - axis.dot(w)) / n

    def _release(self, ev):
        if self.press is None:
            eat, self.eat = self.eat, False
            return eat
        (kind, start, data), was_drag = self.press, self.dragging
        self.press, self.dragging = None, False
        if kind == "hole":
            self.c.hole_clicked(data)
        elif kind == "make":
            if self.c.making:
                self.c.making.clicked(start)
        elif kind == "band":
            if was_drag:
                self._end_band()
                self.c.pick_many(self._inside(start, self.pixel(ev)), add=data[1])
            else:
                self.c.pick(None, add=data[1])
        elif was_drag:
            self.c.session.end_move(self.world)
            self.c.changed()
        elif kind == "part":
            self.c.pick(data[0], add=data[1])
        return True

    def cancel(self):
        """Escape: the part goes back to where the drag began."""
        kind = self.press and self.press[0]
        self.eat = bool(self.press)
        if self.dragging and kind != "band":
            self.c.session.end_move(None)
            self.c.changed()
        self._end_band()
        self.press, self.dragging = None, False

    def _end_band(self):
        if self.band is not None:
            try:
                self.band.hide()
                self.band.deleteLater()
            except RuntimeError:
                pass
            self.band = None

    def _inside(self, a, b):
        """Parts in the box as drawn. To the right: completely inside. To the left: touched."""
        x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        s, out = self.c.session, []
        for k in s.everything():
            if not s.engine.is_drawn(k):
                continue
            q = [self.on_screen(p) for p in s.engine.corners(k)]
            if not q:
                continue
            l, r, u, o = min(p[0] for p in q), max(p[0] for p in q), min(p[1] for p in q), max(p[1] for p in q)
            if (l >= x0 and r <= x1 and u >= y0 and o <= y1) if b[0] >= a[0] else (l <= x1 and r >= x0 and u <= y1 and o >= y0):
                out.append(k)
        return out

    def _hover_hole(self):
        if self.c.hole_step and self.at:
            self.c.hole_hover(self.hole_at(self.at))
        elif self.c.making and self.at:
            self.c.making.hover(self.at)


_WANTED = {E.MouseButtonPress, E.MouseButtonRelease, E.MouseButtonDblClick, E.MouseMove, E.KeyPress}


def _to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if not n else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
