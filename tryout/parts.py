# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which "part" does a person mean? Only reads the document.

A part is named by a key: the object's internal name ("Bracket001"), or name#index
for one piece of a link array ("Screws#2"). Groups without a placement
(App::DocumentObjectGroup) are never a key: they are replaced by their members.

A part inside a linked file gets a deep key: "Robot/Leg" is the object Leg in the file
that the link Robot shows. Only joints use deep keys; for everything else the link is
one part.
"""


def split(key):
    name, _, index = key.partition("#")
    return name, (int(index) if index else None)


def target(o):
    """The group or App::Part that this link shows, or None."""
    if o is None or not o.isDerivedFrom("App::Link"):
        return None
    t = o.getLinkedObject(True)
    return t if t is not None and t != o and is_container(t) else None


def find(doc, key):
    """(object, index) for a key, also a deep one; (None, None) when it is not there."""
    holder, d = None, doc
    segments = key.split("/")
    for n, seg in enumerate(segments):
        name, index = split(seg)
        o = d.getObject(name)
        if o is None or (index is not None and not (is_array(o) and index < o.ElementCount)) \
                or (holder is not None and not _inside(holder, o)):
            return None, None
        if n == len(segments) - 1:
            return o, index
        holder = target(o)
        if holder is None or (is_array(o) and index is None) or abs(getattr(o, "Scale", 1) - 1) > 1e-9:
            return None, None
        d = holder.Document
    return None, None


def _inside(holder, o):
    seen = []
    while o is not None and o not in seen:
        if o == holder:
            return True
        seen.append(o)
        o = _plain_parent(o) or o.getParentGeoFeatureGroup()
    return False


def carriers(doc, key):
    """Keys of everything that carries this part along, nearest first."""
    o, index = find(doc, key)
    if o is None:
        return []
    link, slash, _ = key.rpartition("/")
    out = [link + slash + o.Name] if index is not None else []
    if not link:
        return out + [p.Name for p in geo_parents(o)]
    l = find(doc, link)[0]
    holder = target(l)
    if o != holder:
        for p in geo_parents(o):
            if p == holder or not _inside(holder, p):
                break
            out.append(link + "/" + p.Name)
        if l.LinkTransform and not is_plain_group(holder):
            out.append(link + "/" + holder.Name)
    return out + [link] + carriers(doc, link)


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


def deep_key(top, sub=""):
    """Like key_of, but goes on inside linked files."""
    names, cur, path, prefix = sub.split(".")[:-1], top, "", ""
    while True:
        key, link = prefix + cur.Name, target(cur)
        if is_array(cur) and names:
            n = names[0]
            index = int(n) if n.isdigit() else next((i for i, e in enumerate(cur.ElementList) if e.Name == n), None)
            if index is None:
                break
            path += names.pop(0) + "."
            key += "#%d" % index
        if not names or not (is_container(cur) or link):
            break
        nxt = top.getSubObject(path + names[0] + ".", 1)
        if nxt is None:
            break
        path += names.pop(0) + "."
        if link:
            prefix = key + "/"
        cur = nxt
    if cur.isDerivedFrom("App::LinkElement") or "#" in key.rpartition("/")[2]:
        return key if "/" in key else key_of(top, sub)
    for p in geo_parents(cur):
        if p.isDerivedFrom("PartDesign::Body"):
            cur = p
    return prefix + cur.Name if is_container(cur) or is_thing(cur) else None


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
    o, index = find(doc, key)
    link, slash, _ = key.rpartition("/")
    holder = target(find(doc, link)[0]) if link else None
    out = []
    if index is not None:
        out.append((label(doc, key), [key]))
    out.append((o.Label, [link + slash + k for k in members(o)]))
    seen = {o.Name}
    while o is not None:
        p = _plain_parent(o) or o.getParentGeoFeatureGroup()
        if p is None or p.Name in seen or p == holder:
            break
        seen.add(p.Name)
        out.append((p.Label, [link + slash + k for k in members(p)]))
        o = p
    return out + (levels(doc, link) if link else [])


def label(doc, key):
    o, index = find(doc, key)
    if o is None:
        return key
    return o.Label if index is None else "%s, piece %d of %d" % (o.Label, index + 1, o.ElementCount)


def selection_path(doc, key):
    """(top object name, sub name) for Gui.Selection."""
    o, index = find(doc, key)
    names = []
    if index is not None:
        els = o.ElementList
        names = [els[index].Name if index < len(els) else str(index)]
    link = key.rpartition("/")[0]
    if link:
        holder = target(find(doc, link)[0])
        up = [] if o == holder else [o]
        for p in geo_parents(o) if up else ():
            if p == holder or not _inside(holder, p):
                break
            up.append(p)
        top, sub = selection_path(doc, link)
    else:
        up = [o] + geo_parents(o)
        top, sub = up.pop().Name, ""
    return top, sub + "".join(n + "." for n in [p.Name for p in reversed(up)] + names)


def exists(doc, key):
    return find(doc, key)[0] is not None


def without_nested(doc, keys):
    """Drop parts that are carried by another part in the list anyway."""
    have, out = set(keys), []
    for k in keys:
        if k not in out and have.isdisjoint(carriers(doc, k)):
            out.append(k)
    return out
