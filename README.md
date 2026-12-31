# Try out

A FreeCAD add-on to handle any open model like a 3D viewer: click a part, hide it, look
through it, drag it off, snap it, put it back. Turn legs, arms and lids with sliders, and spread
all parts apart. **The model does not change.** It works
offline and is plain Python; FreeCAD brings everything it needs. Tested with FreeCAD 26.3 on Linux.

![A part dragged away, with the Try out panel](screenshots/2_part_dragged.png)

## Install
1. Close FreeCAD.
2. Download this repository (**Code > Download ZIP**, or `git clone https://github.com/AlataloAleks/freecad-tryout TryOut`) and put it, as a folder named `TryOut`, into FreeCAD's `Mod` folder. On Linux with FreeCAD 26.3 that is
   `~/.local/share/FreeCAD/v26-3/Mod/`, so `package.xml` ends up in `~/.local/share/FreeCAD/v26-3/Mod/TryOut/`.
   For another system or version, type `App.getUserAppDataDir()` in FreeCAD's Python console: `Mod` belongs in that folder.
3. Start FreeCAD. The orange block button is in the **View** toolbar, and **View > Try out** is in the menu, in every workbench.

**Remove:** close FreeCAD and delete the `TryOut` folder from `Mod`. Layout and joint files next to your models stay.
Models need nothing from the add-on.

## As a workbench
![The workbench: only the 3D view and the panel](screenshots/8_workbench.png)

Choose **Try out** in the workbench list, or **View > Workbench > Try out**: FreeCAD's toolbars and panels go away, and only
the 3D view, the menus and the Try out panel are left.
- **← Back to FreeCAD** (or the X of the panel, or any other workbench) brings every toolbar and panel back to its place and size. The panel closes too, if it was not open before. **Undo** brings your try-out back when you open it again.
- **Open a file …** opens a model. Dropping a file on the window works too.
- **Model tree** shows or hides the tree. Other panels and toolbars: **View > Panels** and **View > Toolbars**. They stay until you go back.
- Your normal layout stays saved all the time. Quitting FreeCAD in this workbench, or a crash, does not lose it.
- It can be the start-up workbench (**Edit > Preferences > Workbenches**).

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
| Turn a joint | Drag its slider or type a number. **Reset joints** puts them all back. |
| Spread the parts apart | **Spread apart**, 0 to 100 %. All directions or up only, whole groups or each part, everything or the selected parts only. |
| Go back | **Put this back**, **Put everything back**, **Undo**, **Redo** |
| Keep an arrangement | **Layouts > Save**. It is kept in `<model name>.layouts.json` next to the model. |

- The distance fields show how far the middle of the part is from its start (model axes).
- Turning, shifting and zooming the view work as always; only the left button on a part is taken. In styles that turn the view with the left button (Gesture, OpenInventor, OpenSCAD), do that beside the model.
- Untick **Drag parts with the left mouse button** to pick faces and edges as usual. While a sketch or a FreeCAD task is open, the mouse is FreeCAD's anyway.
- Closing the panel puts the view back. Open it again and press **Undo** to get your try-out back (until the document is closed).
- If every part of a model is switched off (for example saved by a script without view data), the panel offers **Show the parts**, in the view only.

## Joints
![An arm with joint sliders](screenshots/6_joints.png)

Make them once per model; they are kept in `<model name>.joints.json` next to it.
1. Select the parts that move and press **New joint …**. For parts inside a linked file, press it first and then click the parts.
2. Click the axis: a hole, a round face, or a straight edge. For a mesh, type the point and direction.
3. **Turning** or **Sliding**, a name, the limits, and the number for the position as it is in the model (for example 30° for a knee that is drawn bent). **Other way** swaps plus and minus.
4. **Carried by**: the joint that takes this one along. Hip carries knee: then the hip needs only the thigh as its part, and the knee the shin and the foot.
5. **Save joint**. The **…** beside a slider changes or deletes it.

The file is easy to write by hand too:
```json
{"format": "tryout-joints", "version": 1, "joints": [
  {"name": "Shoulder", "group": "Arm", "kind": "turning",
   "point": [0, 0, 88], "direction": [0, -1, 0],
   "limits": [-30, 120], "start": 10, "parts": ["Upper"]},
  {"name": "Elbow", "group": "Arm", "kind": "turning",
   "point": [100, 0, 88], "direction": [0, -1, 0],
   "limits": [-150, 150], "start": 0, "parts": ["Lower", "Tool"], "parent": "Shoulder"}]}
```
- `parts`: internal names, as FreeCAD shows them in the status bar. `Robot/Leg` is the part `Leg` in the file that the link `Robot` shows. A group name stands for everything in it.
- `point` and `direction`: in the model's axes, at the position in the model. With `"within": "Robot"` they are in the axes of that part, so they stay right when it gets another place. Plus turns right-handed about the direction.
- `kind`: `turning` in degrees, `sliding` in mm. `start`: the number for the position in the model.
- A changed file is read again when you come back to the model. What cannot be used is named in the panel, and the rest works. A file that cannot be read is never overwritten.
- If you save the model under a new name, copy the joints file along.

