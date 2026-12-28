#!/usr/bin/env python3
"""Public desktop setup CLI/Settings file transport; no private config or network access."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

MAX_BYTES = 64 * 1024
HELP = """Usage:
  pentad desktop export [--name NAME] > pentad-desktop.json
  pentad desktop preview FILE
  pentad desktop apply FILE --confirm
  pentad desktop undo --confirm
  pentad desktop status TICKET
No setup is uploaded, no paths or private settings are exported, and no widgets are installed.
Apply and undo wait for the shell's durable write receipt. Use preview before applying."""

def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result

def decode(raw, limit=MAX_BYTES):
    if len(raw) > limit:
        raise ValueError("too large")
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates,
                        parse_constant=lambda value: (_ for _ in ()).throw(ValueError("invalid number")))
    if not isinstance(result, dict):
        raise ValueError("expected an object")
    return result

def read_import(path, limit=MAX_BYTES):
    if not isinstance(path, str) or not path:
        raise ValueError("invalid path")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("not a file")
        return decode(stream.read(limit + 1), limit)

def save_export(file, home=None):
    if not isinstance(file, dict) or file.get("format") != "pentad-desktop" or file.get("version") != 1:
        raise ValueError("invalid desktop")
    raw = json.dumps(file, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    if len(raw) > MAX_BYTES:
        raise ValueError("too large")
    # Local, unique private file. Never overwrites or publishes anything. The public
    # manifest itself has already been strictly selected and validated by the shell.
    fd, path = tempfile.mkstemp(prefix="pentad-desktop-", suffix=".json", dir=home or Path.home())
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(path)
        raise
    return path

def payload(args):
    parser = argparse.ArgumentParser(prog="pentad desktop", description=HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("export")
    export.add_argument("--name", default="My desktop")
    sub.add_parser("preview").add_argument("file")
    apply = sub.add_parser("apply")
    apply.add_argument("file")
    apply.add_argument("--confirm", action="store_true", required=True)
    undo = sub.add_parser("undo")
    undo.add_argument("--confirm", action="store_true", required=True)
    sub.add_parser("status").add_argument("ticket")
    values = parser.parse_args(args)
    result = {"action": values.action}
    if values.action == "export":
        result["name"] = values.name
    elif values.action in {"preview", "apply"}:
        result["file"] = read_import(values.file)
    if values.action in {"apply", "undo"}:
        result["confirmed"] = True
    if values.action == "status":
        result["ticket"] = values.ticket
    return result

def run(binary, install_root, request, wait=30, namespace="desktop"):
    def call(data):
        result = subprocess.run([binary, "ipc", "--path", install_root, "call",
                                 "pentad", "request", namespace,
                                 json.dumps(data, ensure_ascii=False, separators=(",", ":"))],
                                text=True, capture_output=True, timeout=5, check=False)
        if result.returncode:
            raise RuntimeError("Cannot reach the running Pentad shell.")
        return json.loads(result.stdout)
    reply = call(request)
    deadline = time.monotonic() + wait
    ticket = reply.get("ticket")
    while reply.get("pending") is True and isinstance(ticket, str):
        if time.monotonic() >= deadline:
            return {"ok": False, "reason": "timeout", "ticket": ticket}
        time.sleep(0.15)
        try:
            reply = call({"action": "status", "ticket": ticket})
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            return {"ok": False, "reason": "unconfirmed", "ticket": ticket}
    return reply

def show(reply, as_json=False):
    if not reply.get("ok"):
        print(json.dumps(reply, ensure_ascii=False) if as_json else
              "Desktop setup: " + str(reply.get("reason", "failed")) +
              (f"; check status {reply['ticket']}" if reply.get("ticket") else "") +
              (f"; review: {', '.join(reply['partial'])}" if reply.get("partial") else ""), file=sys.stderr)
        return 1
    if "file" in reply:
        print(json.dumps(reply["file"], ensure_ascii=False, indent=2))
    elif as_json or "summary" in reply:
        print(json.dumps(reply, ensure_ascii=False, indent=2))
    else:
        print("Desktop setup: " + str(reply.get("reason", "complete")))
    return 0

def main(args):
    try:
        if not args:
            action = decode(sys.stdin.buffer.read(MAX_BYTES + 1))
            if action.get("operation") == "read-import":
                reply = {"ok": True, "file": read_import(action.get("path"))}
            elif action.get("operation") == "save-export":
                reply = {"ok": True, "path": save_export(action.get("file"))}
            else:
                raise ValueError("invalid operation")
            print(json.dumps(reply, ensure_ascii=False))
            return 0
        if args[0] == "payload":
            if len(args) == 1 or args[1] in {"-h", "--help", "help"}:
                print(HELP)
                return 0
            print(json.dumps(payload(args[1:]), ensure_ascii=False, separators=(",", ":")))
            return 0
        if args[0] == "run" and len(args) == 4:
            request = decode(sys.stdin.buffer.read(MAX_BYTES + 1))
            return show(run(args[1], args[2], request), args[3] == "1")
        raise ValueError("invalid usage")
    except (OSError, ValueError, UnicodeError, RecursionError, RuntimeError, subprocess.TimeoutExpired) as error:
        # Helper responses intentionally never contain file contents or full local error paths.
        if not args:
            print('{"ok":false,"reason":"invalid-desktop"}')
        else:
            print("Desktop setup could not complete: " + type(error).__name__, file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
