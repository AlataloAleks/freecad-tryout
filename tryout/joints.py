# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints in <model name>.joints.json next to the model. Plain JSON, easy to write by hand:

{"format": "tryout-joints", "version": 1, "joints": [
  {"name": "Knee", "group": "Left leg", "kind": "turning",
   "point": [0, 20, 100], "direction": [1, 0, 0],
   "limits": [0, 140], "start": 30,
   "parts": ["Shin", "Foot"], "parent": "Hip"}]}

kind       turning (degrees) or sliding (mm)
point      a point on the axis, direction: along it. Turning goes right-handed about it.
within     optional: a part. Point and direction are then in that part's own axes, so
           they stay right when the part gets another place in the model.
           Without it they are in the model's axes.
start      the number that belongs to the position as drawn in the model
parts      what this joint moves. "Link/Part" is a part inside a linked file. Parts of
           other joints that have this one as parent come along by themselves.
parent     the joint that carries this one
Unknown entries are kept as they are.
"""
import FreeCAD as App

from . import layouts, parts

KINDS = ("turning", "sliding")


def _numbers(raw, word, n):
    v = raw.get(word)
    if not isinstance(v, (list, tuple)) or len(v) != n or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        raise ValueError('"%s" must be %d numbers' % (word, n))
    return [float(x) for x in v]


class Joint:
    def __init__(self, raw):
        """Raises ValueError with a text for the user."""
        self.name = raw["name"]
        self.group = str(raw.get("group") or "")
        self.kind = raw.get("kind", "turning")
        if self.kind not in KINDS:
            raise ValueError('"kind" must be turning or sliding')
        self.point = App.Vector(*_numbers(raw, "point", 3))
        self.direction = App.Vector(*_numbers(raw, "direction", 3))
        if self.direction.Length < 1e-9:
            raise ValueError('"direction" has no length')
        self.direction.normalize()
        self.low, self.high = _numbers(raw, "limits", 2)
        self.start = _numbers({"start": [raw.get("start", 0)]}, "start", 1)[0]
        if not self.low < self.high:
            raise ValueError("the first limit must be lower than the second")
        if not self.low <= self.start <= self.high:
            raise ValueError('"start" is outside the limits')
        p = raw.get("parts")
        if not isinstance(p, list) or not all(isinstance(x, str) for x in p):
            raise ValueError('"parts" must be a list of names')
        self.parts = p
        self.parent = raw.get("parent") or None
        self.within = raw.get("within") or None

    unit = property(lambda self: "°" if self.kind == "turning" else " mm")

    def clamp(self, value):
        return max(self.low, min(self.high, float(value)))


class Rig:
    """The joints of one document, ready to use. Reads the model, changes nothing."""

    def __init__(self, engine, raw_joints):
        self.joints = {}   # name: Joint, in the order of the file
        self.notes = []    # what could not be used, for the user
        self.missing = []  # names of parts that are not in the model
        doc = engine.doc
        for raw in raw_joints:
            name = raw["name"]
            try:
                if name in self.joints:
                    raise ValueError("there are two joints with this name")
                self.joints[name] = Joint(raw)
            except ValueError as e:
                self.notes.append("Joint %s is left out: %s." % (name, e))
        for j in self.joints.values():
            if j.parent and j.parent not in self.joints:
                self.notes.append("%s: there is no joint %s to move with." % (j.name, j.parent))
                j.parent = None
        for j in self.joints.values():
            if j.name in self._chain(j.parent):
                self.notes.append("%s: moves with itself, in a circle." % j.name)
                j.parent = None
        self.order = sorted(self.joints, key=lambda n: len(self._chain(n)))
        owner, same = {}, {}
        for name in self.order:  # parents first, so the joint furthest down the chain gets the part
            for key in self._expand(doc, self.joints[name].parts):
                o, index = parts.find(doc, key)
                spot = (o.Document.Name, o.Name, index)
                if same.setdefault(spot, key) != key:
                    self.notes.append("%s: %s is the same part as %s." % (name, key, same[spot]))
                elif key in owner and owner[key] not in self._chain(name):
                    self.notes.append("%s: %s already belongs to %s." % (name, key, owner[key]))
                else:
                    owner[key] = name
        for j in list(self.joints.values()):
            if j.within and not parts.exists(doc, j.within):
                self._miss(j.within)
                owner = {k: n for k, n in owner.items() if j.name not in self._chain(n)}
        used = {n for name in owner.values() for n in self._chain(name)}
        self.joints = {n: j for n, j in self.joints.items() if n in used}
        self.order = [n for n in self.order if n in used]
        self.axes, self.seats = {}, {}
        for n in self.order:
            j = self.joints[n]
            w = engine.place_of(j.within, True) if j.within else App.Placement()
            self.axes[n] = (w.multVec(j.point), w.Rotation.multVec(j.direction))
        for key, name in owner.items():
            up = next((owner[c] for c in parts.carriers(doc, key) if c in owner), None)
            f = engine.frame(key, True)
            # what turns this part relative to the thing that carries it
            between = set(self._chain(name)) ^ set(self._chain(up))
            self.seats[key] = (f, f.inverse(), name, up, between)
        if self.missing:
            m = self.missing
            self.notes.append("Not in the model: " + ", ".join(m[:4]) + (" and %d more" % (len(m) - 4) if len(m) > 4 else "") + ".")

    def _chain(self, name):
        """This joint, its parent, the parent's parent ..."""
        out = []
        while name and name not in out:
            out.append(name)
            name = self.joints[name].parent
        return out

    def _miss(self, key):
        if key not in self.missing:
            self.missing.append(key)

    def _expand(self, doc, names):
        out = []
        for n in names:
            o, index = parts.find(doc, n)
            if o is None:
                self._miss(n)
                continue
            link, slash, _ = n.rpartition("/")
            out += [n] if index is not None else [link + slash + k for k in parts.members(o)]
        return parts.without_nested(doc, out)

    def documents(self, doc):
        """Names of the documents whose parts these joints move."""
        return {parts.find(doc, k)[0].Document.Name for k in self.seats if parts.exists(doc, k)}

    def value(self, values, name):
        j = self.joints[name]
        return j.clamp(values.get(name, j.start))

    def displacements(self, values):
        """{part key: displacement in the frame of what carries it}"""
        off = {n: self.value(values, n) - self.joints[n].start for n in self.order}
        turned = {n for n, d in off.items() if abs(d) > 1e-9}
        if not turned:
            return {}
        world = {None: App.Placement()}
        for n in self.order:
            j, (point, direction) = self.joints[n], self.axes[n]
            if n not in turned:
                own = App.Placement()
            elif j.kind == "turning":
                own = App.Placement(App.Vector(), App.Rotation(direction, off[n]), point)
            else:
                own = App.Placement(direction * off[n], App.Rotation())
            world[n] = world[j.parent].multiply(own)
        out = {}
        for key, (f, back, name, up, between) in self.seats.items():
            if turned & between:
                out[key] = back.multiply(world[up].inverse()).multiply(world[name]).multiply(f)
        return out


