# SPDX-License-Identifier: LGPL-2.1-or-later
"""The arrows and marks drawn over the model. Lives in the view, not in the document."""
import math

import FreeCAD as App
from pivy import coin

from . import lens

AXES = (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1))
COLOURS = ((0.85, 0.16, 0.16), (0.12, 0.62, 0.16), (0.12, 0.32, 0.9))
HOT = (1.0, 0.75, 0.0)
MARK = (1.0, 0.45, 0.0)
SIZE = 95.0  # length of an arrow in pixels


def _lines(sep, points, counts, width):
    style = coin.SoDrawStyle()
    style.lineWidth = width
    c = coin.SoCoordinate3()
    c.point.setValues(0, len(points), [tuple(p) for p in points])
    ls = coin.SoLineSet()
    ls.numVertices.setValues(0, len(counts), counts)
    for n in (style, c, ls):
        sep.addChild(n)


def arc(axis, n=13):
    """Quarter ring between the two other arrows, unit size."""
    a, b = AXES[(axis + 1) % 3], AXES[(axis + 2) % 3]
    ts = [math.radians(12 + 66 * i / (n - 1)) for i in range(n)]
    return [(a * math.cos(t) + b * math.sin(t)) * 0.78 for t in ts]


class Overlay:
    def __init__(self, view):
        self.view = view
        self.scene = view.getSceneGraph()
        # not part of "fit all", if FreeCAD's node for that is there
        t = coin.SoType.fromName("SoSkipBoundingGroup")
        self.root = coin.SoSeparator()
        holder = t.createInstance() if not t.isBad() else None
        note = coin.SoAnnotation()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        for n in (pick, light):
            note.addChild(n)
        if holder is not None:
            holder.addChild(note)
            self.root.addChild(holder)
        else:
            self.root.addChild(note)
        self.arrows = coin.SoSwitch()
        self.arrows.whichChild = -1
        self.marks = coin.SoSeparator()
        note.addChild(self.arrows)
        note.addChild(self.marks)
        self._build_arrows()
        self.scene.addChild(self.root)
        self.centre = None
        self.hot = None
        self.scale = 1.0
        self.sensor = coin.SoNodeSensor(self._camera_moved, None)
        self.camera = None
        self.watch_camera()

    def _build_arrows(self):
        sep = coin.SoSeparator()
        self.place = coin.SoTransform()
        sep.addChild(self.place)
        self.colours = {}
        for i, a in enumerate(AXES):
            s = coin.SoSeparator()
            col = coin.SoBaseColor()
            col.rgb = COLOURS[i]
            self.colours[("move", i)] = col
            s.addChild(col)
            _lines(s, [a * 0.12, a * 0.86], [2], 4)
            t = coin.SoTransform()
            t.translation = tuple(a * 0.93)
            t.rotation.setValue(coin.SbRotation(coin.SbVec3f(0, 1, 0), coin.SbVec3f(*a)))
            cone = coin.SoCone()
            cone.bottomRadius, cone.height = 0.06, 0.2
            s.addChild(t)
            s.addChild(cone)
            sep.addChild(s)
            s = coin.SoSeparator()
            col = coin.SoBaseColor()
            col.rgb = COLOURS[i]
            self.colours[("turn", i)] = col
            s.addChild(col)
            pts = arc(i)
            _lines(s, pts, [len(pts)], 4)
            sep.addChild(s)
        self.arrows.addChild(sep)

    def watch_camera(self):
        cam = self.view.getCameraNode()
        if cam is not None and (self.camera is None or int(cam.this) != int(self.camera.this)):
            self.sensor.detach()
            self.camera = cam
            self.sensor.attach(cam)

    def _camera_moved(self, *_):
        if self.centre is not None:
            self._rescale()

    def _rescale(self):
        self.scale = lens.mm_for_pixels(self.view, self.centre, SIZE) or 1.0
        self.place.scaleFactor.setValue(self.scale, self.scale, self.scale)

    def show_arrows(self, centre):
        self.centre = centre
        if centre is None:
            self.arrows.whichChild = -1
            self.heat(None)
            return
        self.watch_camera()
        self.place.translation = tuple(centre)
        self._rescale()
        self.arrows.whichChild = 0

    def handle_points(self):
        """{handle: [world points]} for finding what is under the mouse."""
        c, s = self.centre, self.scale
        out = {}
        for i, a in enumerate(AXES):
            out[("move", i)] = [c + a * s * 0.15, c + a * s * 1.03]
            out[("turn", i)] = [c + p * s for p in arc(i, 7)]
        return out

    def heat(self, handle):
        if handle == self.hot:
            return
        for h in (self.hot, handle):
            if h is not None:
                self.colours[h].rgb = HOT if h == handle else COLOURS[h[1]]
        self.hot = handle

    # ------------------------------------------------------------------------ marks
    def clear_marks(self):
        self.marks.removeAllChildren()

    def _mark(self):
        s = coin.SoSeparator()
        col = coin.SoBaseColor()
        col.rgb = MARK
        s.addChild(col)
        self.marks.addChild(s)
        return s

    def mark_path(self, a, b):
        """Line from the start to the place it snapped to, with a cross there."""
        self.clear_marks()
        r = self.scale * 0.11
        pts = [a, b]
        for x in AXES:
            pts += [b - x * r, b + x * r]
        _lines(self._mark(), pts, [2, 2, 2, 2], 2)

    def mark_hole(self, hole, keep=False):
        if not keep:
            self.clear_marks()
        a = App.Vector(hole.axis)
        u = a.cross(AXES[min(range(3), key=lambda i: abs(a[i]))]).normalize()
        v = a.cross(u)
        ring = [hole.centre + (u * math.cos(t) + v * math.sin(t)) * hole.radius for t in [math.pi * i / 24 for i in range(49)]]
        r = max(hole.radius * 2.5, 6.0)
        _lines(self._mark(), ring + [hole.centre - a * r, hole.centre + a * r], [len(ring), 2], 4)

    def mark_axis(self, point, direction, length, turning=True):
        """A long line with an arrow head: where a joint turns or slides."""
        a = App.Vector(direction).normalize()
        u = a.cross(AXES[min(range(3), key=lambda i: abs(a[i]))]).normalize()
        v = a.cross(u)
        tip, r = point + a * length, length * 0.12
        pts, counts = [point - a * length, tip], [2]
        for w in (u, v, u * -1, v * -1):
            pts += [tip, tip - a * r * 2 + w * r]
            counts.append(2)
        if turning:  # which way is plus
            ring = [point + (u * math.cos(t) + v * math.sin(t)) * r * 2 for t in [math.pi * i / 16 for i in range(27)]]
            back = ring[-1] - ring[-4]
            pts += ring + [ring[-1] - back + (ring[-1] - point) * 0.3, ring[-1], ring[-1] - back - (ring[-1] - point) * 0.3]
            counts += [len(ring), 3]
        _lines(self._mark(), pts, counts, 3)

    def remove(self):
        self.sensor.detach()
        self.centre = None
        if self.scene.findChild(self.root) >= 0:
            self.scene.removeChild(self.root)
