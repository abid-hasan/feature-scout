"""Evidence derivatives. Mark only the exact stored frame; record silent, bounded clips."""
import os
import re
import shlex
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import uuid
import zlib
from pathlib import Path

import android as ad
import reports as rp


def mark(out, s, shot, number, box):
    path = rp.screenshot_path(out, s["slug"], shot)
    rp.check_image(path)
    if number is not None:
        boxes = s.get("capture_nodes", {}).get(shot, [])
        if not 1 <= number <= min(64, len(boxes)):
            raise ad.Error("No such element in the saved screenshot. Use full-frame coordinates.")
        box = boxes[number-1]
    if not box:
        raise ad.Error("Supply an element number or a pixel rectangle.")
    data = path.read_bytes()
    w,h,depth,mode,compression,filt,interlace = struct.unpack_from(">IIBBBBB", data, 16)
    if (depth,mode,compression,filt,interlace) != (8,2,0,0,0) or not (0 < w*h <= 33554432):
        raise ad.Error("Mark accepts full RGB screenshots saved by scout.")
    x,y,r,b = box
    if not (0 <= x < r <= w and 0 <= y < b <= h):
        raise ad.Error("Box outside saved image.")
    chunks, pos = [], 8
    while pos+12 <= len(data):
        n, tag = struct.unpack_from(">I4s",data,pos)
        if pos+12+n > len(data):
            raise ad.Error("Damaged screenshot.")
        if tag == b"IDAT":
            chunks.append(data[pos+8:pos+8+n])
        pos += n+12
    stride = 1+w*3
    try:
        raw = zlib.decompressobj().decompress(b"".join(chunks), h*stride+1)
    except zlib.error as exc:
        raise ad.Error("Damaged screenshot pixels.") from exc
    if len(raw) != h*stride or any(raw[i] for i in range(0,len(raw),stride)):
        raise ad.Error("Use an original scout screenshot.")
    rgb = bytearray(b"".join(raw[i+1:i+stride] for i in range(0,len(raw),stride)))
    thick = max(2, min(8, max(w,h)//400))
    for line in range(y,b):
        left = (line*w+x)*3
        width = r-x
        if line-y < thick or b-line <= thick:
            rgb[left:left+width*3] = b"\xff\0\0"*width
        else:
            size = min(thick,width)*3
            rgb[left:left+size] = rgb[left+width*3-size:left+width*3] = b"\xff\0\0"*(size//3)
    frame = ad.Frame(struct.pack("<III",w,h,3) + rgb)
    for i in range(1,1000):
        dst = rp.screenshot_path(out,s["slug"], f"{path.stem}-box{i}.png")
        if not dst.exists():
            rp.write(dst,frame.png())
            s.setdefault("marks", []).append([shot,dst.name])
            return dst.name
    raise ad.Error("Too many marked copies.")


def convert(mp4, deadline):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return mp4
    gif = mp4.with_suffix(".gif")
    try:
        ad.run([ffmpeg,"-v","error","-nostdin","-n","-i",mp4,"-an","-vf",
                "fps=6,scale='min(480,iw)':-2:flags=lanczos","-loop","0",gif],
               timeout=max(.05,min(15,deadline-time.time())))
    except ad.Error:
        gif.unlink(missing_ok=True)
        return mp4
    return gif


def record(dev, s, out, name, seconds, focus, gesture=None):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,64}",name) or not 1 <= seconds <= 60:
        raise ad.Error("Use a short lowercase clip label and 1–60 seconds.")
    directory = rp.screenshot_path(out,s["slug"],name+".png").parent
    directory.mkdir(parents=True,exist_ok=True)
    clips = s.setdefault("clips",[])
    if any(c["name"] == name for c in clips):
        raise ad.Error("Use a unique clip name. Record within the remaining session budget.")
    if rp.remaining(s) < seconds+2:
        raise ad.Error("Insufficient time for this clip.")
    if shutil.disk_usage(directory).free < 256 * 1024**2:
        raise ad.Error("Less than 256 MiB available for motion evidence.")
    focus(dev,s["package"])
    entry = dict(name=name, status="interrupted")
    clips.append(entry)
    rp.save(out,s)
    remote = "/data/local/tmp/feature-scout-" + uuid.uuid4().hex + ".mp4"
    argv = ["screenrecord","--time-limit",str(seconds),"--bit-rate","2000000",remote]
    proc = None
    deadline = s["started"] + s["seconds"]
    stop = threading.Event()
    errors = []
    watcher = None
    def watch():
        while not stop.is_set():
            try:
                focus(dev,s["package"])
            except (ad.Error,OSError) as exc:
                errors.append(str(exc))
                return
            stop.wait(.2)
    def start_capture():
        nonlocal proc, watcher
        if deadline-time.time() < seconds+1:
            raise ad.Error("Insufficient capture time after gesture validation.")
        proc = subprocess.Popen([*dev.prefix,"shell",shlex.join(argv)],stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        watcher = threading.Thread(target=watch,daemon=True)
        watcher.start()
        time.sleep(.25)
        if proc.poll() is not None:
            raise ad.Error("Android screenrecord did not start.")
    try:
        if gesture:
            gesture(start_capture)
        else:
            start_capture()
        end = min(time.time()+seconds+3,deadline)
        while proc.poll() is None:
            if errors:
                raise ad.Error("Clip discarded because focus changed.")
            if time.time() >= end:
                raise ad.Error("Recording timed out.")
            time.sleep(.2)
        focus(dev,s["package"])
        stop.set()
        watcher.join()
        if errors:
            raise ad.Error("Clip discarded because focus changed.")
        if proc.returncode:
            raise ad.Error("Android screenrecord failed.")
        data = dev.adb("exec-out","cat",remote,binary=True)
        if data[4:8] != b"ftyp":
            raise ad.Error("Android returned an incomplete MP4.")
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            mp4 = Path(tmp)/ (name+".mp4")
            mp4.write_bytes(data)
            result = convert(mp4,deadline)
            if any((directory / f.name).exists() for f in (mp4, result)):
                raise ad.Error("Clip already exists.")
            os.replace(mp4, directory / mp4.name)
            entry.update(status="saved", file=mp4.name)
            if result != mp4:
                os.replace(result, directory / result.name)
                entry["preview"] = result.name
        return mp4.name
    finally:
        stop.set()
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        if watcher:
            watcher.join()
        try:
            dev.shell("rm","-f",remote)
        except ad.Error:
            pass
