#!/usr/bin/env python3
"""Copy or link Feature Scout into the selected tools' user skill folders."""
import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "skills/feature-scout"
MARKER = ".installed-by-feature-scout"


def destinations():
    home = Path.home()
    return {
        "claude": Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude")) / "skills",
        "codex": Path(os.getenv("AGENTS_HOME", home / ".agents")) / "skills",
        "agy": Path(os.getenv("GEMINI_HOME", home / ".gemini")) / "skills",
    }


def owned(dst):
    if dst.is_symlink():
        return dst.resolve() == SOURCE
    return dst.is_dir() and (dst / MARKER).is_file()


def install(root, link):
    root.mkdir(parents=True, exist_ok=True)
    dst = root / SOURCE.name
    with tempfile.TemporaryDirectory(dir=root.parent) as temp:
        stage = Path(temp) / SOURCE.name
        if link:
            stage.symlink_to(SOURCE, target_is_directory=True)
        else:
            shutil.copytree(SOURCE, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            (stage / MARKER).write_text("feature-scout\n", encoding="utf8")
        backup = None
        if dst.exists() or dst.is_symlink():
            if owned(dst):
                backup = Path(temp) / "previous"
            else:
                folder = root.parent / "feature-scout-backups"
                folder.mkdir(exist_ok=True)
                backup = folder / (SOURCE.name + "-" + str(time.time_ns()))
                print("Keeping previous skill at", backup)
            dst.rename(backup)
        try:
            stage.rename(dst)
        except OSError:
            if backup:
                backup.rename(dst)
            raise
    print("Linked" if link else "Copied", dst)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    paths = destinations()
    for tool in paths:
        p.add_argument("--" + tool, action="store_true")
    p.add_argument("--link", action="store_true")
    p.add_argument("--uninstall", action="store_true")
    a = p.parse_args()
    choices = [tool for tool in paths if getattr(a, tool)] or [tool for tool in paths if shutil.which(tool)]
    if not choices:
        p.error("Select --claude, --codex or --agy.")
    for tool in choices:
        dst = paths[tool] / SOURCE.name
        if a.uninstall:
            if owned(dst):
                dst.unlink() if dst.is_symlink() else shutil.rmtree(dst)
                print("Removed", dst)
            else:
                print("No managed install at", dst)
        else:
            install(paths[tool], a.link)


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        sys.exit(str(exc))
