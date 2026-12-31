# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ties panel, mouse, view and documents together while the panel is open."""
import functools
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from . import holes, layouts, parts
from .mouse import Mouse
from .overlay import Overlay
from .session import Session

sessions = {}  # {document name: Session}; outlives the panel, so Undo works after reopening


class Control(QtCore.QObject):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.session = self.view = self.overlay = self.mouse = None
        self.drag_on, self.snap, self.level = True, 0, 0
        self.hole_step, self.first_hole = 0, None
        self.closed = self._own = self._editing = False
        self._later = QtCore.QTimer(self, singleShot=True, interval=0)
        self._later.timeout.connect(self.guarded(self._catch_up))
        self._stale, self._new_selection, self._new_view = False, False, False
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
            return
        self.detach()
        if doc is None:
            self.panel.refresh()
            return
        if name not in sessions or sessions[name].doc != doc:
            sessions[name] = Session(doc)
        self.session, self.view = sessions[name], view
        self.overlay, self.mouse = Overlay(view), Mouse(self, view)
        self._editing = gdoc.getInEdit() is not None
        self._from_freecad()
        self.changed()

    def detach(self):
        self.stop_holes(quiet=True)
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
        for s in list(sessions.values()):
            try:
                s.put_everything_back()
                s.set_keys([])
            except Exception:
                App.Console.PrintError("Try out: " + traceback.format_exc())

    # ------------------------------------------------------------------- FreeCAD says
    def _soon(self):
        if not self.closed:
            self._later.start()

    def slotChangedObject(self, obj, prop):
        doc = obj.Document  # None while the object is being made
        s = sessions.get(doc.Name) if doc else None
        if s and prop not in ("Label", "ExpressionEngine"):
            if prop == "Visibility":
                s.engine.forget_visibility(obj.Name)
            self._stale = True
            self._soon()

    def slotRecomputedDocument(self, doc):
        self._stale = True
        self._soon()

    def slotCreatedObject(self, obj):
        self._soon()

    def slotDeletedObject(self, obj):
        s = sessions.get(obj.Document.Name)
        if s:
            s.engine.drop(obj.Name)
            s.keys = [k for k in s.keys if k.partition("#")[0] != obj.Name]
            self._stale = True
            self._soon()

    def slotDeletedDocument(self, doc):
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
                    s.engine.reapply()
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
        s = sessions.get(name)
        if s:
            if on:
                state = s.state
                s.engine.apply(type(state)({}, state.hidden, state.clear, state.shown))
            else:
                s.engine.apply(s.history[s.at])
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
        if s is None or (self.mouse and self.mouse.press):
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
        s = self.session
        self._own = True
        try:
            Gui.Selection.clearSelection()
            for k in s.keys:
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
            if not self.hole_step:
                o.clear_marks()
            show = s.keys and self.drag_on and not self.busy()
            o.show_arrows(s.engine.centre(s.keys) if show else None)
        self.panel.refresh()

    # -------------------------------------------------------------------- hole to hole
    def start_holes(self):
        if self.session:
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
