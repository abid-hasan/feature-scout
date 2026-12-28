"""Transport, screen geometry and free-only provisioning for an Android emulator or an approved phone."""
from __future__ import annotations

import binascii
import os
import re
import shlex
import shutil
import socket
import struct
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from urllib.parse import quote_plus


class Error(Exception):
    pass


class Skip(Error):
    """A known app availability or access outcome."""


class Deadline(Error):
    pass


class Quota(Error):
    pass


def run(args, timeout=20, binary=False):
    try:
        p = subprocess.run(list(map(str, args)), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Error(f"{Path(args[0]).name} timed out after {timeout:g}s") from None
    if p.returncode:
        message = (p.stderr or p.stdout).decode(errors="replace").strip()
        raise Error(message[-700:] or f"{args[0]} exited {p.returncode}")
    return p.stdout if binary else p.stdout.decode(errors="replace").strip()


def sdk(tool):
    roots = [os.getenv("ANDROID_HOME"), os.getenv("ANDROID_SDK_ROOT"),
             Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"]
    for root in filter(None, roots):
        base = Path(root)
        if tool == "aapt":
            paths = sorted(base.glob("build-tools/*/aapt"), reverse=True)
        else:
            paths = [base / ("platform-tools" if tool == "adb" else "emulator") / tool]
        for path in paths:
            if os.access(path, os.X_OK):
                return str(path)
    found = shutil.which(tool)
    if found:
        return found
    raise Error(f"Cannot find {tool}. Set ANDROID_HOME to your Android SDK.")


def serial_id(value):
    if not value:
        raise Error("No device selected. Ask the operator which one to use, then pass --device SERIAL.\n" + device_list())
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,99}", value):
        raise Error("Invalid device serial. Run devices to see the connected ones.")
    return value


def is_phone(serial):
    """Anything that is not a local Android Studio emulator is treated as somebody's phone."""
    return not re.fullmatch(r"emulator-[0-9]{4,5}", serial)


def allow_phone(serial):
    # Kept in the environment so batch workers inherit the operator's choice.
    allowed = os.environ.get("SCOUT_ALLOW_PHONE", "").split(",")
    os.environ["SCOUT_ALLOW_PHONE"] = ",".join(dict.fromkeys([*filter(None, allowed), serial]))


def package_id(value):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", value or ""):
        raise Error("Invalid Android package name.")
    return value


def devices():
    # 'devices' is a host query. No transport or command is sent to any listed serial.
    found = []
    for row in run([sdk("adb"), "-s", "emulator-5554", "devices", "-l"]).splitlines():
        match = re.match(r"(\S+)\s+(device|unauthorized|offline|no permissions)\b(.*)", row)
        if match:
            model = re.search(r"\bmodel:(\S+)", match[3])
            found.append(dict(serial=match[1], state=match[2], phone=is_phone(match[1]),
                              model=model[1].replace("_", " ") if model else ""))
    return sorted(found, key=lambda d: (d["phone"], d["serial"]))


def device_list():
    rows = [f"{n}. {d['serial']} · {'phone' if d['phone'] else 'emulator'}"
            + (f" · {d['model']}" if d["model"] else "")
            + ("" if d["state"] == "device" else f" · not ready ({d['state']})")
            for n, d in enumerate(devices(), 1)]
    return "\n".join(rows) or "No connected phone or running emulator."


def avds():
    try:
        tool = sdk("emulator")
    except Error:
        return []  # A phone alone is enough.
    return run([tool, "-list-avds"]).splitlines()


def free_port(requested):
    for port in ([requested] if requested else range(5554, 5682, 2)):
        if not (5554 <= port <= 5680 and port % 2 == 0):
            raise Error("Use an even console port from 5554 through 5680.")
        try:
            with socket.socket() as console, socket.socket() as adb:
                console.bind(("127.0.0.1", port))
                adb.bind(("127.0.0.1", port + 1))
            return port
        except OSError as exc:
            if exc.errno not in (48, 98):  # EADDRINUSE on macOS/Linux
                raise Error(f"Cannot check emulator port {port}: {exc}") from exc
    raise Error("No free emulator console/ADB port pair.")


def boot(name, port, out, headless):
    if name not in avds() or not re.fullmatch(r"[\w.-]+", name) or name.startswith("-"):
        raise Error("Unknown AVD. Run avds first.")
    port = free_port(port)
    serial = f"emulator-{port}"
    out.mkdir(parents=True, exist_ok=True)
    args = [sdk("emulator"), "-avd", name, "-port", str(port), "-read-only", "-no-snapshot"]
    if headless:
        args += ["-no-window", "-no-audio"]
    with (out / f"{serial}.log").open("ab") as log:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                start_new_session=True)
    try:
        end = time.monotonic() + 180
        while time.monotonic() < end:
            if proc.poll() is not None:
                raise Error(f"Boot failed; see {out}/{serial}.log")
            try:
                dev = Device(serial)
                if dev.shell("getprop", "sys.boot_completed") == "1":
                    bootid = dev.shell("cat", "/proc/sys/kernel/random/boot_id")
                    if proc.poll() is None and bootid and name in dev.adb("emu", "avd", "name").splitlines():
                        (out / f"{serial}.owner").write_text(bootid, encoding="utf-8")
                        return serial
            except Error:
                pass
            time.sleep(2)
        raise Error(f"Boot timed out; see {out}/{serial}.log")
    except BaseException:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        raise


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


