"""Durable app journals, evidence checks and portable Markdown/CSV aggregation."""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

from android import Error, package_id

LEGACY = ["Facts", "Screen map", "Features", "Content inventory", "Games and activities",
            "Parental gate and parent area", "Plans and prices", "Onboarding", "Sound and music",
            "Ads or upsell in child screens", "UI ideas worth noting", "Problems", "Not reached"]
SECTIONS = LEGACY[:-1] + ["Guessed", "Not reached"]
AREAS = ["onboarding", "home and top-level sections", "one example per activity type",
         "parent area, settings and profiles", "plans and prices"]
FIELDS = ["Steps", "Elements", "States", "Dropdown options", "Popups", "Access", "Screenshot"]
DETAILS = ("summary", "rules", "motion", "timing", "audio", "haptics", "recovery", "limits")
MISSING = "Not observed."
PNG = b"\x89PNG\r\n\x1a\n"


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def clean(value, maximum=3000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise Error(f"Expected nonempty text up to {maximum} characters.")
    return " ".join(value.split())


def slug_id(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,119}", value or ""):
        raise Error("Invalid slug. Use lowercase letters, digits, dot, dash or underscore.")
    return value


def slug_for(value):
    s = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not s or not value.isascii():
        s = (s[:90] + "-" if s else "app-") + hashlib.sha256(value.encode()).hexdigest()[:12]
    return slug_id(s[:120])


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode() if isinstance(content, str) else content
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


@contextlib.contextmanager
def lock(path, blocking=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            raise Error(f"Already in use: {path.name}") from None
        yield


def state_path(out, slug):
    return out / ".scout" / slug_id(slug) / "state.json"


def load(out, slug):
    path = state_path(out, slug)
    if not path.exists():
        raise Error("No session for this slug. Run start first.")
    return json.loads(path.read_text(encoding="utf8"))


def new(slug, name, pkg, serial, minutes, steps):
    if not (0 < minutes <= 1440 and 1 <= steps <= 5000):
        raise Error("Use 0–1440 minutes (exclusive of zero) and 1–5000 steps.")
    s = dict(slug=slug_id(slug), name=clean(name, 150), package=package_id(pkg) if pkg else "",
                device=serial, version="Unknown", date=now(), started=time.time(),
                seconds=minutes*60, limit=steps, steps=0, previous=0, phase="active",
                features=[], screens=[], notes={}, covered=[], visits=[], deep="", owned=False)
    import checklist
    checklist.seed(s)
    return s


def elapsed(s):
    end = s.get("ended", time.time())
    if s.get("prep_started") and not s.get("prep_done"):
        end = min(end, s["prep_started"])
    return max(0, min(s["seconds"], end-s["started"]))


def remaining(s):
    return max(0, s["seconds"] - elapsed(s))


def end(s, phase, reason):
    if s["phase"] == "active":
        s.update(phase=phase, ended=time.time(), reason=clean(reason))


def budget(s):
    if s["phase"] != "active":
        raise Error("Session is " + s["phase"])
    if remaining(s) <= 0 or s["steps"] >= s["limit"]:
        end(s, "budget", "Exploration budget reached.")
        raise Error("Budget reached. Evidence saved; use finish or start --deep.")


def resume(s, area, minutes, steps):
    if s["phase"] == "active" and remaining(s) > 0:
        raise Error("An active pass already exists.")
    previous = elapsed(s) + s["previous"]
    if not 0 < minutes <= 1440 or not 1 <= steps <= 5000:
        raise Error("Invalid budget.")
    s.setdefault("history", []).append({
        "date": dt.datetime.fromtimestamp(s["started"]).astimezone().isoformat(timespec="minutes"),
        "area": s["deep"] or "breadth", "phase": s["phase"], "reason": s.get("reason", "Pass ended."),
        "device": s["device"], "version": s["version"], "minutes": round(elapsed(s)/60, 1),
    })
    s.update(previous=previous, started=time.time(), deep=clean(area, 200), phase="active",
             steps=0, seconds=minutes*60, limit=steps)
    for key in ("ended", "reason", "last", "restarted", "pending_target"):
        s.pop(key, None)


def screenshot_path(out, slug, filename):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,100}\.png", filename or ""):
        raise Error("Use a screenshot filename from this app, e.g. home.png.")
    folder = out / "apps" / slug_id(slug)
    path = folder / filename
    if folder.is_symlink() or path.is_symlink() or path.resolve().parent != folder.resolve():
        raise Error("Invalid screenshot path.")
    return path


def check_image(path):
    try:
        with path.open("rb") as f:
            if f.read(16) == PNG + b"\0\0\0\rIHDR":
                f.seek(-12, 2)
                if f.read(12) == b"\0\0\0\0IEND\xaeB`\x82":
                    return
    except OSError:
        pass
    raise Error(f"Missing or invalid PNG: {path}")


def flow_frames(out, slug, frames):
    """Validate ordered in-app evidence, including portable reports."""
    if not isinstance(frames, list):
        raise Error("flow must be an ordered array of {stage,shot,caption}.")
    result, seen = [], set()
    for frame in frames:
        if not isinstance(frame, dict) or frame.get("stage") not in (
                "inside", "action", "result", "alternate", "retry", "return"):
            raise Error("Invalid flow stage. Exclude launchers, store images and menu tiles.")
        name = clean(frame.get("shot"), 105)
        path = screenshot_path(out, slug, name)
        check_image(path)
        fingerprint = hashlib.sha256(path.read_bytes()).digest()
        if fingerprint in seen:
            raise Error("Duplicate flow screenshot. Capture the changed state.")
        seen.add(fingerprint)
        result.append(dict(stage=frame["stage"], shot=name, caption=clean(frame.get("caption"), 500)))
    return result


def flow_complete(frames):
    stages = [f["stage"] for f in frames]
    return (stages[:1] == ["inside"] and "action" in stages
            and "result" in stages[stages.index("action")+1:])


def log_feature(s, out, obj):
    if not isinstance(obj, dict):
        raise Error("feature expects a JSON object.")
    feature = {"name": clean(obj.get("name"), 150)}
    actions = obj.get("steps")
    if not isinstance(actions, list) or not 1 <= len(actions) <= 35:
        raise Error("steps must be a nonempty JSON array (up to 35 steps).")
    feature["steps"] = [clean(v) for v in actions]
    for k in ("elements", "states", "access", "screenshot"):
        feature[k] = clean(obj.get(k))
    for k in ("dropdown", "popups"):
        feature[k] = clean(obj.get(k, MISSING))
    feature["defaults"] = clean(obj.get("defaults",MISSING))
    check_image(screenshot_path(out, s["slug"], feature["screenshot"]))
    for key in DETAILS:
        if key in obj:
            feature[key] = clean(obj[key])
    if "clip" in obj:
        label = clean(obj["clip"], 65)
        if not any(c["name"] == label and c.get("file") for c in s.get("clips", [])):
            raise Error("Use a saved clip label.")
        feature["clip"] = label
    feature["depth"] = obj.get("depth", "seen")
    if feature["depth"] not in ("seen","partial"):
        raise Error("Use depth seen or partial.")
    frames = flow_frames(out, s["slug"], obj.get("flow", []))
    feature["flow"] = frames
    if frames:
        feature["screenshot"] = frames[0]["shot"]
    if not flow_complete(frames) or obj.get("reviewed") is not True:
        feature["depth"] = "partial"
    if "id" in obj:
        prior = next((f for f in s["features"] if f["id"] == obj["id"]), None)
        if not prior:
            raise Error("Unknown feature ID.")
        feature["id"] = prior["id"]
        prior.update(feature)
    else:
        feature["id"] = f"F{len(s['features'])+1:03d}"
        s["features"].append(feature)
    return feature["id"]


def render(s):
    import coverage_map as coverage
    import checklist
    slug = s["slug"]
    parts = [f"# {s['name']}\n"]
    sections = {k: [] for k in SECTIONS}
    device = " · ".join(filter(None, (s["device"], s.get("model"), "API " + s["api"] if s.get("api") else "",
                                      s.get("first_frame"))))
    sections["Facts"] = [f"- {k}: {v}" for k, v in [
        ("Package", s["package"] or "Unresolved"), ("Version", s["version"]),
        ("Date", s["date"]), ("Device", device),
        ("Time used", f"{(s['previous']+elapsed(s))/60:.1f} min"),
        ("Coverage", s["phase"] + " · " + (", ".join(s["covered"]) or "No areas marked covered"))]]
    if s["deep"]:
        sections["Facts"].append("- Latest deep pass: " + s["deep"])
    if "prep_seconds" in s:
        sections["Facts"].append(f"- Prelaunch checklist: {s['prep_seconds']:.0f}s outside the device budget")
    if "expected" in s or "pages" in s:
        sections["Facts"].append(f"- Controls: {coverage.count(s)} · [coverage]({slug}/coverage.md) · [expected]({slug}/expected.md)")
    for e in s.get("expected",[]):
        if not e.get("shot"):
            sections["Not reached"].append(f"- {e['id']} {e['name']} — {checklist.reason(s,e)}")
    for page in s.get("pages",[]):
        if not page.get("alias"):
            gaps=coverage.depth_gaps(page)
            if gaps:
                sections["Not reached"].append(f"- {page['id']} {page['name']} — "+", ".join(gaps))
    for original, marked in s.get("marks",[]):
        sections["Screen map"].append(f"- Evidence copy: [marked]({slug}/{marked}) · [original]({slug}/{original})")
    for clip in s.get("clips",[]):
        if clip.get("file"):
            sections["Screen map"].append(f"- Motion: [{clip['name']}]({slug}/{clip['file']})")
            if clip.get("preview"):
                sections["Screen map"].append(f"- Preview: [GIF]({slug}/{clip['preview']})")
    for p in s.get("history", []):
        sections["Facts"].append(f"- Earlier pass: {p['date']} · {p['area']} · {p['device']} · "
                                 f"v{p['version']} · {p['minutes']} min · {p['phase']} · {p['reason']}")
    for item in s["screens"]:
        sections["Screen map"].append(f"- {item['name']} — {item['route']} · [screen]({slug}/{item['shot']})")
    for f in s["features"]:
        parts_f = [f"### {f['id']} — {f['name']}", "",
                   "- Steps: " + " ".join(f"{i}. {v}" for i, v in enumerate(f["steps"], 1))]
        if f.get("summary"):
            parts_f.insert(2, "- Summary: " + f["summary"])
        for key in DETAILS[1:]:
            if key in f:
                parts_f.append(f"- {key.title()}: {f[key]}")
        if f.get("clip"):
            clip = next(c for c in s["clips"] if c["name"] == f["clip"])
            parts_f.append(f"- Clip: [motion]({slug}/{clip['file']})")
        for title, key in zip(FIELDS[1:-1], ("elements", "states", "dropdown", "popups", "access")):
            parts_f.append(f"- {title}: {f[key]}")
        if "defaults" in f:
            parts_f.append("- Defaults: " + f["defaults"])
        parts_f.append(f"- Screenshot: [evidence]({slug}/{f['screenshot']})")
        for n, frame in enumerate(f.get("flow", []), 1):
            parts_f.append(f"- Frame {n}: [{frame['stage']}]({slug}/{frame['shot']}) {frame['caption']}")
        if f.get("depth") == "partial" or not flow_complete(f.get("flow", [])):
            parts_f.append("- Depth: Not fully seen.")
            sections["Not reached"].append(f"- {f['id']} {f['name']} — not fully seen.")
        sections["Features"].append("\n".join(parts_f) + "\n")
    for title, notes in s["notes"].items():
        for note in notes:
            if note.startswith("Inferred:") and title!="Guessed":
                sections["Guessed"].append(f"- {title} · {note}")
            else:
                sections[title].append("- " + note)
    sections["Not reached"].extend("- " + a for a in AREAS if a not in s["covered"])
    if s.get("reason"):
        sections["Not reached"].append("- Pass ended: " + s["reason"])
    for title in SECTIONS:
        body = "\n".join(sections[title]) or MISSING
        parts.extend([f"## {title}", "", body, ""])
    doc = "\n".join(parts)
    if s.get("decisions") or s.get("omitted_expected"):
        import evidence
        doc = evidence.apply(doc,s.get("decisions",{}),s.get("omitted_expected",[]))
    return doc


def save(out, s):
    if not (out/"learning/misses.md").exists():
        import evidence
        evidence.learning_file(out)
    if "expected" in s or "pages" in s:
        import checklist
        import coverage_map as coverage
        folder = screenshot_path(out,s["slug"],"preview.png").parent
        write(folder/"expected.md",checklist.markdown(s))
        write(folder/"coverage.md",coverage.markdown(s))
    write(state_path(out, s["slug"]), json.dumps(s, ensure_ascii=False, indent=2))
    write(out / "apps" / (s["slug"] + ".md"), render(s))


def validate(path, doc=None):
    slug = slug_id(path.stem)
    if doc is None:
        doc = path.read_text(encoding="utf8")
    chunks = re.split(r"^## (.+)$", doc, flags=re.M)
    title = re.match(r"^# ([^\n]+)", doc)
    if not title:
        raise Error(f"{slug}: missing app title.")
    if chunks[1::2] not in (SECTIONS,LEGACY):
        raise Error(f"{slug}: required headings missing, duplicated or out of order.")
    sections = dict(zip(chunks[1::2], chunks[2::2]))
    if any(not body.strip() for body in sections.values()):
        raise Error(f"{slug}: empty report section.")
    for field in ("Package", "Version", "Date", "Device", "Time used", "Coverage"):
        if not re.search(r"^- " + field + r": \S", sections["Facts"], re.M):
            raise Error(f"{slug}: missing fact {field}.")
    for ref in re.findall(r"\]\(([^)\n]+)\)", doc):
        if ".png" in ref.lower():
            if not ref.startswith(slug + "/"):
                raise Error(f"{slug}: screenshot outside app folder.")
            check_image(screenshot_path(path.parent.parent, slug, ref[len(slug)+1:]))
        elif ref.endswith((".mp4",".gif","/coverage.md","/expected.md")):
            if not re.fullmatch(re.escape(slug)+r"/[a-z0-9_-]+\.(?:mp4|gif|md)",ref) or not (path.parent/ref).is_file():
                raise Error(f"{slug}: missing or invalid evidence link {ref}.")
    expected=path.parent/slug/"expected.md"
    if expected.exists():
        for shot in re.findall(r"\[screenshot\]\(([^)]+)\)",expected.read_text(encoding="utf8")):
            check_image(screenshot_path(path.parent.parent,slug,shot))
    body = sections["Features"].strip()
    matches = re.split(r"^### (F\d{3,}) — (.+)$", body, flags=re.M)
    if len(matches) == 1:
        if body != MISSING or (sections.get("Guessed",MISSING)==MISSING and any(re.match(r"- Coverage: finished\b", line) for line in sections["Facts"].splitlines())):
            raise Error(f"{slug}: no feature entries.")
        return []
    if matches[0].strip():
        raise Error(f"{slug}: malformed feature entry.")
    features = []
    seen = set()
    for ident, name, block in zip(matches[1::3], matches[2::3], matches[3::3]):
        fields = dict(re.findall(r"^- ([\w ]+): (.+)$", block, flags=re.M))
        if ident in seen or not name.strip() or not all(fields.get(k, "").strip() for k in FIELDS):
            raise Error(f"{slug}/{ident}: duplicate ID or empty feature field.")
        if not re.match(r"1\. \S", fields["Steps"]):
            raise Error(f"{slug}/{ident}: missing numbered steps.")
        shot = re.fullmatch(r"\[evidence\]\(([^)]+)\)", fields["Screenshot"])
        if not shot or not shot[1].startswith(slug + "/"):
            raise Error(f"{slug}/{ident}: missing app screenshot.")
        check_image(screenshot_path(path.parent.parent, slug, shot[1][len(slug)+1:]))
        frames = []
        for line in block.splitlines():
            if not line.startswith("- Frame "):
                continue
            m = re.fullmatch(r"- Frame (\d+): \[([a-z]+)\]\(([^)]+)\) (.+)", line)
            if not m or int(m[1]) != len(frames)+1 or not m[3].startswith(slug+"/"):
                raise Error(f"{slug}/{ident}: invalid evidence sequence.")
            frames.append(dict(stage=m[2], shot=m[3][len(slug)+1:], caption=m[4]))
        frames = flow_frames(path.parent.parent, slug, frames)
        if frames and slug + "/" + frames[0]["shot"] != shot[1]:
            raise Error(f"{slug}/{ident}: first frame must be the feature screenshot.")
        if not flow_complete(frames):
            fields["Depth"] = "Incomplete flow evidence."
        seen.add(ident)
        features.append(dict(ref=slug+"/"+ident, app=slug, title=title[1], name=name.strip(),
                             flow=frames, details=fields, shot="apps/"+shot[1], note=fields["Steps"], states=fields["States"],
                             elements=fields["Elements"], access=fields["Access"],defaults=fields.get("Defaults",MISSING)))
    return features


def collect(out):
    paths = sorted((out / "apps").glob("*.md"))
    if not paths:
        raise Error("No apps/*.md reports to merge.")
    return paths, [f for path in paths for f in validate(path)]


def merge(out, mapping):
    paths, items = collect(out)
    by_ref = {f["ref"]: f for f in items}
    if mapping:
        groups = json.loads(Path(mapping).read_text(encoding="utf8"))
        if not isinstance(groups, list):
            raise Error("Group map must be an array.")
    else:
        buckets = {}
        for f in items:
            key = " ".join(unicodedata.normalize("NFKC", f["name"]).casefold().split())
            g = buckets.setdefault(key, dict(name=f["name"], members=[], best=f["ref"], build=f["note"]))
            g["members"].append(f["ref"])
            old = by_ref[g["best"]]
            if len(f["note"]) > len(old["note"]):
                g.update(best=f["ref"], build=f["note"])
        groups = list(buckets.values())
    rows, used = [], set()
    for g in groups:
        if not isinstance(g, dict) or not isinstance(g.get("members"), list) or not g["members"]:
            raise Error("Every group needs members.")
        ids = g["members"]
        if any(not isinstance(i, str) or i not in by_ref or i in used for i in ids) or len(set(ids)) != len(ids):
            raise Error("Unknown or repeated source feature: " + str(ids))
        if g.get("best") not in ids:
            raise Error("Best example must be a member of its group.")
        best = by_ref[g["best"]]
        apps = {by_ref[i]["app"]: by_ref[i]["title"] for i in ids}
        rows.append((clean(g.get("name")), len(apps), ", ".join(apps[key] for key in sorted(apps)), best["ref"],
                     best["shot"], clean(g.get("build"), 12000), ", ".join(ids)))
        used.update(ids)
    if used != set(by_ref):
        raise Error("Ungrouped: " + ", ".join(sorted(set(by_ref)-used)))
    rows.sort(key=lambda r: (-r[1], r[0].casefold()))
    lines = ["# Master features", "", f"{len(paths)} app reports · {len(items)} source features · {len(rows)} groups.", ""]
    lines.append("Grouping: reviewed source mapping." if mapping else
                 "Grouping: exact feature names. Review similar behaviours with different names.")
    covered = {f["app"] for f in items}
    for p in paths:
        folder=p.parent/p.stem
        if (folder/"verification-status.md").is_file():
            lines.append(f"- Evidence review incomplete: [{p.stem}](apps/{p.stem}/verification-status.md)")
        elif (folder/"verification.md").is_file():
            lines.append(f"- Evidence review: [{p.stem}](apps/{p.stem}/verification.md)")
        _, _, guessed = p.read_text(encoding="utf8").partition("\n## Guessed\n")
        for ident in re.findall(r"^- (F\d+) ·",guessed.split("\n## ",1)[0],re.M):
            lines.append(f"- Excluded from build list after evidence review: [{p.stem}/{ident}](apps/{p.name}) · Guessed")
        if p.stem not in covered:
            lines.append(f"- No observed features: [{p.stem}](apps/{p.name})")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("Feature", "App count", "Apps", "Best example", "Screenshot", "Build notes", "Source IDs"))
    for name, count, apps, best, shot, note, members in rows:
        lines.extend(["", f"- [ ] **{name}** · {count} app(s): {apps}", f"  - Build: {note}",
                      f"  - Best example: [{best}]({shot})", f"  - Sources: {members}"])
        row = (name, count, apps, best, shot, note, members)
        writer.writerow([("'" + x if isinstance(x, str) and x.startswith(("=", "+", "-", "@")) else x) for x in row])
    write(out / "MASTER-FEATURES.csv", stream.getvalue())
    write(out / "MASTER-FEATURES.md", "\n".join(lines) + "\n")
    return f"{len(paths)} apps · {len(items)} features → {len(rows)} groups · {out}/MASTER-FEATURES.md + CSV"