![Spread apart](screenshots/7_spread_apart.png)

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
- For moving by hand, hiding and see-through a link is one part. Only joints reach the parts inside it.
- **Joints inside a linked file:** FreeCAD draws all links to one file from the same nodes. So a second link to it in the same model shows the same pose. Only the model in the active window does this: in the file's own window, or in another model that links it, the parts stand as in the model. Going back to your model brings the pose back. Closing the panel puts everything back, in all windows.
- A link with a scale other than 1 cannot have joints inside it.
- `start` is a fixed number. If the pose in the model itself changes, change `start` (and the axis, when it is not `within` a part).
- Spread apart takes a link as one part. "Up only" lifts parts until they are free of each other, so many stacked parts go high.
- If an original and its links are in the same view, see-through on the original can also show on its links.
- Hole to hole needs real CAD shapes; meshes have no holes to find. It accepts anything at least half round, so also shafts and slot ends, not rounded corners.
- After **Hide** a changed display mode (As Is, Wireframe ...) can bring the part back; press Hide again.
- If FreeCAD saves a thumbnail picture with the file, the picture shows the view as it is.
- "Keep this position in the model" is not built. The place for it is marked in `tryout/session.py`.

- In the workbench, what you change about toolbars and panels is not kept: going back restores the layout from before.
- The status bar stays. A panel that another add-on opens while you are in the workbench stays open as well.

## Layout file
Plain JSON. `move` in mm; `turn` = axis, angle and the point it turns about (turn first, then move), both in the frame
of the App::Part that holds the part. `joints` holds the joint numbers that are not at their start, `spread` the spread. Parts are found by internal name, then by label. Missing ones are named in the
panel and skipped. Entries the add-on does not know are kept.

## Code
| File | What |
|---|---|
| `tryout/parts.py` | which part or group a click means (only reads) |
| `tryout/engine.py` | the only file that changes the view; takes a `State` (moves, hidden, clear, shown, joints, spread) |
| `tryout/session.py` | selection, undo and actions for one document; usable from scripts |
| `tryout/layouts.py`, `holes.py`, `lens.py` | layout file, hole finding, world point to pixel |
| `tryout/joints.py`, `spread.py` | joints file and chains, how far each part goes when spread (only read the model) |
| `tryout/making.py`, `jointbox.py`, `widgets.py` | New joint, sliders |
| `tryout/overlay.py`, `mouse.py`, `control.py`, `panel.py`, `command.py` | arrows and marks, mouse, glue, panel, button |
| `tryout/workbench.py`, `clean.py` | the workbench; hides toolbars and panels, keeps the saved layout |

FreeCAD 26.3 traps found on the way (keep in mind when changing the code):
- A Gui document observer with `slotChangedObject` crashes FreeCAD when it reads `vp.Object` while a file is opened.
- Reading `obj.Mesh` from Python makes FreeCAD crash when it is closed (`tests/test_quit.py` shows it).
- Never call a 3D view's Qt window (`view.graphicsView()`) after it is closed: FreeCAD can crash. And keep no Python object of it: a new window at the same place in memory then comes back as "already deleted" (`tests/test_closing.py`).
- FreeCAD applies its toolbar and panel settings to the window again about 0.1 s after any change in them. On a switch it sets up the next workbench first and calls `Deactivated` of the old one after that.
- `QMainWindow.restoreState` pulls panels out of FreeCAD's overlay (by default the Tasks panel is in it).
- `getPointOnViewport` and `projectPointToLine` are off when the 3D view is taller than wide.

## Tests
They run in a FreeCAD nobody sees, with its own home folder, its own virtual screen (KWin without a monitor) and real
mouse events. Your settings and your open FreeCAD are not touched; it refuses to start next to another FreeCAD or with
less than 1.5 GB of free memory. Each takes 10 to 50 s (`test_restart.sh` starts FreeCAD six times):
```bash
tests/hidden_freecad.sh tests/test_model.py
```
```bash
tests/hidden_freecad.sh tests/test_mouse.py
```
```bash
tests/hidden_freecad.sh tests/test_joints.py
```
```bash
tests/hidden_freecad.sh tests/test_joint_mouse.py
```
```bash
tests/hidden_freecad.sh tests/test_closing.py
```
```bash
tests/hidden_freecad.sh tests/test_workbench.py
```
```bash
tests/test_restart.sh
```
```bash
tests/hidden_freecad.sh tests/test_quit.py
```
`TRYOUT_ARG=Gui::GestureNavigationStyle` with `test_mouse.py` tries another navigation style, `TRYOUT_ONLY=start,holes`
runs only some parts. The test model is built by the tests from boxes and cylinders and is saved only in a temporary folder.
`tests/make_pictures.py` makes the pictures in `screenshots/`. Needed besides FreeCAD: `kwin_wayland`, `Xwayland`, `libXtst`.

## Licence
LGPL-2.1-or-later, see [LICENSE](LICENSE).