class Device:
    def __init__(self, serial, deadline=None):
        self.serial = serial_id(serial)
        self.deadline = deadline
        self.prefix = [sdk("adb"), "-s", self.serial]
        self.phone = is_phone(self.serial)
        if self.phone:
            if self.serial not in os.environ.get("SCOUT_ALLOW_PHONE", "").split(","):
                raise Error(f"{serial} is a phone. Use it only if the operator chose it, then add --allow-phone.")
            return
        qemu = self.shell("getprop", "ro.kernel.qemu")
        hardware = self.shell("getprop", "ro.hardware")
        if qemu != "1" and hardware not in {"ranchu", "goldfish", "vbox86"}:
            raise Error(f"{serial} failed the emulator hardware check.")

    def adb(self, *args, timeout=20, binary=False):
        if self.deadline is not None:
            left = self.deadline - time.time()
            if left <= 0:
                raise Deadline("App time budget reached.")
            timeout = min(timeout, left)
        try:
            return run([*self.prefix, *args], timeout, binary)
        except Error:
            if self.deadline is not None and time.time() >= self.deadline:
                raise Deadline("App time budget reached.") from None
            raise

    def shell(self, *args, timeout=20):
        # adb shell takes a *remote shell string*, even with shell=False locally.
        return self.adb("shell", shlex.join(list(map(str, args))), timeout=timeout)

    def has(self, pkg):
        pkg = package_id(pkg)
        return "package:" + pkg in self.shell("pm", "list", "packages", pkg).splitlines()

    def third_party(self, pkg):
        pkg = package_id(pkg)
        return "package:" + pkg in self.shell("pm", "list", "packages", "-3", pkg).splitlines()

    def ready(self):
        """A phone must stay awake and unlocked. Report what is missing, never change it."""
        if not self.phone:
            return
        missing = []
        if "mWakefulness=Awake" not in self.shell("dumpsys", "power"):
            missing.append("turn the screen on")
        if re.search(r"(?:mDreamingLockscreen|isKeyguardShowing|mShowingLockscreen)=true",
                     self.shell("dumpsys", "window")):
            missing.append("unlock it")
        def setting(space, key):
            value = self.shell("settings", "get", space, key)
            return int(value) if value.isdigit() else 0
        if not setting("global", "stay_on_while_plugged_in") and setting("system", "screen_off_timeout") < 300_000:
            missing.append("turn on Developer options > Stay awake, or set the screen timeout to 5 minutes or more")
        if missing:
            raise Error("Phone is not ready. Ask the operator to: " + "; ".join(missing) + ".")

    def launchers(self):
        output = self.shell("cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.MAIN",
                            "-c", "android.intent.category.HOME")
        return {output.splitlines()[-1].split("/")[0]} if "/" in output else set()

    def boot_id(self):
        try:
            identity = self.shell("cat", "/proc/sys/kernel/random/boot_id")
        except Error:
            if not self.phone:
                raise
            identity = ""
        if self.phone and not identity:
            count = self.shell("settings", "get", "global", "boot_count")
            if count.isdigit():
                return "boot-" + count
        if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", identity):
            raise Error("Cannot identify this device boot.")
        return identity

    def launch(self, pkg):
        pkg = package_id(pkg)
        output = self.shell("cmd", "package", "resolve-activity", "--brief",
                            "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", pkg)
        comp = output.splitlines()[-1] if output else ""
        if not comp.startswith(pkg + "/"):
            raise Error(f"No launcher activity for {pkg}.")
        result = self.shell("am", "start", "-n", comp)
        if "Error" in result or "Exception" in result:
            raise Error(result[:200])

    def focus(self):
        data = self.shell("dumpsys", "window", "windows")
        match = re.search(r"mCurrentFocus=.*?\bu\d+\s+([\w.]+)/([\w.$]+)", data)
        if not match:
            data = self.shell("dumpsys", "activity", "activities")
            match = re.search(r"(?:topResumedActivity|mResumedActivity).*?\bu\d+\s+([\w.]+)/([\w.$]+)", data)
        return (match[1], match[2]) if match else ("unknown", "")

    def tree(self, emails=False):
        # exec-out may have no controlling tty. Dump to shell-owned storage on the
        # selected emulator, and never parse a previous dump after a busy splash.
        path = "/data/local/tmp/feature-scout-" + uuid.uuid4().hex + ".xml"
        try:
            self.shell("uiautomator", "dump", path, timeout=7)
            root = ET.fromstring(self.shell("cat", path))
        except (ET.ParseError, Error):
            return []
        finally:
            try:
                self.shell("rm", "-f", path)
            except Error:
                pass
        result = []
        for node in root.iter("node"):
            a = node.attrib
            if a.get("package") in {"com.android.systemui", "com.google.android.inputmethod.latin"}:
                continue
            bounds = list(map(int, re.findall(r"-?\d+", a.get("bounds", ""))))
            if len(bounds) != 4 or bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
                continue
            label = " ".join((a.get("text") or a.get("content-desc") or "").split())
            control = a.get("clickable") == "true" or a.get("scrollable") == "true"
            role = a.get("class", "View").split(".")[-1]
            if label or control or role == "EditText":
                name = label or a.get("resource-id", "").split("/")[-1]
                if a.get("clickable") == "true" and not label:
                    children = [c.get("text") or c.get("content-desc") for c in node.iter("node") if c is not node]
                    name = " · ".join(dict.fromkeys(filter(None,children)))[:180] or name
                flags = [k for k in ("clickable", "scrollable", "checked", "selected", "focused", "password")
                         if a.get(k) == "true"]
                if not emails:
                    name = EMAIL.sub("<email>", name)
                result.append(dict(label=name[:180], role=role, box=bounds, flags=flags))
        return result

    def frame(self):
        raw = self.adb("exec-out", "screencap", binary=True)
        return Frame(raw)

    def package_info(self, pkg):
        info = self.shell("dumpsys", "package", package_id(pkg))
        version = re.search(r"\bversionName=(\S+)", info)
        return version[1] if version else "Unknown"


