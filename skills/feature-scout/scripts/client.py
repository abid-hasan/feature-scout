#!/usr/bin/env python3
"""Send one scoped scout request from the per-app CLI workspace."""
import json
import os
import sys
import time
import uuid
from pathlib import Path


def main():
    job = Path.cwd()
    box = job / "mail"
    if not box.is_dir():
        sys.exit("Run this command inside the assigned app workspace.")
    key = uuid.uuid4().hex
    temp = box / (key + ".tmp")
    temp.write_text(json.dumps(sys.argv[1:], ensure_ascii=False), encoding="utf8")
    os.replace(temp, temp.with_suffix(".request"))
    answer = temp.with_suffix(".reply")
    end = time.monotonic() + 125
    while time.monotonic() < end:
        if answer.exists():
            packet = json.loads(answer.read_text(encoding="utf8"))
            answer.unlink()
            print(packet["message"])
            return int(not packet["ok"])
        time.sleep(.1)
    sys.exit("No reply from the batch controller within 125s.")


if __name__ == "__main__":
    sys.exit(main())
