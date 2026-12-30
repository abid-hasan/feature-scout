"""Build a local implementation brief and a reviewable tracker draft from verified reports."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

import reports as rp
from android import Error, package_id


def key(name):
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def source(out, item):
    doc = (out / "apps" / (item["app"] + ".md")).read_text(encoding="utf8")
    pkg = re.search(r"^- Package: (\S+)$", doc, re.M)
    url = ""
    if pkg and pkg[1] != "Unresolved":
        url = "https://play.google.com/store/apps/details?id=" + package_id(pkg[1])
    return dict(ref=item["ref"], name=item["title"], url=url, screenshot=item["shot"],
                flow=[dict(frame, shot="apps/"+item["app"]+"/"+frame["shot"]) for frame in item["flow"]],
                observations=item["details"])


def build(out, plan, existing):
    if not isinstance(plan, dict) or not isinstance(plan.get("features"), list):
        raise Error("Expected a baseline and a features array.")
    baseline = rp.clean(plan.get("baseline"))
    if not isinstance(existing, list) or not all(isinstance(x, str) for x in existing):
        raise Error("Supply existing feature names as a JSON array.")
    names = {key(x) for x in existing}
    items = {f["ref"]: f for f in rp.collect(out)[1]}
    seen = set()
    draft, summary, details = [], [], []
    bn = plan.get("language") == "bn"
    def label(en, bangla):
        return bangla if bn else en
    statuses = {"present":"আছে", "missing":"নেই", "partial":"আংশিক", "unknown":"অনিশ্চিত",
                "uncompared":"তুলনা হয়নি"}
    for row in plan["features"]:
        if not isinstance(row, dict):
            raise Error("Expected a feature object.")
        name, build_note, finding = [rp.clean(row.get(k)) for k in ("name","build","finding")]
        ids, best, gap = row.get("members"), row.get("best"), row.get("gap")
        if not isinstance(ids, list) or not ids or best not in ids or gap not in statuses:
            raise Error("Check members, best and gap for " + name)
        for ref in ids:
            if not isinstance(ref, str) or ref not in items or ref in seen:
                raise Error("Unknown or repeated source ID " + str(ref))
            seen.add(ref)
        sources = [source(out, items[x]) for x in [best] + [x for x in ids if x != best]]
        main = sources[0]
        data = main["observations"]
        checks = row.get("qa")
        if not isinstance(checks, list) or not checks:
            raise Error("Missing manual acceptance checks for " + name)
        checks = [rp.clean(x) for x in checks]
        reason = ""
        if gap not in ("missing","partial"):
            reason = gap
        elif "Depth" in data or not main["url"]:
            reason = "incomplete evidence"
        elif key(name) in names or row.get("duplicate"):
            reason = "duplicate"
        names.add(key(name))
        status = statuses[gap] if bn else gap
        summary.append(f"- **{name}** ({status}) — {build_note} · [{best}]({main['screenshot']})")
        body = [build_note, "", "## " + label("Target", "বর্তমান অ্যাপ"), baseline, finding,
                "", "## " + label("Observed flow", "সোর্সে দেখা ধাপ")]
        for field, title in [("Summary","সারাংশ"),("Steps","ধাপ"),("Elements","কন্ট্রোল"),
                             ("States","অবস্থা"),("Defaults","শুরুতে"),("Dropdown options","অপশন"),
                             ("Popups","পপআপ"),("Access","প্রবেশ"),("Rules","নিয়ম"),("Motion","অ্যানিমেশন"),
                             ("Timing","সময়"),("Audio","অডিও"),("Haptics","কম্পন"),
                             ("Recovery","ত্রুটি ও পুনরায় চেষ্টা"),("Limits","সীমাবদ্ধতা"),("Depth","পরিধি")]:
            if field in data:
                body.append(f"- **{label(field,title)}** — {data[field]}")
        body += ["", "## " + label("Implementation", "ইমপ্লিমেন্টেশন"),
                 rp.clean(row.get("spec"),12000), "", "## " + label("Manual QA","ম্যানুয়াল যাচাই")]
        body += ["- [ ] " + x for x in checks]
        body += ["", "## " + label("Sources","সোর্স")]
        for s in sources:
            body.append(f"- [{s['name']}]({s['url']}) · {s['ref']}" if s["url"] else "- " + s["ref"])
        details.extend(["## " + name, "", *[line.replace("## ", "### ", 1) if line.startswith("## ") else line for line in body], ""])
        for s in sources:
            details.append(f"- [{s['ref']}]({s['screenshot']})")
            for n, frame in enumerate(s["flow"], 1):
                details.extend(["", f"{n}. {frame['caption']}", "", f"![{frame['stage']}]({frame['shot']})"])
            if "Depth" in s["observations"]:
                details.append(label("Incomplete screen flow", "সব ধাপের ছবি পাওয়া যায়নি"))
            if "Clip" in s["observations"]:
                details.append("- " + s["observations"]["Clip"].replace("](", "](apps/", 1))
        details.append("")
        draft.append(dict(name=name, build=build_note, gap=gap, category=row.get("category",""),
                          hold=reason, sources=sources, content="\n".join(body)))
    if seen != set(items):
        raise Error("Unaccounted IDs: " + ", ".join(sorted(set(items)-seen)))
    rp.write(out/"HANDOFF.md", "\n".join(["# " + label("Feature summary","ফিচার সারাংশ"),
                                         baseline, "", *summary, "", *details]))
    rp.write(out/"tracker-draft.json", json.dumps(draft, ensure_ascii=False, indent=2))
    print(f"{len(draft)} groups, {sum(not r['hold'] for r in draft)} candidates. Local files only.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--existing", type=Path)
    args = parser.parse_args()
    try:
        build(args.out, read(args.plan), read(args.existing) if args.existing else [])
    except (Error, ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
