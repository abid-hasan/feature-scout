"""A fresh, time-limited CLI invocation for reading one evidence packet."""
import json
import contextlib
import os
import re
import signal
import subprocess
import time

from android import Error, Quota


def request(work, prompt, agent, model, deadline, stop=None):
    from batch import cli_args, kill_group, LIMIT
    cmd = cli_args(agent,model,prompt)
    result = work / "answer.txt"
    log = work / "output.log"
    if agent == "codex":
        cmd[cmd.index("workspace-write")] = "read-only"
        cmd[-1:-1] = ["-o",str(result.resolve())]
    elif agent == "claude":
        cmd[cmd.index("Read,Bash")] = "Read"
        cmd.remove("Bash(python3 client.py *)")
    if time.time() >= deadline:
        raise Error("Reading budget expired.")
    errors = work / "errors.log"
    with log.open("wb") as output, errors.open("wb") as stderr:
        proc = subprocess.Popen(cmd,cwd=work,stdin=subprocess.DEVNULL,stdout=output,stderr=stderr,
                                start_new_session=True)
        try:
            while proc.poll() is None:
                if time.time() >= deadline or (stop and stop.is_set()):
                    raise Error("Evidence reading timed out or was interrupted.")
                time.sleep(.15)
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid,signal.SIGTERM)
            kill_group(proc)
    from batch import tail_text
    if LIMIT.search(tail_text(errors)+"\n"+tail_text(log)):
        raise Quota("Provider usage limit.")
    if proc.returncode:
        diagnostic=tail_text(errors) or tail_text(log)
        lines=[s.strip() for s in diagnostic.splitlines() if s.strip()]
        reason=next((s for s in reversed(lines) if re.search(r"permission|denied|sandbox|error:|fatal:",s,re.I)),
                    lines[-1] if lines else "No diagnostic.")
        raise Error(f"Evidence reader exited {proc.returncode}: {reason[:350]}")
    source = result if agent == "codex" else log
    if not source.is_file() or source.stat().st_size > 2_000_000:
        raise Error("Missing or oversized reader answer.")
    value = source.read_text(encoding="utf8").strip()
    return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", value))
