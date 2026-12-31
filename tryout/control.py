# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ties panel, mouse, view and documents together while the panel is open."""
import functools
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from . import holes, layouts, parts
from .making import Making
from .mouse import Mouse
from .overlay import Overlay
from .session import Session

sessions = {}  # {document name: Session}; outlives the panel, so Undo works after reopening


class Closed:
    """Forgets models that are closed while the panel is closed too."""
    on = False

    def slotDeletedDocument(self, doc):
        sessions.pop(doc.Name, None)


_closed = Closed()


class Control(QtCore.QObject):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.session = self.view = self.overlay = self.mouse = None
        self.drag_on, self.snap, self.level = True, 0, 0
        self.hole_step, self.first_hole = 0, None
        self.making = None  # making.Making while a joint is being made or changed
        self.closed = self._own = self._editing = False
        self._later = QtCore.QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.guarded(self._catch_up))
        self._stale, self._new_selection, self._new_view = False, False, False
        if _closed.on:
            App.removeDocumentObserver(_closed)
            _closed.on = False
        App.addDocumentObserver(self)
        Gui.addDocumentObserver(self._gui_events)
        Gui.Selection.addObserver(self)
        self.attach()

    # ---------------------------------------------------------------------- safety
    def guard(self, f, *a):
        """Run f. If it fails, the view goes back to the model and the user is told."""
        try:
            return f(*a)
        except layouts.LayoutError as e:
            self.panel.say(str(e), True)
        except Exception:
            App.Console.PrintError("Try out: " + traceback.format_exc())
            try:
                if self.mouse:
                    self.mouse.press, self.mouse.dragging = None, False
                if self.session:
                    self.session.put_everything_back()
                    self.changed()
            except Exception:
                App.Console.PrintError("Try out: " + traceback.format_exc())
            self.panel.say("Something went wrong. Everything is put back; Undo brings your try-out back.", True)
        return None

    def guarded(self, f):
        return functools.partial(self.guard, f)

    def busy(self):
        """FreeCAD has a task open (a sketch, measuring ...): the mouse is FreeCAD's."""
        return self._editing or bool(Gui.Control.activeDialog())

    # ------------------------------------------------------------- document and view
    def attach(self):
        """Follow the active document and its 3D view."""
        gdoc = Gui.activeDocument()
        view = gdoc.activeView() if gdoc else None
        if view is not None and not hasattr(view, "getSceneGraph"):
            view = None  # a drawing page or a spreadsheet
        if view is None and gdoc:
            views = gdoc.mdiViewsOfType("Gui::View3DInventor")
            view = views[0] if views else None
        doc = gdoc.Document if gdoc and view is not None else None
        name = doc.Name if doc else None
        same_doc = self.session is not None and doc is not None and self.session.doc == doc
        if same_doc and view == self.view:
            if not self.making and self.session.read_joints():  # the file was changed by hand
                self.changed()
            return
        self.detach()
        if not same_doc:
            self.panel.say("")
        mouse = None
        if doc is not None:
            try:
                mouse = Mouse(self, view)
            except RuntimeError:  # its window is gone; FreeCAD tells when another one is in front
                doc = None
        if doc is None:
            self.panel.refresh()
            return
        if name not in sessions or sessions[name].doc != doc:
            sessions[name] = Session(doc)
        else:
            sessions[name].read_joints()
        self.session, self.view, self.mouse = sessions[name], view, mouse
        self.overlay = Overlay(view)
        self._pause(name)
        self._editing = gdoc.getInEdit() is not None
        self._from_freecad()
        self.changed()

    def _pause(self, name):
        """Only the model in the active window moves parts of linked files. So another
        model with the same linked file, or that file itself, is seen as it is."""
        for n, s in sessions.items():
            if n != name and not s.engine.paused:
                s.engine.paused = True
                s.engine.place()
        s = sessions[name]
        s.engine.paused = s.engine._dragging = False  # also ends a drag whose window was closed
        s.engine.place()

    def detach(self):
        self.stop_holes(quiet=True)
        self.stop_making()
        if self.mouse:
            self.mouse.remove()
        if self.overlay:
            self.overlay.remove()
        self.session = self.view = self.overlay = self.mouse = None

    def close(self):
        """Panel closed: every document looks as FreeCAD draws it."""
        if self.closed:
            return
        self.closed = True
        self._later.stop()
        self.detach()
        for o, f in ((self, App.removeDocumentObserver), (self._gui_events, Gui.removeDocumentObserver), (self, Gui.Selection.removeObserver)):
            f(o)
        App.addDocumentObserver(_closed)
        _closed.on = True
        for s in list(sessions.values()):
            try:
                s.put_everything_back()
                s.engine.paused = False
                s.set_keys([])
            except Exception:
                App.Console.PrintError("Try out: " + traceback.format_exc())

    # ------------------------------------------------------------------- FreeCAD says
    def _soon(self):
        if not self.closed:
            self._later.start()

    def slotChangedObject(self, obj, prop):
        doc = obj.Document  # None while the object is being made
        if doc is None or prop in ("Label", "ExpressionEngine"):
            return
        s = sessions.get(doc.Name)
        if s and prop == "Visibility":
            s.engine.forget_visibility(obj.Name)
        if s or any(doc.Name in x.engine.linked for x in sessions.values()):
            self._stale = True
            self._soon()

    def slotRecomputedDocument(self, doc):
        self._stale = True
        self._soon()

    def slotCreatedObject(self, obj):
        self._soon()

    def slotDeletedObject(self, obj):
        name = obj.Document.Name
        s = sessions.get(name)
        for x in sessions.values():
            if x is s or name in x.engine.linked:
                x.engine.drop(name, obj.Name)
                self._stale = True
                self._soon()
        if s:
            s.keys = [k for k in s.keys if k.partition("#")[0] != obj.Name]

    def slotDeletedDocument(self, doc):
        for x in sessions.values():
            x.engine.drop(doc.Name)
            self._stale = self._stale or doc.Name in x.engine.linked
        s = sessions.pop(doc.Name, None)
        if s is not None and s is self.session:
            self.detach()
        self._new_view = True
        self._soon()

    def slotActivateDocument(self, doc):
        self._new_view = True
        self._soon()

    def view_changed(self, *_):
        self._new_view = True
        self._soon()

    def _catch_up(self):
        if self._new_view:
            self._new_view = False
            self.attach()
        if self._stale:
            self._stale = False
            if not self._editing and not (self.mouse and self.mouse.dragging):
                for s in list(sessions.values()):
                    s.model_changed()
            self.changed()
        if self._new_selection:
            self._new_selection = False
            self._from_freecad()
            self.changed()

    @property
    def _gui_events(self):
        if not hasattr(self, "_ge"):
            self._ge = GuiEvents(self)
        return self._ge

    def editing(self, on, name):
        """While an object is being edited FreeCAD needs the true positions."""
        self._editing = on
        for s in sessions.values():
            if s.doc.Name == name or name in s.engine.linked:
                now = s.history[s.at]
                s.engine._dragging = False
                s.engine.apply(now._replace(moves={}, joints={}, spread=None) if on else now)
        self.changed()

    # ---------------------------------------------------------------------- selection
    def addSelection(self, *_):
        if not self._own:
            self._new_selection = True
            self._soon()

    setSelection = removeSelection = clearSelection = addSelection

    def _from_freecad(self):
        """Take over what is selected in the tree or by another tool."""
        s = self.session
        if s is None or self.making or (self.mouse and self.mouse.press):
            return
        found = []
        for x in Gui.Selection.getSelectionEx(s.doc.Name, 0):
            for sub in x.SubElementNames or ("",):
                k = parts.key_of(x.Object, sub)
                if k and k not in found:
                    found.append(k)
        s.pick(None)
        for i, k in enumerate(found):
            s.pick(k, self.level, add=i > 0)

    def _to_freecad(self):
        self.select(self.session.keys)

    def select(self, keys):
        """Show these parts as selected in FreeCAD."""
        s = self.session
        self._own = True
        try:
            Gui.Selection.clearSelection()
            for k in keys:
                Gui.Selection.addSelection(s.doc.Name, *parts.selection_path(s.doc, k))
        finally:
            self._own = False

    def pick(self, key, add=False):
        self.panel.say("")
        self.session.pick(key, self.level, add)
        self._to_freecad()
        self.changed()

    def pick_many(self, keys, add=False):
        s = self.session
        if not add:
            s.pick(None)
        for k in keys:
            if k not in s.keys:
                s.pick(k, self.level, add=True)
        s.set_keys(s.keys)
        self._to_freecad()
        self.changed()

    def set_level(self, level):
        self.level = max(0, level)
        s = self.session
        if s and s.picked and s.keys:
            n = len(parts.levels(s.doc, s.picked))
            self.level = min(self.level, max(1, n - 1))
            self.pick(s.picked)

    # ------------------------------------------------------------------------ actions
    def do(self, f, *a):
        """An action of the panel on the current session."""
        if self.session is None:
            return None
        r = self.guard(f, *a)
        self.changed()
        return r

    def dragged(self, world, snapped):
        s, o = self.session, self.overlay
        s.moved_by(world)
        now = world.multVec(self.mouse.centre0)
        o.show_arrows(now)
        if snapped:
            o.mark_path(self.mouse.centre0, now)
        self.panel.show_offset()

    def changed(self):
        """Something moved or another part is selected: arrows and panel follow."""
        s, o = self.session, self.overlay
        if o:
            if not self.hole_step and not self.making:
                o.clear_marks()
            show = s.keys and self.drag_on and not self.making and not self.busy()
            o.show_arrows(s.engine.centre(s.keys) if show else None)
        self.panel.refresh()

    # --------------------------------------------------------------- joints and spread
    def slide(self, **what):
        """For every step of a slider."""
        s = self.session
        if s is None or self.busy():
            return
        self.guard(lambda: s.slide(**what))
        if self.overlay and s.keys and self.drag_on:
            self.overlay.show_arrows(s.engine.centre(s.keys))
        self.panel.show_offset()

    def slid(self):
        if self.session:
            self.do(self.session.slid)

    def start_making(self, name=None):
        """New joint (name None) or change one."""
        if self.session:
            self.stop_holes(quiet=True)
            self.stop_making()
            self.session._joint_file()  # says so when the model was never saved
            self.making = Making(self, name)
            self.making.show()
            self.changed()

    def stop_making(self):
        if self.making:
            self.making.close()
            self.making = None
            self.panel.making_done()

    # -------------------------------------------------------------------- hole to hole
    def start_holes(self):
        if self.session:
            self.stop_making()
            self.hole_step, self.first_hole = 1, None
            self.session.row = None
            self.changed()
            self.panel.say("Click a hole on the part that moves.")

    def stop_holes(self, quiet=False):
        if self.hole_step:
            self.hole_step, self.first_hole = 0, None
            if self.overlay:
                self.overlay.clear_marks()
            self.panel.holes_done()
            if not quiet:
                self.panel.say("")

    def hole_hover(self, hole):
        o = self.overlay
        o.clear_marks()
        if self.first_hole:
            o.mark_hole(self.first_hole)
        if hole:
            o.mark_hole(hole, keep=True)

    def hole_clicked(self, hole):
        s = self.session
        if hole is None:
            self.panel.say("No round hole there. Click the wall or the edge of a hole.", True)
            return
        units = s.units(hole.key, self.level)[1]
        if self.hole_step == 1:
            if not set(units) & set(s.keys):
                self.pick(hole.key)
            self.first_hole, self.hole_step = hole, 2
            self.overlay.mark_hole(hole)
            self.panel.say("Now click the hole it should line up with, on another part.")
            return
        if set(units) & set(s.keys):
            self.panel.say("That hole moves too. Click a hole on another part.", True)
            return
        first = self.first_hole
        s.row = None
        row = holes.find_row(s.engine, first, hole)
        s.move(holes.line_up(first, hole))
        s.row = row
        self.stop_holes(quiet=True)
        self.changed()
        self.overlay.mark_hole(hole)
        self.panel.say("Lined up." + (" %d equal holes in a row: use Next hole." % len(row.centres) if row else ""))

    def step_hole(self, by):
        s = self.session
        d = s.row.step(by) if s and s.row else None
        if d is None:
            self.panel.say("That was the last hole in the row.")
            return
        row = s.row
        s.shift(d)
        s.row = row
        self.changed()
        self.panel.say("Hole %d of %d." % (row.at + 1, len(row.centres)))


class GuiEvents:
    """FreeCAD's window events; a class of its own because the names clash.

    No slotChangedObject here: FreeCAD calls it while a view provider is still being
    built, and reading vp.Object then crashes FreeCAD (26.3)."""

    def __init__(self, control):
        self.c = control

    def slotInEdit(self, vp):
        self.c.guard(self.c.editing, True, vp.Object.Document.Name)

    def slotResetEdit(self, vp):
        self.c.guard(self.c.editing, False, vp.Object.Document.Name)

    def slotActivateDocument(self, gdoc):
        self.c.view_changed()
