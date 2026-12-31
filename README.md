# Try out

A FreeCAD add-on to handle any open model like a 3D viewer: click a part, hide it, look
through it, drag it off, snap it, put it back. **The model does not change.** It works
offline and is plain Python; FreeCAD brings everything it needs. Tested with FreeCAD 26.3 on Linux.

![A part dragged away, with the Try out panel](screenshots/2_part_dragged.png)

## Install
1. Close FreeCAD.
2. Download this repository (**Code > Download ZIP**, or `git clone https://github.com/AlataloAleks/freecad-tryout TryOut`) and put it, as a folder named `TryOut`, into FreeCAD's `Mod` folder. On Linux with FreeCAD 26.3 that is
   `~/.local/share/FreeCAD/v26-3/Mod/`, so `package.xml` ends up in `~/.local/share/FreeCAD/v26-3/Mod/TryOut/`.
   For another system or version, type `App.getUserAppDataDir()` in FreeCAD's Python console: `Mod` belongs in that folder.
3. Start FreeCAD. The orange block button is in the **View** toolbar, and **View > Try out** is in the menu, in every workbench.

**Remove:** close FreeCAD and delete the `TryOut` folder from `Mod`. Layout files next to your models stay.
Models need nothing from the add-on.

## Use
| You want | Do |
|---|---|
| Pick a part | Click it in the 3D view or in the tree. Ctrl+click adds. |
| Pick a whole group | Switch to **Group**, then click. **Bigger group** goes one level up. |
| Pick many | Drag a box beside the model, or Shift+drag anywhere. To the right: parts completely inside. To the left: everything touched. |
| Move | Drag the part, or an arrow (one direction), or a ring (turn). Or type a distance, or use - and +. |
| Break off a drag | Esc |
| Steps | **Snap** 1, 5 or 10 mm, counted from the start. Rings then turn in steps of 15°. An orange line shows where it snaps. |
| Hole to hole | Press it, click a hole on the part that moves, then a hole on another part. The axes line up, the height stays. **Next hole** / **Previous hole** step along a row of equal holes. |
| Hide, Show only this, See-through | Buttons. **Show all** brings back what you hid here, not what is hidden in the model. |
| Go back | **Put this back**, **Put everything back**, **Undo**, **Redo** |
| Keep an arrangement | **Layouts > Save**. It is kept in `<model name>.layouts.json` next to the model. |

- The distance fields show how far the middle of the part is from its start (model axes).
- Turning, shifting and zooming the view work as always; only the left button on a part is taken. In styles that turn the view with the left button (Gesture, OpenInventor, OpenSCAD), do that beside the model.
- Untick **Drag parts with the left mouse button** to pick faces and edges as usual. While a sketch or a FreeCAD task is open, the mouse is FreeCAD's anyway.
- Closing the panel puts the view back. Open it again and press **Undo** to get your try-out back (until the document is closed).
- If every part of a model is switched off (for example saved by a script without view data), the panel offers **Show the parts**, in the view only.

## Why the model stays as it is
FreeCAD draws each part through a few drawing nodes (Coin). The add-on changes only the
values in those nodes: the transform, the on/off switch, and an extra see-through material.
It never writes `Placement`, `Visibility` or any other property, so expressions, the
"modified" flag and saving are not touched. When the model is recomputed while something is
moved, the move is put on top of the new position. While FreeCAD edits a part, all parts
are shown at their true places.

## Limits
- FreeCAD's own **measuring** and its own **box selection** still use the original place. So do section cuts and exports.
- The eye in the tree does not show what is hidden here.
- Hiding or showing a part with FreeCAD (Space) is a real change of the model, as always, and wins over **Hide** in the panel.
- A link is one part. Parts inside a linked assembly cannot be moved one by one yet.
- If an original and its links are in the same view, see-through on the original can also show on its links.
- Hole to hole needs real CAD shapes; meshes have no holes to find. It accepts anything at least half round, so also shafts and slot ends, not rounded corners.
- After **Hide** a changed display mode (As Is, Wireframe ...) can bring the part back; press Hide again.
- If FreeCAD saves a thumbnail picture with the file, the picture shows the view as it is.
- "Keep this position in the model" is not built. The place for it is marked in `tryout/session.py`.

## Layout file
Plain JSON. `move` in mm; `turn` = axis, angle and the point it turns about (turn first, then move), both in the frame
of the App::Part that holds the part. Parts are found by internal name, then by label. Missing ones are named in the
panel and skipped. Entries the add-on does not know are kept.

## Code
| File | What |
|---|---|
| `tryout/parts.py` | which part or group a click means (only reads) |
| `tryout/engine.py` | the only file that changes the view; takes a `State` (moves, hidden, clear, shown) |
| `tryout/session.py` | selection, undo and actions for one document; usable from scripts |
| `tryout/layouts.py`, `holes.py`, `lens.py` | layout file, hole finding, world point to pixel |
| `tryout/overlay.py`, `mouse.py`, `control.py`, `panel.py`, `command.py` | arrows and marks, mouse, glue, panel, button |

Planned: joint sliders from a small JSON file, and spreading parts apart. Both should compute displacements per part and
hand them to `Engine.apply()` as a `State`. Parts inside a linked assembly are objects of the assembly's own document,
so they need an `Engine` for that document.

FreeCAD 26.3 traps found on the way (keep in mind when changing the code):
- A Gui document observer with `slotChangedObject` crashes FreeCAD when it reads `vp.Object` while a file is opened.
- Reading `obj.Mesh` from Python makes FreeCAD crash when it is closed (`tests/test_quit.py` shows it).
- `getPointOnViewport` and `projectPointToLine` are off when the 3D view is taller than wide.

## Tests
They run in a FreeCAD nobody sees, with its own home folder, its own virtual screen (KWin without a monitor) and real
mouse events. Your settings and your open FreeCAD are not touched; it refuses to start next to another FreeCAD or with
less than 1.5 GB of free memory. Each takes 10 to 45 s:
```bash
tests/hidden_freecad.sh tests/test_model.py
```
```bash
tests/hidden_freecad.sh tests/test_mouse.py
```
```bash
tests/hidden_freecad.sh tests/test_quit.py
```
`TRYOUT_ARG=Gui::GestureNavigationStyle` with `test_mouse.py` tries another navigation style, `TRYOUT_ONLY=start,holes`
runs only some parts. The test model is built by the tests from boxes and cylinders and is saved only in a temporary folder.
`tests/make_pictures.py` makes the pictures in `screenshots/`. Needed besides FreeCAD: `kwin_wayland`, `Xwayland`, `libXtst`.

## Licence
LGPL-2.1-or-later, see [LICENSE](LICENSE).
