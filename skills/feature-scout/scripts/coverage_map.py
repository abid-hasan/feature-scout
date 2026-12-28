"""Observed screens, touch targets and the outcomes that count toward coverage."""
import hashlib
import re

from android import Error, similar


def labels_key(nodes):
    return tuple((n["role"], n["label"], "clickable" in n["flags"]) for n in nodes)


def signature(nodes):
    return hashlib.sha256(repr(labels_key(nodes)).encode()).hexdigest()


def screen(s, activity, nodes, frame, visual):
    pages = s.setdefault("pages", [])
    key = signature(nodes)
    sig = frame.signature()
    page = next((p for p in pages if p["activity"] == activity and p["key"] == key and
                 (not visual or similar(bytes.fromhex(p["sig"]), sig))), None)
    if not page:
        page = dict(id=f"S{len(pages)+1:03}", activity=activity, key=key, sig=sig.hex(),
                    name="", targets=[], visual=visual)
        pages.append(page)
    if page.get("alias"):
        page=next(p for p in pages if p["id"]==page["alias"])
    s["page"] = page["id"]
    visible=[]
    s["node_targets"]={}
    bindings = {}
    for number,n in enumerate(nodes,1):
        if "clickable" not in n["flags"]:
            continue
        label = n["label"] or n["role"]
        if not n["label"]:
            x, y, r, b = n["box"]
            label += f" at {(x+r)*50//frame.w}% {(y+b)*50//frame.h}%"
        # Same-labelled controls on a page retain their individual occurrence.
        key_n = (label, n["role"])
        bindings[key_n] = bindings.get(key_n, 0) + 1
        item=add(page, label, n["box"], f"{key_n!r}/{bindings[key_n]}", False)
        visible.append(item["id"])
        s["node_targets"][str(number)]=item["id"]
    # Manually placed targets belong to the captured geometry, including on rotation.
    for t in page["targets"]:
        if t.get("size")==[frame.w,frame.h] and t["key"].startswith("visual:") and similar(bytes.fromhex(t.get("sig","")),sig):
            visible.append(t["id"])
    s["visible_targets"]=visible
    pending = s.get("pending_target")
    if pending and pending["page"] != page["id"] and not visual and not pending.get("visual"):
        confirm(s, pending["id"], "Opened " + page["id"])
    return page


def add(page, label, box, key, main):
    t = next((t for t in page["targets"] if t["key"] == key), None)
    if t is None:
        t = dict(id=f"{page['id']}.T{len(page['targets'])+1:03}", key=key, name=label,
                 main=bool(re.search(r"\b(home|activities|games|library|parents?|settings|profile|menu|drawer|plans)\b", label, re.I)),
                 status="unopened", reason="")
        page["targets"].append(t)
    t.update(box=box, main=main or t["main"] or page.get("kind") in ("drawer","parent"))
    return t


def current(s):
    if not s.get("last"):
        raise Error("Read the current screen first.")
    return next(p for p in s["pages"] if p["id"] == s["page"])


def label_page(s, name):
    page = current(s)
    found = next((p for p in s["pages"] if p["name"] == name and p["activity"] == page["activity"]), None)
    if found and found is not page:
        # Only fold an unnamed transient frame before any targets are studied on it.
        if page["name"] or any(t["status"] != "unopened" for t in page["targets"]):
            raise Error("This screen has existing outcomes. Use its current ID.")
        for t in page["targets"]:
            item=add(found, t["name"], t["box"], t["key"], t["main"])
            if t["id"] in s.get("visible_targets",[]):
                s["visible_targets"].append(item["id"])
        page["alias"] = found["id"]
        s["page"] = found["id"]
        page = found
    page["name"] = name
    return page


def find(s, ident):
    for page in s.get("pages", []):
        for t in page["targets"]:
            if t["id"] == ident:
                return t
    raise Error("Unknown target ID.")


def attempt(s, point):
    page = current(s)
    x, y = point
    hits = [t for t in page["targets"] if t["id"] in s.get("visible_targets",[]) and
            t["box"][0] <= x < t["box"][2] and t["box"][1] <= y < t["box"][3]]
    s.pop("pending_target", None)
    if hits:
        t = min(hits, key=lambda t: ((t["box"][2]-t["box"][0])*(t["box"][3]-t["box"][1]),
                                     not t["key"].startswith("visual:")))
        s["pending_target"] = dict(id=t["id"], page=page["id"], visual=page["visual"])
        t["attempts"] = t.get("attempts", 0) + 1


def confirm(s, ident, reason):
    if s.get("pending_target", {}).get("id") != ident:
        raise Error("Only the most recent successfully targeted control can be confirmed.")
    find(s, ident).update(status="opened", reason=reason)
    s.pop("pending_target", None)


def rows(s):
    return [(p, t) for p in s.get("pages", []) if not p.get("alias") for t in p["targets"]]


def count(s):
    items = rows(s)
    n = sum(t["status"] != "unopened" for _, t in items)
    return f"{n} of {len(items)} opened or excused"


def depth_gaps(page):
    targets=page["targets"]
    if page.get("kind") in ("parent","drawer"):
        if not targets:
            return ["menu entries not yet inventoried"]
        return [t["name"] for t in targets if t["status"]=="unopened"]
    gaps=[]
    if page.get("kind")=="list":
        for role in ("first","add"):
            if role=="add" and page.get("no_add"):
                continue
            if not any(t["id"]==page.get(role) and t["status"]=="opened" for t in targets):
                gaps.append("first list item" if role=="first" else "Create/Add control")
    return gaps


def markdown(s):
    items = rows(s)
    lines = ["# Control coverage", "", count(s)]
    for state in ("unopened", "excused", "opened"):
        lines += ["", "## " + state.capitalize(), ""]
        selected = [(p,t) for p,t in items if t["status"] == state]
        for p, t in sorted(selected, key=lambda pair: (not pair[1]["main"], pair[1]["id"])):
            reason = " — " + t["reason"] if t["reason"] else ""
            priority = " [main]" if t["main"] else ""
            lines.append(f"- {t['id']}{priority} {p['name'] or p['activity']} > {t['name']}{reason}")
        if not selected:
            lines.append("None recorded.")
    for page in s.get("pages",[]):
        if page.get("kind") and not page.get("alias"):
            gaps=depth_gaps(page)
            line=", ".join(gaps) if gaps else "Required examples accounted for."
            lines.append(f"\n- Depth · {page['id']} {page['name']} ({page['kind']}) — {line}")
            if page.get("no_add"):
                lines.append("  - Create/Add not present: "+page["no_add"])
    return "\n".join(lines) + "\n"