def load(path):
    return layouts.load(path, "joints")


def find(data, name):
    return next((x for x in data["joints"] if x["name"] == name), None)


def change(data, old_name, raw):
    """Put a new or changed joint into the file's data. Children follow a new name."""
    name = raw["name"] = raw["name"].strip()
    if not name:
        raise layouts.LayoutError("Give the joint a name.")
    if name != old_name and find(data, name):
        raise layouts.LayoutError("There is already a joint called %s." % name)
    try:
        Joint(raw)
    except ValueError as e:
        raise layouts.LayoutError("%s: %s." % (name, e))
    up, by_name = raw.get("parent"), {x["name"]: x.get("parent") for x in data["joints"]}
    seen = set()
    while up and up not in seen:
        if up == old_name:
            raise layouts.LayoutError("%s cannot move with a joint that it carries itself." % name)
        seen.add(up)
        up = by_name.get(up)
    old = find(data, old_name) if old_name else None
    if old is None:
        data["joints"].append(raw)
    else:
        for word in ("within", "parent", "group"):
            if not raw.get(word):
                old.pop(word, None)
        old.update({k: v for k, v in raw.items() if v or k not in ("within", "parent", "group")})
        for x in data["joints"]:
            if x.get("parent") == old_name:
                x["parent"] = name


def remove(data, name):
    """Take a joint out; what it carried moves with its parent from now on."""
    gone = find(data, name)
    data["joints"] = [x for x in data["joints"] if x is not gone]
    for x in data["joints"]:
        if x.get("parent") == name:
            if gone.get("parent"):
                x["parent"] = gone["parent"]
            else:
                x.pop("parent")
