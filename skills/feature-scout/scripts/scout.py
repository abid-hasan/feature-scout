#!/usr/bin/env python3
"""Bounded competitor research on a dedicated Android emulator or an approved phone."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import android as ad
import checklist
import coverage_map as coverage
import evidence
import media
import reports as rp
from android import Error

PERMISSIONS = {"com.android.permissioncontroller", "com.google.android.permissioncontroller",
               "com.android.packageinstaller"}
DANGER = re.compile(r"\b(buy|purchase|subscribe|trial|checkout|pay now|confirm payment|redeem|"
                    r"sign[ -]?(?:in|up)|log[ -]?in|register|create (?:an? )?account|"
                    r"send|share|post|publish|invite|captcha|restore purchases|email us|order now|"
                    r"sponsored|watch (?:an? )?ad|install now|continue with (?:google|facebook|apple)|"
                    r"delete|erase|factory reset|uninstall)\b|কিনুন|সাইন ইন|পেমেন্ট|পাঠান", re.I)
LOGIN = re.compile(r"\b(sign[ -]?(?:in|up)|log[ -]?in|register|create (?:an? |your )?account|google|get started)\b|সাইন ইন", re.I)
MONEY = re.compile(r"\b(buy|purchase|subscribe|trial|checkout|pay|payment|redeem|order|facebook|apple)\b|কিনুন|পেমেন্ট", re.I)
SENSITIVE = re.compile(r"\b(password|credit card|card number|billing address|captcha|"
                       r"verify you are human|verification code|payment method|forgot password|"
                       r"enter your (?:email|phone number)|add a payment method|"
                       r"continue (?:as|with) (?:google|facebook|apple))\b", re.I)
PROTECTED_ACTIVITY = re.compile(r"ResolverActivity|ChooserActivity|GrantCredentialsPermission|"
                                r"ConfirmDeviceCredential|PaymentActivity|BillingActivity|AccountPicker", re.I)
LAUNCHERS = {"com.android.launcher3", "com.google.android.apps.nexuslauncher"}
ACTIONS = {"open", "screen", "screenshot", "tap", "signin", "swipe", "drag", "trace", "hold", "back", "type",
           "expected","coverage","target","page","excuse","opened","restart","mark","clip",
           "wait", "log", "status", "finish", "permission"}
MUTATIONS = {"tap", "signin", "swipe", "drag", "trace", "hold", "back", "type", "permission", "open","restart","clip"}


def base_parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=os.environ.get("SCOUT_OUT"))
    p.add_argument("--device", default=os.getenv("SCOUT_DEVICE"))
    p.add_argument("--allow-phone", action="store_true", help="the operator chose this connected phone")
    p.add_argument("--slug", default=os.getenv("SCOUT_SLUG"))
    subs = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("devices", "avds", "doctor", "shutdown", "screen", "back", "status", "open", "reset", "uninstall"):
        subs.add_parser(cmd)
    b = subs.add_parser("boot")
    b.add_argument("avd")
    b.add_argument("--port", type=int)
    b.add_argument("--headless", action="store_true")
    f = subs.add_parser("find", help="search installed package IDs, optionally show exact Play title matches")
    f.add_argument("query")
    f.add_argument("--play", action="store_true")
    for cmd in ("start", "install"):
        b = subs.add_parser(cmd)
        b.add_argument("--package")
        b.add_argument("--name")
        b.add_argument("--apk-dir", type=Path)
        if cmd == "start":
            b.add_argument("--minutes", type=float, default=20)
            b.add_argument("--steps", type=int, default=80)
            b.add_argument("--deep", metavar="AREA")
            b.add_argument("--use-installed", action="store_true",
                           help="study a copy already on the phone, with the operator's own data in it")
            b.add_argument("--no-sign-in", action="store_true", help="stay signed out of the studied app")
            b.add_argument("--site",help="official public HTTPS product page")
            b.add_argument("--agent",choices=["claude","codex","agy"],default="codex")
            b.add_argument("--model")
    for cmd in ("tap", "signin"):
        b = subs.add_parser(cmd, help="press a sign-in button and use the device's first Google account"
                            if cmd == "signin" else None)
        g = b.add_mutually_exclusive_group(required=cmd == "tap")
        g.add_argument("--number", type=int)
        g.add_argument("--text")
        g.add_argument("--at", nargs=2)
    for cmd, count in (("swipe", 4), ("drag", 4), ("hold", 2), ("trace", "+")):
        b = subs.add_parser(cmd)
        b.add_argument("coords", nargs=count, help="x y pairs in full pixels or percentages")
        b.add_argument("--ms", type=int, default={"hold": 1400, "swipe": 380}.get(cmd, 650))
    b = subs.add_parser("type")
    b.add_argument("value", help="demo name, age or math answer")
    b.add_argument("--purpose", choices=["local-profile", "math-gate"], required=True)
    b = subs.add_parser("permission")
    b.add_argument("decision", choices=["deny", "allow"])
    b.add_argument("--need", help="feature needing this permission")
    b = subs.add_parser("wait")
    b.add_argument("--seconds", type=float, default=8)
    b = subs.add_parser("screenshot")
    b.add_argument("name", help="short lowercase slug, no extension")
    subs.add_parser("restart")
    b=subs.add_parser("coverage")
    b.add_argument("--offset",type=int,default=0)
    b.add_argument("--limit",type=int,default=40)
    b = subs.add_parser("page")
    b.add_argument("name")
    b.add_argument("--kind",choices=["list","drawer","parent"])
    b.add_argument("--first",help="first list item's target ID")
    group=b.add_mutually_exclusive_group()
    group.add_argument("--add",help="local Create/Add target ID")
    group.add_argument("--no-add",help="why no Create/Add affordance exists on this list")
    b = subs.add_parser("target")
    b.add_argument("name")
    b.add_argument("--box",nargs=4,required=True)
    b.add_argument("--main",action="store_true")
    for verb in ("excuse","opened"):
        b=subs.add_parser(verb)
        b.add_argument("id")
        b.add_argument("reason")
    b=subs.add_parser("expected")
    b.add_argument("id",nargs="?")
    b.add_argument("--offset",type=int,default=0)
    b.add_argument("--limit",type=int,default=40)
    group=b.add_mutually_exclusive_group()
    group.add_argument("--shot")
    group.add_argument("--reason")
    b=subs.add_parser("mark")
    b.add_argument("shot")
    group=b.add_mutually_exclusive_group(required=True)
    group.add_argument("--number",type=int)
    group.add_argument("--box",type=int,nargs=4)
    b=subs.add_parser("clip")
    b.add_argument("name")
    b.add_argument("--seconds",type=int,default=6)
    b.add_argument("--gesture",help="JSON argv for one guarded tap, swipe, hold, drag or trace")
    b=subs.add_parser("recall")
    b.add_argument("report",type=Path)
    b.add_argument("human",type=Path)
    b = subs.add_parser("log")
    l = b.add_subparsers(dest="kind", required=True)
    x = l.add_parser("feature")
    x.add_argument("data", help="JSON object; see references/report.md")
    x = l.add_parser("screen")
    x.add_argument("name")
    x.add_argument("route")
    x.add_argument("shot")
    x = l.add_parser("step")
    x.add_argument("note")
    x = l.add_parser("note")
    x.add_argument("section", choices=rp.SECTIONS[3:])
    x.add_argument("note")
    x.add_argument("--inferred", action="store_true")
    x = l.add_parser("covered")
    x.add_argument("area", choices=rp.AREAS)
    b = subs.add_parser("finish")
    b.add_argument("--reason", default="Breadth pass ended.")
    b.add_argument("--partial", action="store_true")
    b = subs.add_parser("validate")
    b.add_argument("file", type=Path, nargs="?")
    b = subs.add_parser("merge")
    b.add_argument("--groups", type=Path)
    b.add_argument("--inventory", action="store_true")
    b.add_argument("--verify",action="store_true")
    b.add_argument("--agent",choices=["claude","codex","agy"],default="codex")
    b.add_argument("--model")
    return p


def report_status(s):
    timing = f"{rp.remaining(s):.0f}s left" if s["phase"] == "active" else f"{rp.elapsed(s):.0f}s used"
    msg=(f"{s['slug']} · {s['phase']} · {timing} · {s['steps']}/{s['limit']} actions · "
         f"{len(s['features'])} logged features · {coverage.count(s)}")
    if s["phase"]=="active" and (rp.remaining(s)<=.15*s["seconds"] or s["steps"]>=.85*s["limit"]):
        pending=[f["id"] for f in s["features"] if f.get("depth")=="partial"]
        msg+=" · second pass: partial "+(", ".join(pending) or "none")+", restart "+("done" if s.get("restarted") else "due")+", revisit saved work/progress"
    return msg


def page_lines(text, a):
    lines=text.splitlines()
    if not 1<=a.limit<=200 or a.offset<0:
        raise Error("Use a nonnegative offset and a limit of 1–200 lines.")
    body="\n".join(lines[a.offset:a.offset+a.limit])
    following=a.offset+a.limit
    if following<len(lines):
        body+=f"\n… {len(lines)} lines in file. Continue with --offset {following}."
    return body


def focus_ok(dev, pkg):
    front, activity = dev.focus()
    if front != pkg or PROTECTED_ACTIVITY.search(activity):
        raise Error(f"Outside research screen ({front}). Use back, or open to return to the app.")
    return activity


def point(xy, frame):
    out = []
    for raw, span in zip(xy, (frame.w, frame.h)):
        if re.fullmatch(r"(?:100|\d{1,2})(?:\.\d+)?%", raw):
            val = round(float(raw[:-1]) * (span-1)/100)
        elif re.fullmatch(r"\d{1,5}", raw):
            val = int(raw)
        else:
            raise Error("Use positive pixel coordinates or percentages, e.g. 25% 50%.")
        if not 0 <= val < span:
            raise Error("Coordinate outside the current rotated frame.")
        out.append(val)
    return out


def tree_key(nodes):
    return hashlib.sha256(json.dumps(nodes, sort_keys=True).encode()).hexdigest()[:16]


def preview(out, s, frame):
    path = rp.state_path(out, s["slug"]).parent / "view.png"
    rp.write(path, frame.png(preview=True))
    return path


def observe(dev, s, out, args):
    if args.cmd == "screen" and dev.focus()[0] in PERMISSIONS:
        labels = [n["label"] for n in dev.tree() if n["label"]]
        s.pop("last", None)
        return "System permission: " + " · ".join(labels)[:380] + "\nUse permission deny, or allow --need for a required feature."
    act = focus_ok(dev, s["package"])
    nodes = dev.tree()
    frame = dev.frame()
    if focus_ok(dev, s["package"]) != act:
        raise Error("Screen changed. Read it again.")
    sig = frame.signature()
    key = tree_key(nodes)
    size = [frame.w, frame.h]
    s.setdefault("first_frame", f"{frame.w}×{frame.h}")
    visual = len([n for n in nodes if n["label"]]) < 2
    hit = next((i for i, old in enumerate(s["visits"], 1)
                if old["activity"] == act and old["size"] == size and old["key"] == key
                and ad.similar(bytes.fromhex(old["sig"]), sig)), None)
    snap = dict(activity=act, size=size, key=key, sig=sig.hex())
    if hit is None:
        s["visits"].append(snap)
    s["last"] = dict(**snap, nodes=nodes, visual=visual)
    page=coverage.screen(s,act,nodes,frame,visual)
    s["last"]["target_grid"] = frame.signature(64, 48).hex()
    title = (f"{frame.w}x{frame.h} {'landscape' if frame.w > frame.h else 'portrait'} · "
             + (f"seen #{hit}" if hit else f"new #{len(s['visits'])}"))
    title += " · "+page["id"]+" "+page["name"]
    if rp.remaining(s)<=.15*s["seconds"] or s["steps"]>=.85*s["limit"]:
        title+=" · SECOND PASS: revisit partials, saved data and restart"
    if args.cmd == "screenshot":
        if any("<email>" in n["label"] for n in nodes):
            raise Error("This screen shows an email address. Describe it from screen, or scroll it away first.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,75}", args.name):
            raise Error("Use a short lowercase screenshot label.")
        filename = args.name + ".png"
        path = rp.screenshot_path(out, s["slug"], filename)
        if path.exists():
            raise Error("Evidence already exists. Choose another screenshot name.")
        rp.write(path, frame.png())
        s.setdefault("capture_nodes",{})[filename]=[n["box"] for n in nodes[:64]]
        s.setdefault("capture_pages",{})[filename]=page["id"]
        return f"{title} · report {path} · grid {preview(out, s, frame)}"
    rows = []
    for i, node in enumerate(nodes[:64], 1):
        x, y = ad.center(node)
        target=s["node_targets"].get(str(i),"")
        rows.append(f"{i} {target} {node['role']} {node['label'][:65]} @{x},{y} {' '.join(node['flags'])}".rstrip())
    if visual:
        title += f" · sparse tree: use visual grid {preview(out, s, frame)} (10% cells)"
    if len(nodes) > 64:
        title += f" · showing 64/{len(nodes)}; exact text can select other visible items"
    return "\n".join([title, *rows])


def interact(dev, s, args, before_input=None):
    cmd, pkg = args.cmd, s["package"]
    login = cmd == "signin"
    def blocked(label):
        if login and LOGIN.search(label) and not MONEY.search(label) and not ad.PRICE.search(label):
            return False
        return bool(DANGER.search(label) or ad.PRICE.search(label) or (login and MONEY.search(label)))
    if cmd == "back":
        front, act = dev.focus()
        home = LAUNCHERS | dev.launchers()
        if front in {"unknown", *home}:
            raise Error("No app or external sheet to return from. Use open.")
        dev.shell("input", "keyevent", "4")
        s.pop("pending_target",None)
        s.pop("last", None)
        time.sleep(.8)
        front = dev.focus()[0]
        if front != pkg and front in {ad.STORE, *home}:
            dev.launch(pkg)
            return "Back left the app, so it was reopened. This was its root screen. Read screen."
        return "Back"
    if cmd == "permission":
        if dev.focus()[0] not in PERMISSIONS:
            raise Error("No runtime permission dialog.")
        if args.decision == "allow" and not (args.need or "").strip():
            raise Error("Give --need with the feature requiring access.")
        labels = {"deny": ["don’t allow", "don't allow", "deny"],
                  "allow": ["only this time", "while using the app", "allow"]}[args.decision]
        nodes = dev.tree()
        for label in labels:
            hits = [n for n in nodes if n["label"].casefold() == label]
            if len(hits) == 1 and dev.focus()[0] in PERMISSIONS:
                dev.shell("input", "tap", *ad.center(hits[0]))
                s.pop("last", None)
                return "Permission " + args.decision
        raise Error("No exact permission control. Use back.")
    act = focus_ok(dev, pkg)
    old = s.get("last")
    if not old or old["activity"] != act:
        raise Error("Read screen first.")
    nodes = dev.tree()
    frame = dev.frame()
    if old["size"] != [frame.w, frame.h]:
        raise Error("Orientation changed. Read screen again.")
    # Kids apps animate all the time. A changed page is fine as long as the target itself stayed put.
    moved = tree_key(nodes) != old["key"]
    labels = " ".join(n["label"] for n in nodes)
    if not login and SENSITIVE.search(labels) or not login and any("password" in n["flags"] for n in nodes):
        raise Error("Protected screen. Record and go back.")
    # A trial or subscribe button is common on a home screen. Only that button is off limits (see
    # below); store payment sheets belong to another package and are stopped by focus_ok.
    if re.search(r"\bconfirm (?:your )?(?:purchase|payment)\b", labels, re.I):
        raise Error("Payment screen. Record and go back.")
    if cmd == "type":
        value = args.value
        if args.purpose == "math-gate":
            ok = re.fullmatch(r"\d{1,3}", value)
        else:
            ok = value in {"Mina", "Rafi", "Tara", "Demo", "3", "4", "5", "6", "7", "8"}
        if not ok or DANGER.search(labels):
            raise Error("Only demo profile values or a numeric math-gate answer are allowed.")
        points = []
        command = ["input", "text", value]
    elif cmd in ("tap", "signin"):
        if args.at:
            points = [point(args.at, frame)]
        elif args.number is not None:
            if not 1 <= args.number <= min(64, len(old["nodes"])):
                raise Error("Unknown visible element number.")
            wanted = old["nodes"][args.number-1]
            if not any(all(n[k] == wanted[k] for k in ("label", "role", "box")) for n in nodes):
                raise Error("That element moved or disappeared. Read screen again.")
            points = [ad.center(wanted)]
            moved = False
        else:
            hit = ad.exact_control(nodes,args.text)
            if hit is None:
                raise Error("Text missing or ambiguous. Read the screen and use its number.")
            points = [ad.center(hit)]
            moved = False
        command = ["input", "tap", *points[0]]
    else:
        if len(args.coords) % 2 or not 2 <= len(args.coords) <= 64 or not 100 <= args.ms <= 5000:
            raise Error("Use 1–32 x/y pairs and a duration from 100 to 5000 ms.")
        points = [point(args.coords[i:i+2], frame) for i in range(0, len(args.coords), 2)]
        if cmd == "hold":
            points *= 2
        if len(points) < 2:
            raise Error("Trace needs at least two points.")
        gesture = "draganddrop" if cmd == "drag" else "swipe"
        command = ["input", gesture, *points[0], *points[-1], args.ms]
    if old["visual"] or moved:
        stable_scene = ad.similar(bytes.fromhex(old["sig"]), frame.signature())
        before = bytes.fromhex(old.get("target_grid", ""))
        after = frame.signature(64, 48)
        if not points and not stable_scene:
            raise Error("Visual scene changed before typing. Read screen again.")
        for xy in points:
            patch = ad.target_patch(before, xy, frame)
            # A recognisable stationary control can be used over an animated background.
            if not ad.similar(patch, ad.target_patch(after, xy, frame)) or (
                    not stable_scene and len(set(zip(patch[::3], patch[1::3], patch[2::3]))) < 3):
                raise Error("Visual target moved or changed. Read screen again.")
    for x, y in points:
        for page, target in coverage.rows(s):
            if page["id"]!=s.get("page") or target["id"] not in s.get("visible_targets",[]):
                continue
            left,top,right,bottom=target["box"]
            if left<=x<right and top<=y<bottom and (blocked(target["name"])
                    or (target["status"]=="excused" and target["reason"].startswith(
                        ("purchase","external link","destructive") if login else ("purchase","login","external link","destructive")))):
                raise Error("Protected registered target. Record and go back.")
        under = [n for n in nodes if n["box"][0] <= x < n["box"][2] and n["box"][1] <= y < n["box"][3]]
        for n in under:
            left, top, right, bottom = n["box"]
            # A page-sized container repeats the text of everything inside it.
            container = (right-left)*(bottom-top) > .5*frame.w*frame.h and len(under) > 1
            if not container and blocked(n["label"]):
                raise Error("Protected action. Choose another control or go back.")
        names = [n["label"] for n in under if n["label"] and (n["box"][2]-n["box"][0])*(n["box"][3]-n["box"][1]) < .5*frame.w*frame.h]
        if login and names and not any(LOGIN.search(v) for v in names):
            raise Error("signin is only for a sign-in, sign-up or Google button. Use tap for this control.")
    if focus_ok(dev, pkg) != act:
        raise Error("Focus changed before input.")
    if before_input:
        before_input()
        if focus_ok(dev,pkg)!=act:
            raise Error("Focus changed while starting the clip.")
    if cmd == "trace":
        # One remote shell, one continuous pointer; only locally constructed, quoted tokens.
        import shlex
        events = [["input", "motionevent", "DOWN", *points[0]]]
        for xy in points[1:]:
            events.extend([["sleep", args.ms / (1000*(len(points)-1))], ["input", "motionevent", "MOVE", *xy]])
        events.append(["input", "motionevent", "UP", *points[-1]])
        try:
            dev.adb("shell", " && ".join(shlex.join(list(map(str, e))) for e in events), timeout=30)
        except Error:
            dev.shell("input", "motionevent", "UP", *points[-1])
            raise
    else:
        dev.shell(*command)
    if cmd in ("tap","signin","hold","drag","trace"):
        coverage.attempt(s,points[0])
    else:
        s.pop("pending_target",None)
    s.pop("last", None)
    pending=s.get("pending_target")
    return cmd+" sent"+(f" · inspect outcome of {pending['id']}" if pending else "")


def sign_in(dev, s, a):
    if not s.get("sign_in", True):
        raise Error("Sign-in is turned off for this run. Record the screen and go back.")
    if a.number is not None or a.text or a.at:
        interact(dev, s, a)
    elif dev.focus()[0] not in ad.GOOGLE_SHEETS:
        raise Error("Give the sign-in button with --number, --text or --at.")
    s.pop("last", None)
    message = ad.google_sign_in(dev, s["package"])
    if message:
        return message
    if not s.get("signed_in"):
        s["signed_in"] = True
        s["notes"].setdefault("Onboarding", []).append(
            "Observed: Signed in with the first Google account on the device. "
            "The account this created in the app can remain after the app is uninstalled.")
    return "Signed in with the device's first Google account. Read screen. Never record its name or address."


def log(s, out, a):
    if a.kind == "feature":
        return rp.log_feature(s, out, json.loads(a.data))
    if a.kind == "covered":
        page=next((p for p in s.get("pages",[]) if p["id"]==s.get("page")),None)
        if page and coverage.depth_gaps(page):
            raise Error("This page is partial. Log the remaining examples or finish at the budget.")
        if a.area not in s["covered"]:
            s["covered"].append(a.area)
    elif a.kind == "screen":
        rp.check_image(rp.screenshot_path(out, s["slug"], a.shot))
        page_id=s.get("capture_pages",{}).get(a.shot)
        for p in s.get("pages",[]):
            if p["id"]==page_id and not p["name"]:
                p["name"]=rp.clean(a.name,120)
        s["screens"].append(dict(name=rp.clean(a.name), route=rp.clean(a.route), shot=a.shot))
    else:
        section = "Screen map" if a.kind == "step" else a.section
        prefix = "Inferred: " if getattr(a, "inferred", False) else "Observed: "
        s["notes"].setdefault(section, []).append(prefix + rp.clean(a.note))
    return "Logged " + a.kind


def doctor(dev=None):
    lines = [f"adb: {ad.sdk('adb')}", f"AVDs: {', '.join(ad.avds()) or 'none'}"]
    if not dev:
        lines += ["Connected devices:", ad.device_list(),
                  "Run --device SERIAL doctor on the chosen device to check Play sign-in."]
        return "\n".join(lines)
    dev.ready()
    if not dev.has(ad.STORE):
        lines.append("No Play Store. Create a Google Play AVD or use --apk-dir.")
    else:
        dev.launch(ad.STORE)
        try:
            for _ in range(3):
                nodes = ad.store_nodes(dev)
                labels = {n["label"].casefold() for n in nodes}
                if "sign in" in labels:
                    lines.append(ad.SIGN_IN)
                    break
                if labels & {"games", "apps", "search", "search apps & games"}:
                    lines.append("Play Store catalogue visible.")
                    break
                time.sleep(1)
            else:
                lines.append("Play sign-in could not be verified. " + ad.SIGN_IN)
        except ad.Skip:
            lines.append(ad.SIGN_IN)
        finally:
            if dev.focus()[0] == ad.STORE:
                dev.shell("input", "keyevent", "4")
    return "\n".join(lines)


def verify_boot(dev, s):
    current = dev.boot_id()
    if s.get("boot_id") and current != s["boot_id"]:
        raise Error("This serial now belongs to another boot. Check the assigned research device.")
    return current


def execute(a):
    cmd = a.cmd
    default_out = a.report.resolve().parent.parent if cmd=="recall" else Path("scout-output")
    out = (a.out or default_out).resolve()
    if a.device:
        ad.serial_id(a.device)
        if a.allow_phone and ad.is_phone(a.device):
            ad.allow_phone(a.device)
    if cmd == "avds":
        return "\n".join(ad.avds()) or "No AVDs."
    if cmd == "devices":
        return ad.device_list()
    if cmd == "boot":
        return ad.boot(a.avd, a.port, out / ".scout/boots", a.headless)
    if cmd == "doctor":
        return doctor(ad.Device(a.device) if a.device else None)
    if cmd == "validate":
        paths = [a.file] if a.file else sorted((out / "apps").glob("*.md"))
        if not paths:
            raise Error("No app reports.")
        return "\n".join(f"OK {p.name} · {len(rp.validate(p))} features" for p in paths)
    if cmd == "merge":
        review_errors=[]
        if a.verify:
            for path in sorted((out/"apps").glob("*.md")):
                try:
                    message=evidence.checked_report(path,a.agent,a.model,time.time()+90)
                    print(message,file=sys.stderr,flush=True)
                except (OSError,ValueError,Error) as exc:
                    review_errors.append(path.stem)
                    print(f"{path.stem}: {exc}",file=sys.stderr,flush=True)
                    if isinstance(exc,ad.Quota):
                        break
        if review_errors:
            result=rp.merge(out,a.groups)
            raise Error(result+" · evidence check incomplete: "+", ".join(review_errors))
        if a.inventory:
            return json.dumps(rp.collect(out)[1], ensure_ascii=False)
        return rp.merge(out, a.groups)
    if cmd == "recall":
        return evidence.recall(a.report,a.human,out)
    if cmd == "shutdown":
        dev = ad.Device(a.device)
        if dev.phone:
            raise Error("Shutdown is only for an emulator started by scout.")
        owner = out / ".scout/boots" / (dev.serial + ".owner")
        if not owner.exists() or owner.read_text() != dev.shell("cat", "/proc/sys/kernel/random/boot_id"):
            raise Error("This boot was not started by scout in this output directory.")
        dev.adb("emu", "kill")
        owner.unlink()
        return "Stopped " + dev.serial
    if cmd == "find":
        dev = ad.Device(a.device)
        query = rp.clean(a.query, 150)
        if a.play:
            ad.store_page(dev, "market://search?q=" + ad.quote_plus(query) + "&c=apps")
            return "\n".join(n["label"] for n in ad.store_nodes(dev) if n["label"])[:1600]
        if not re.fullmatch(r"[A-Za-z0-9_.]+", query):
            raise Error("Use a package fragment, or --play for title search.")
        return dev.shell("pm", "list", "packages", query)[:1600] or "No matching package."
    if cmd == "install":
        if not (a.name or a.package):
            raise Error("Supply --package or --name.")
        pkg, installed = ad.obtain(ad.Device(a.device), a.name or a.package, a.package, a.apk_dir)
        return pkg + (" installed" if installed else " already present")
    slug = a.slug
    if cmd == "start" and not slug and (a.package or a.name):
        slug = rp.slug_for(a.package or a.name)
    path = rp.state_path(out, slug)
    with rp.lock(path.with_suffix(".lock")):
        if cmd == "start":
            return start(a, out, slug, path)
        s = rp.load(out, slug)
        if a.device and a.device != s["device"]:
            raise Error("Session belongs to another device.")
        if s.get("phone_ok") == s["device"]:
            ad.allow_phone(s["device"])
        if cmd=="coverage":
            return page_lines(coverage.markdown(s),a)
        if cmd=="expected" and not a.id:
            return page_lines(checklist.markdown(s),a)
        if cmd in ("status","finish") and s["phase"]!="active":
            if cmd=="finish":
                rp.validate(out/"apps"/(slug+".md"))
            return report_status(s)
        if cmd=="mark" and s["phase"]!="active":
            name=media.mark(out,s,a.shot,a.number,a.box)
            rp.save(out,s)
            return name
        previously_closed=s["phase"]!="active"
        try:
            if cmd == "status":
                if s["phase"] == "active" and (rp.remaining(s) <= 0 or s["steps"] >= s["limit"]):
                    rp.end(s, "budget", "Exploration budget reached.")
                return report_status(s)
            if cmd == "finish":
                if s["phase"] == "active":
                    if not s["features"] and (not a.partial or a.reason == "Breadth pass ended."):
                        raise Error("No observed feature. If blocked, use finish --partial --reason with the specific obstacle.")
                    partial = (a.partial or not s["features"]
                               or any(f.get("depth") == "partial" or not rp.flow_complete(f.get("flow", []))
                                      for f in s["features"])
                               or (not s["deep"] and set(rp.AREAS) != set(s["covered"])))
                    rp.end(s, "partial" if partial else "finished", a.reason)
                rp.save(out, s)
                rp.validate(out / "apps" / (slug + ".md"))
                return report_status(s)
            if cmd == "uninstall":
                target = s.get("pending_install") or s["package"]
                if not (s["owned"] or s.get("removable") or s.get("pending_install")):
                    raise Error("No researched third-party package to remove.")
                dev = ad.Device(s["device"])
                verify_boot(dev, s)
                if dev.has(target):
                    if not dev.third_party(target):
                        raise Error("This package is a system app.")
                    if "Success" not in dev.adb("uninstall", ad.package_id(target)):
                        raise Error("Uninstall did not succeed.")
                elif s.get("pending_install"):
                    raise Error("Install may still be pending. Check this device and rerun cleanup.")
                s["owned"] = False
                s["removable"] = False
                s.pop("pending_install", None)
                return "Removed session install."
            rp.budget(s)
            if cmd=="expected":
                row=next((e for e in s.get("expected",[]) if e["id"]==a.id),None)
                if row is None or not(a.shot or a.reason):
                    raise Error("Use an expected ID and --shot or --reason.")
                if a.shot:
                    rp.check_image(rp.screenshot_path(out,slug,a.shot))
                    row["shot"]=a.shot
                    row.pop("reason",None)
                else:
                    row["reason"]=rp.clean(a.reason,400)
                    row.pop("shot",None)
                return "Updated "+row["id"]
            if cmd=="mark":
                return media.mark(out,s,a.shot,a.number,a.box)
            if cmd=="page":
                page=coverage.label_page(s,rp.clean(a.name,120))
                for role in ("first","add"):
                    ident=getattr(a,role)
                    if ident and not any(t["id"]==ident for t in page["targets"]):
                        raise Error("Use a target ID from this page.")
                if a.kind:
                    page["kind"]=a.kind
                for role in ("first","add"):
                    if getattr(a,role):
                        page[role]=getattr(a,role)
                if a.no_add:
                    page["no_add"]=rp.clean(a.no_add,200)
                    page.pop("add",None)
                if a.add:
                    page.pop("no_add",None)
                if page.get("kind") in ("drawer","parent"):
                    for t in page["targets"]:
                        t["main"]=True
                return page["id"]
            if cmd=="target":
                from types import SimpleNamespace
                page=coverage.current(s)
                frame=SimpleNamespace(w=s["last"]["size"][0],h=s["last"]["size"][1])
                box=point(a.box[:2],frame)+point(a.box[2:],frame)
                if box[0]>=box[2] or box[1]>=box[3]:
                    raise Error("Use a top-left and bottom-right box.")
                name=rp.clean(a.name,150)
                existing=next((t for t in page["targets"] if t["name"].casefold()==name.casefold() and
                               t["box"]==box),None)
                item=coverage.add(page,name,box,existing["key"] if existing else "visual:"+name.casefold(),a.main)
                item["size"]=s["last"]["size"]
                item["sig"]=s["last"]["sig"]
                s.setdefault("visible_targets",[]).append(item["id"])
                return item["id"]
            if cmd=="opened":
                if not s.get("last"):
                    raise Error("Observe the outcome with screen before confirming the target.")
                coverage.confirm(s,a.id,rp.clean(a.reason,300))
                return coverage.count(s)
            if cmd=="excuse":
                reason=rp.clean(a.reason,300)
                if not re.match(r"^(purchase|login|external link|destructive|same as .+|repeated level)\b",reason,re.I):
                    raise Error("Give a supported excuse. Time limits leave targets unopened.")
                t=coverage.find(s,a.id)
                if t["status"]!="opened":
                    t.update(status="excused",reason=reason)
                return coverage.count(s)
            if cmd == "log":
                return log(s, out, a)
            dev = ad.Device(s["device"], s["started"] + s["seconds"])
            verify_boot(dev, s)
            if cmd in MUTATIONS or cmd == "reset":
                s["steps"] += 1
                rp.save(out, s)
            if cmd == "open":
                dev.launch(s["package"])
                s.pop("last", None)
                return "Opened " + s["package"]
            if cmd=="restart":
                if s.get("restarted") or s["package"] in {ad.STORE,"com.android.systemui","com.google.android.gms",*PERMISSIONS}:
                    raise Error("Restart unavailable for this pass or package.")
                s["restarted"]=True
                s.pop("last",None)
                s.pop("pending_target",None)
                rp.save(out,s)
                dev.shell("am","force-stop",ad.package_id(s["package"]))
                dev.launch(s["package"])
                return "Restarted. Inspect welcome-back and resume state."
            if cmd=="clip":
                gesture=None
                if a.gesture:
                    argv=json.loads(a.gesture)
                    if not isinstance(argv,list) or not argv or not all(isinstance(v,str) for v in argv) or argv[0] not in ("tap","drag","trace","hold","swipe"):
                        raise Error("Use one tap, drag, trace, hold or swipe argv.")
                    action=base_parser().parse_args(argv)
                    gesture=lambda start_capture: interact(dev,s,action,start_capture)
                return media.record(dev,s,out,a.name,a.seconds,focus_ok,gesture)
            if cmd == "reset":
                if not dev.third_party(s["package"]):
                    raise Error("Reset only applies to the selected third-party package.")
                if dev.phone and not s["owned"]:
                    raise Error("On a phone, reset only applies to an app installed by this session.")
                s.pop("last", None)
                return dev.shell("pm", "clear", ad.package_id(s["package"]))
            if cmd in ("screen", "screenshot"):
                return observe(dev, s, out, a)
            if cmd == "signin":
                return sign_in(dev, s, a)
            if cmd == "wait":
                until = time.monotonic() + min(30, max(0, a.seconds), rp.remaining(s))
                last = None
                same = 0
                while time.monotonic() < until:
                    focus_ok(dev, s["package"])
                    frame = dev.frame()
                    sig = frame.signature()
                    same = same+1 if last and ad.similar(last, sig) else 0
                    if same >= 2:
                        return "Stable. Read screen."
                    last = sig
                    time.sleep(.45)
                return "Still changing or wait expired. Inspect screen."
            return interact(dev, s, a)
        finally:
            if s["phase"] == "active" and (rp.remaining(s) <= 0 or s["steps"] >= s["limit"]):
                rp.end(s, "budget", "Exploration budget reached.")
            if cmd=="uninstall" and previously_closed:
                rp.write(path,json.dumps(s,ensure_ascii=False,indent=2))
            else:
                rp.save(out, s)


def prepare(dev, s, out, installed=True):
    if s.get("prep_done"):
        return
    if not s["package"]:
        s.setdefault("source_gaps",[]).append("No verified package ID for package metadata or public listing.")
        return
    begin=s.setdefault("prep_started",time.time())
    rp.save(out,s)
    dev.deadline=begin+checklist.PREP_SECONDS
    try:
        checklist.build(s,dev if installed else None,out,s.get("agent","codex"),s.get("model_id"),s.get("site"))
    finally:
        used=min(checklist.PREP_SECONDS,max(0,time.time()-begin))
        s["started"]+=used
        s["prep_seconds"]=used
        s["prep_done"]=True
        dev.deadline=s["started"]+s["seconds"]
        rp.save(out,s)


def provision(dev, s, out, apk_dir):
    s["boot_id"] = verify_boot(dev, s)
    for finding in evidence.prior_misses(out,s["slug"]):
        checklist.add(s,"Human follow-up",finding)
    if apk_dir:
        s["apk_dir"] = str(Path(apk_dir).resolve())
    rp.save(out, s)
    def pending(package):
        s["pending_install"] = package
        rp.save(out, s)
    try:
        pkg, installed = ad.obtain(dev, s["name"], s["package"] or None, s.get("apk_dir"), pending)
    except ad.Skip:
        prepare(dev,s,out,installed=False)
        raise
    ours = s["owned"] or installed or s.get("pending_install") == pkg
    if dev.phone and not ours and not s.get("use_installed"):
        raise ad.Skip("Already on this phone, so it may show personal data. Ask the operator, then use "
                      "start --deep AREA --use-installed, or use an emulator.")
    s.update(package=pkg, owned=ours)
    s.pop("pending_install", None)
    rp.save(out, s)
    # An app that was already on somebody's phone is never removed.
    s["removable"] = not dev.phone and dev.third_party(pkg)
    s["version"] = dev.package_info(pkg)
    s["model"] = dev.shell("getprop", "ro.product.model")
    s["api"] = dev.shell("getprop", "ro.build.version.sdk")
    prepare(dev,s,out)
    rp.budget(s)
    dev.launch(pkg)


def start(a, out, slug, path):
    if path.exists():
        s = rp.load(out, slug)
        if not a.deep:
            raise Error("Report exists. Use its slug to continue or start --deep AREA.")
        change_device = a.device and a.device != s["device"]
        if change_device:
            if s["owned"] or s.get("pending_install"):
                raise Error("Clean up the previous install before changing device.")
            ad.serial_id(a.device)
        if a.package and s["package"] and a.package != s["package"]:
            raise Error("Package differs from the previous report.")
        rp.resume(s, a.deep, a.minutes, a.steps)
        if a.package:
            s["package"] = ad.package_id(a.package)
        if not s["owned"] and not s.get("pending_install"):
            s.pop("boot_id", None)
        if change_device:
            s["device"] = a.device
            s["removable"] = False
            s["use_installed"] = False
    else:
        if a.deep:
            raise Error("Deep pass needs an existing session journal.")
        if not (a.name or a.package):
            raise Error("Supply an app name or package.")
        s = rp.new(slug, a.name or a.package, a.package, ad.serial_id(a.device), a.minutes, a.steps)
    s.update(agent=a.agent,model_id=a.model,site=a.site or s.get("site"))
    s["sign_in"] = not a.no_sign_in
    s["use_installed"] = a.use_installed or bool(s.get("use_installed"))
    if ad.is_phone(s["device"]):
        if s.get("phone_ok") == s["device"]:
            ad.allow_phone(s["device"])
        ad.Device(s["device"]).ready()
        s["phone_ok"] = s["device"]
    rp.save(out, s)
    try:
        dev = ad.Device(s["device"], s["started"] + s["seconds"])
        provision(dev, s, out, a.apk_dir)
        return report_status(s)
    except ad.Deadline as exc:
        rp.end(s, "budget", str(exc))
        raise
    except ad.Skip as exc:
        rp.end(s, "skipped", str(exc))
        raise
    except BaseException as exc:
        rp.end(s, "interrupted", str(exc) or "Interrupted")
        raise
    finally:
        rp.save(out, s)


def main():
    try:
        print(execute(base_parser().parse_args()))
    except (Error, OSError, ValueError) as exc:
        print("Error:", exc, file=sys.stderr)
        return 3 if isinstance(exc, ad.Skip) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