class Frame:
    """Uncompressed Android screencap. Pixel order RGBA/RGBX/RGB, 12 or 16 byte header."""
    def __init__(self, raw):
        if len(raw) < 12:
            raise Error("Empty screencap.")
        self.w, self.h, fmt = struct.unpack_from("<III", raw)
        self.channels = {1: 4, 2: 4, 3: 3}.get(fmt)
        if not self.channels or not (0 < self.w <= 8192 and 0 < self.h <= 8192):
            raise Error(f"Unsupported screencap format {fmt} or size {self.w}x{self.h}.")
        offset = len(raw) - self.w * self.h * self.channels
        if offset not in (12, 16):
            raise Error("Unexpected screencap row stride.")
        self.data = memoryview(raw)[offset:]

    def sample(self, w, h):
        # Slicing whole channels in C also keeps 2560x1600 reports inexpensive.
        c = self.channels
        xs = [c * (x * self.w // w) for x in range(w)]
        rows = []
        for y in range(h):
            off = (y * self.h // h) * self.w * c
            src = self.data[off:off + self.w * c]
            row = bytearray(w * 3)
            if w == self.w:
                for k in range(3):
                    row[k::3] = src[k::c].tobytes()
            else:
                row[:] = b"".join(src[x:x+3] for x in xs)
            rows.append(row)
        return rows

    def signature(self, width=16, height=12):
        return bytes((p // 32) for row in self.sample(width, height) for p in row)

    def png(self, preview=False):
        scale = min(1, 800 / max(self.w, self.h)) if preview else 1
        w, h = max(1, round(self.w * scale)), max(1, round(self.h * scale))
        rows = self.sample(w, h)
        if preview:
            # 10% grid. Dashed strokes alternate between black and white on any background.
            for n in range(1, 10):
                x, y = w*n//10, h*n//10
                for i in range(0, h, 2):
                    rows[i][3*x:3*x+3] = bytes([255 * ((i//6) % 2)]) * 3
                for i in range(0, w, 2):
                    rows[y][3*i:3*i+3] = bytes([255 * ((i//6) % 2)]) * 3
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data))
        pixels = zlib.compress(b"".join(b"\0" + row for row in rows), 3)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))


def similar(a, b):
    return len(a) == len(b) and sum(abs(x-y) for x, y in zip(a, b)) <= len(a) * .13


def target_patch(grid, xy, frame):
    x, y = 64*xy[0]//frame.w, 48*xy[1]//frame.h
    return b"".join(grid[(r*64+max(0, x-2))*3:(r*64+min(64, x+3))*3]
                    for r in range(max(0, y-2), min(48, y+3)))


GOOGLE_SHEETS = {"com.google.android.gms", "com.google.android.gsf.login", "com.android.credentialmanager"}
# Anything here needs the operator, or gives the app more than a name, email and picture.
SIGN_IN_STOP = re.compile(r"enter your password|wrong password|verify (?:it.s you|your identity)|2-step|verification code|"
                          r"captcha|not a robot|couldn.t sign you in|email or phone|add (?:an? )?(?:google )?account to|"
                          r"\b(?:see|view|edit|delete|manage|create|send|download)\b.{0,60}\b(?:drive|contacts|calendar|gmail|"
                          r"emails|youtube|photos|files|classroom)\b", re.I)
SIGN_IN_NEXT = re.compile(r"(?:continue(?: as .+)?|sign in|agree and (?:continue|share)|confirm)", re.I)


def google_sign_in(dev, pkg):
    """Use the first Google account the device lists. Never types anything or shows an address."""
    picked, seen, end = False, False, time.monotonic() + 60
    returned = 0
    while time.monotonic() < end:
        front = dev.focus()[0]
        if front == pkg:
            returned += 1
            if returned >= (3 if seen else 8):
                break
            time.sleep(1)
            continue
        returned = 0
        if front == "unknown":
            time.sleep(1)
            continue
        if front not in GOOGLE_SHEETS:
            raise Error(f"Sign-in opened {front}, which is not the device's Google chooser. Use back and record it.")
        seen = True
        nodes = dev.tree(emails=True)
        if dev.focus()[0] != front:
            continue
        reason = next((n["label"] for n in nodes if "password" in n["flags"] or SIGN_IN_STOP.search(n["label"])), None)
        if reason is not None:
            dev.shell("input", "keyevent", "4")
            raise Error("Google asked for something only the operator can give or approve. Record the sign-in as blocked.")
        rows = sorted((n for n in nodes if EMAIL.search(n["label"])), key=lambda n: (n["box"][1], n["box"][0]))
        addresses = list(dict.fromkeys(EMAIL.search(n["label"])[0] for n in rows))
        buttons = [n for n in nodes if SIGN_IN_NEXT.fullmatch(n["label"].split(" · ")[0].strip())]
        if rows and not picked and (len(addresses) > 1 or not buttons):
            mine = [n for n in rows if addresses[0] in n["label"]]
            mine = [n for n in mine if "clickable" in n["flags"]] or mine
            target = min(mine, key=lambda n: (n["box"][2]-n["box"][0]) * (n["box"][3]-n["box"][1]))
            picked = True
        elif buttons and (picked or addresses):
            target = next((n for n in buttons if "clickable" in n["flags"]), buttons[0])
            picked = True
        else:
            time.sleep(1.5)
            continue
        dev.shell("input", "tap", *center(target))
        time.sleep(3)
    else:
        raise Error("Google sign-in did not finish. Use back and record it.")
    if not seen:
        return "No Google chooser opened. Read screen. If a Google button is now visible, use signin on it."
    if not picked:
        raise Error("The Google chooser closed without an account. Read screen.")
    return None


STORE = "com.android.vending"
SIGN_IN = "Open Play Store on the research device, sign in manually, finish setup, then rerun."
UNAVAILABLE = re.compile(r"not (?:available|compatible)|isn.t (?:available|compatible)|item not found|couldn.t find", re.I)
PRICE = re.compile(r"(?:[$£€₹৳]|\b(?:BDT|USD|Rs\.?))\s*\d|\d[\d,.]*\s*(?:৳|BDT|USD)", re.I)
RECOMMENDED = re.compile(r"sponsored|suggested for you|similar (?:apps|games)|you might also like|"
                         r"more (?:apps|games) (?:by|like)|recommended for you", re.I)


def exact_control(nodes, label):
    hits = [n for n in nodes if n["label"].casefold() == label.casefold()]
    # Play can expose one button as two nodes with the same label and position.
    if hits and all(n["box"]==hits[0]["box"] for n in hits):
        return next((n for n in hits if "clickable" in n["flags"]), hits[0])
    parents=[n for n in hits if "clickable" in n["flags"]]
    if len(parents)==1:
        l,t,r,b=parents[0]["box"]
        if all(l<=n["box"][0] and t<=n["box"][1] and n["box"][2]<=r and n["box"][3]<=b for n in hits):
            return parents[0]
    return None


def primary_store_button(nodes, label):
    button = exact_control(nodes,label)
    if button is None:
        return None
    detail = any(re.search(r"downloads|reviews|rated for|about this (?:app|game)|contains ads|"
                           r"in-app purchases|app support|what.s new|everyone|PEGI", n["label"], re.I)
                 for n in nodes)
    # Related titles can have their own Install/Open button on the detail page.
    if not detail or any(RECOMMENDED.search(n["label"]) and n["box"][1] <= button["box"][3] for n in nodes):
        return None
    return button


def store_page(dev, uri):
    result = dev.shell("am", "start", "-a", "android.intent.action.VIEW", "-d", uri, "-p", STORE)
    if "Error" in result:
        raise Skip("Play Store unavailable. Use a Google Play AVD or supply --apk-dir.")
    time.sleep(1)


def store_nodes(dev):
    if dev.focus()[0] != STORE:
        raise Skip("Play Store left the foreground. " + SIGN_IN)
    return dev.tree()


def center(node):
    x, y, right, bottom = node["box"]
    return (x+right)//2, (y+bottom)//2


def press_store(dev, node):
    current = store_nodes(dev)
    if exact_control(current,node["label"]) != node:
        raise Skip("Play listing changed before tap. Check manually.")
    if dev.focus()[0] != STORE:
        raise Skip("Play Store focus changed.")
    dev.shell("input", "tap", *center(node))


def obtain(dev, name, pkg, apk_dir, pending=lambda pkg: None):
    if pkg and dev.has(pkg):
        return pkg, False
    if apk_dir:
        directory = Path(apk_dir).resolve()
        if not directory.is_dir():
            raise Error("APK directory does not exist.")
        matches = []
        for apk in sorted(directory.glob("*.apk")):
            if apk.resolve().parent != directory:
                continue
            info = run([sdk("aapt"), "dump", "badging", apk])
            ident = re.search(r"^package: name='([^']+)'", info, re.M)
            labels = re.findall(r"^application-label(?:-[\w-]+)?:'([^']+)'", info, re.M)
            if ident and (ident[1] == pkg if pkg else name.casefold() in {s.casefold() for s in [*labels, apk.stem]}):
                matches.append((apk, package_id(ident[1])))
        if len(matches) != 1:
            raise Skip("No unique matching user-supplied APK.")
        apk, pkg = matches[0]
        if dev.has(pkg):
            return pkg, False
        pending(pkg)
        try:
            result = dev.adb("install", str(apk), timeout=100)
        except Error as exc:
            if "INSTALL_FAILED_" in str(exc):
                pending(None)
            if re.search(r"INSTALL_FAILED_(?:NO_MATCHING_ABIS|OLDER_SDK|MISSING_FEATURE|DEPRECATED_SDK_VERSION)", str(exc)):
                raise Skip("Incompatible APK: " + str(exc)[-240:]) from exc
            raise
        if "Success" not in result:
            pending(None)
            raise Skip("APK install failed: " + result[-240:])
        return pkg, True
    if not dev.has(STORE):
        raise Skip("No Play Store. Use a Google Play AVD or --apk-dir.")
    if not pkg:
        from checklist import resolve_title
        pkg = resolve_title(name)
        if pkg and dev.has(pkg):
            return pkg,False
    if not pkg:
        store_page(dev, "market://search?q=" + quote_plus(name) + "&c=apps")
        nodes = store_nodes(dev)
        hit = exact_control(nodes,name)
        if any(n["label"].casefold() == "sign in" for n in nodes):
            raise Skip(SIGN_IN)
        if not hit:
            raise Skip("No unique exact Play title. Supply its Play package.")
        press_store(dev, hit)
        time.sleep(1)
    else:
        store_page(dev, "market://details?id=" + pkg)
    before = set(dev.shell("pm", "list", "packages", "-3").splitlines())
    for _ in range(4):
        nodes = store_nodes(dev)
        labels = [n["label"] for n in nodes]
        if "Sign in" in labels:
            raise Skip(SIGN_IN)
        if any(UNAVAILABLE.search(s) for s in labels):
            raise Skip("Unavailable/incompatible: " + next(s for s in labels if UNAVAILABLE.search(s)))
        if not pkg and not any(s.casefold() == name.casefold() for s in labels):
            raise Skip("Could not verify the Play detail title. Supply a package.")
        opened_button = primary_store_button(nodes, "Open")
        if not pkg and opened_button:
            raise Skip("Installed title has no verified Play package. Supply its package ID.")
        button = primary_store_button(nodes, "Install")
        prices = [s for s in labels if PRICE.search(s)]
        if prices:
            raise Skip("Paid or ambiguous listing: " + prices[0])
        # One exact CTA only. Never tap a price, confirmation, trial or recommendation.
        if button and not any(re.match(r"^(?:buy|pre-register|uninstall|update)\b", s, re.I) for s in labels):
            if pkg:
                pending(pkg)
            press_store(dev, button)
            break
        time.sleep(1)
    else:
        raise Skip("No verified free Install button. Check listing, locale or Play sign-in.")
    for _ in range(40):
        if pkg and dev.has(pkg):
            return pkg, True
        if not pkg:
            new = set(dev.shell("pm", "list", "packages", "-3").splitlines()) - before
            nodes = store_nodes(dev)
            opened = primary_store_button(nodes, "Open")
            if (len(new) == 1 and opened and
                    any(n["label"].casefold() == name.casefold() for n in nodes)):
                candidate = package_id(new.pop().removeprefix("package:"))
                installers = dev.shell("pm","list","packages","-i",candidate)
                if re.search(r"^package:"+re.escape(candidate)+r"\s+installer="+re.escape(STORE)+r"$",installers,re.M):
                    return candidate, True
                raise Skip("Could not verify installed package. Check this device manually.")
        time.sleep(2)
    raise Skip("Free install did not finish. Check Play manually; no confirmation was accepted.")
