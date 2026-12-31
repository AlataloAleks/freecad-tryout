# SPDX-License-Identifier: LGPL-2.1-or-later
"""World point <-> pixel. FreeCAD's getPointOnViewport and projectPointToLine are off
when the 3D view is taller than wide (26.3), so this asks the camera itself.
Pixels are real ones, counted from the lower left corner, as in getObjectInfo."""
import FreeCAD as App
from pivy import coin


def volume(view):
    w, h = view.getSize()
    aspect = w / float(h or 1)
    vol = view.getCameraNode().getViewVolume(aspect)
    if aspect < 1:
        vol.scale(1 / aspect)  # what Coin does while drawing
    return vol


def to_pixel(view, point, vol=None):
    w, h = view.getSize()
    x, y, _ = (vol or volume(view)).projectToScreen(coin.SbVec3f(*point)).getValue()
    return x * w, y * h


def ray(view, px):
    """(point, direction) of the line of sight through a pixel."""
    w, h = view.getSize()
    a, b = volume(view).projectPointToLine(coin.SbVec2f((px[0] + 0.5) / w, (px[1] + 0.5) / h))
    a, b = App.Vector(*a.getValue()), App.Vector(*b.getValue())
    return a, (b - a).normalize()


def mm_for_pixels(view, point, pixels):
    """World length that looks this many pixels long at a point."""
    w, h = view.getSize()
    return volume(view).getWorldToScreenScale(coin.SbVec3f(*point), pixels / float(min(w, h) or 1))
