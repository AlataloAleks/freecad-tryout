# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which "part" does a person mean? Only reads the document.

A part is named by a key: the object's internal name ("Bracket001"), or name#index
for one piece of a link array ("Screws#2"). Groups without a placement
(App::DocumentObjectGroup) are never a key: they are replaced by their members.
"""


def split(key):
    name, _, index = key.partition("#")
    return name, (int(index) if index else None)


def is_plain_group(o):
    return o.isDerivedFrom("App::DocumentObjectGroup")


def is_container(o):
    return is_plain_group(o) or o.isDerivedFrom("App::Part")


def is_array(o):
    return bool(getattr(o, "ElementCount", 0)) and o.isDerivedFrom("App::Link")


def _plain_parent(o):
    for p in o.InList:
        if is_plain_group(p) and o in p.Group:
            return p
    return None


def geo_parents(o):
    """The App::Part (or similar) objects that carry this object, nearest first."""
    out, p = [], o.getParentGeoFeatureGroup()
    while p is not None and p not in out:
        out.append(p)
        p = p.getParentGeoFeatureGroup()
    return out


def is_thing(o):
    """Something to see and grab: not a sheet, an origin plane or a feature of a body."""
    if o.isDerivedFrom("App::LinkElement") or is_container(o) or o.ViewObject is None:
        return False
    if o.isDerivedFrom("App::Link"):
        return True
    if any(p.isDerivedFrom("PartDesign::Body") for p in geo_parents(o)):
        return False
    # Ask for the names only: once o.Mesh has been read, FreeCAD 26.3 crashes when the
    # user quits (the mesh property frees its Python object without Python's lock).
    return o.isDerivedFrom("App::GeoFeature") and not o.isDerivedFrom("App::DatumElement") \
        and not {"Shape", "Mesh", "Points"}.isdisjoint(o.PropertiesList)


def key_of(top, sub=""):
    """Key for what FreeCAD's selection or picking gives; None for nothing useful.
    For a container picked in the tree this is the container's own name."""
    names, cur, path = sub.split(".")[:-1], top, ""
    while names and is_container(cur):
        path += names.pop(0) + "."
        nxt = top.getSubObject(path, 1)
        if nxt is None:
            break
        cur = nxt
    if is_array(cur) and names:
        n = names[0]
        if n.isdigit():
            return "%s#%d" % (cur.Name, int(n))
        for i, e in enumerate(cur.ElementList):
            if e.Name == n:
                return "%s#%d" % (cur.Name, i)
    if cur.isDerivedFrom("App::LinkElement"):
        for p in cur.InList:
            if is_array(p) and cur in p.ElementList:
                return "%s#%d" % (p.Name, p.ElementList.index(cur))
    for p in geo_parents(cur):
        if p.isDerivedFrom("PartDesign::Body"):
            cur = p
    return cur.Name if is_container(cur) or is_thing(cur) else None


def members(o):
    """Keys that must move together when this container moves."""
    if not is_plain_group(o):
        return [o.Name]
    out = []
    for m in o.Group:
        if is_container(m) or is_thing(m):
            out += [k for k in members(m) if k not in out]
    return out


def levels(doc, key):
    """[(label, [keys])] from the part itself to the biggest group around it."""
    name, index = split(key)
    o = doc.getObject(name)
    out = []
    if index is not None:
        out.append((label(doc, key), [key]))
    out.append((o.Label, members(o)))
    seen = {o.Name}
    while o is not None:
        p = _plain_parent(o) or o.getParentGeoFeatureGroup()
        if p is None or p.Name in seen:
            break
        seen.add(p.Name)
        out.append((p.Label, members(p)))
        o = p
    return out


def label(doc, key):
    name, index = split(key)
    o = doc.getObject(name)
    if o is None:
        return name
    return o.Label if index is None else "%s, piece %d of %d" % (o.Label, index + 1, o.ElementCount)


def selection_path(doc, key):
    """(top object name, sub name) for Gui.Selection."""
    name, index = split(key)
    o = doc.getObject(name)
    chain = [p.Name for p in reversed(geo_parents(o))] + [name]
    sub = "".join(n + "." for n in chain[1:])
    if index is not None:
        els = o.ElementList
        sub += (els[index].Name if index < len(els) else str(index)) + "."
    return chain[0], sub


def exists(doc, key):
    name, index = split(key)
    o = doc.getObject(name)
    return o is not None and (index is None or (is_array(o) and index < o.ElementCount))


def without_nested(doc, keys):
    """Drop parts that are carried by another part in the list anyway."""
    have, out = set(keys), []
    for k in keys:
        name, index = split(k)
        up = {p.Name for p in geo_parents(doc.getObject(name))} | ({name} if index is not None else set())
        if not up & have and k not in out:
            out.append(k)
    return out
