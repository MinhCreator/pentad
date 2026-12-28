#!/usr/bin/env python3
"""One native request: inspect; explicitly grant a reviewed feature; run a bounded worker.

No extension is imported by Pentad. No command line is accepted from a search result or from
a manifest. This is a consent and lifecycle boundary for trusted local programs, not a sandbox.
"""
from __future__ import annotations

import contextlib
import ctypes
import fcntl
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from pentad_extension_package import BACKGROUND, POINT, Failure, need, owner_ok, snapshot, strict_json
from pentad_widgets import plugins_root

MAX_OWNERS = 32
DEADLINE = 5
STATE_LIMIT = 256 * 1024
DIGEST = re.compile(r"[a-f0-9]{64}")
cancelled = False


def state_dir(env):
    return Path(env.get("XDG_STATE_HOME") or Path(env.get("HOME") or "~").expanduser() / ".local/state") / "pentad"


def state_file(env):
    return state_dir(env) / "extension-grants-v1.json"


def state(env):
    try:
        fd = os.open(state_file(env), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_size <= STATE_LIMIT, "io")
        data = strict_json(stream.read(STATE_LIMIT + 1))
        need(isinstance(data, dict) and data.get("schemaVersion") == 1 and isinstance(data.get("owners"), dict), "io")
        return data["owners"]


def grants_for(owners, package):
    entry = owners.get(package["ownerId"], {})
    need(isinstance(entry, dict), "io")
    same = entry.get("revision") == package["revision"]
    granted = entry.get("grants", []) if same else []
    need(isinstance(granted, list) and len(granted) <= 9 and all(isinstance(k, str) for k in granted), "io")
    return granted, bool(entry and not same)


@contextlib.contextmanager
def lock(env, name):
    folder = state_dir(env) / "extension-locks"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(folder / name, os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR | os.O_NONBLOCK, 0o600)
    try:
        need(stat.S_ISREG(os.fstat(fd).st_mode), "io")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure("busy") from None
        yield
    finally:
        os.close(fd)


def write_state(owners, env):
    data = json.dumps(dict(schemaVersion=1, owners=owners), sort_keys=True, separators=(",", ":")).encode()
    need(len(data) <= STATE_LIMIT, "io")
    folder = state_dir(env)
    fd, path = tempfile.mkstemp(prefix=".extension-grants-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, state_file(env))
    finally:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def listing(request, env):
    ids = request.get("ids")
    need(isinstance(ids, list) and len(ids) <= MAX_OWNERS and all(owner_ok(i) for i in ids) and len(set(ids)) == len(ids))
    owners = state(env)
    budget = [64 * 1024 * 1024]
    items = []
    for owner in ids:
        try:
            p, _ = snapshot(owner, env, budget)
            granted, changed = grants_for(owners, p)
            need(isinstance(granted, list), "io")
            for action in p["actions"]:
                action["enabled"] = action["id"] in granted
            if p["background"]:
                p["background"]["enabled"] = BACKGROUND in granted
            p["reason"] = "changed" if changed else ""
        except (OSError, ValueError, UnicodeError, RecursionError, Failure) as error:
            p = dict(ownerId=owner, title=owner, kind="extension", version="", revision="", actions=[], background=None,
                     available=False, reason="missing" if isinstance(error, FileNotFoundError) else "invalid")
        items.append(p)
    return dict(ok=True, items=items)


def projected(action, context):
    need(isinstance(context, dict) and context.get("kind") in action["kinds"])
    need(set(context) == {"kind", *action["fields"]})
    for key in action["fields"]:
        value = context[key]
        need(isinstance(value, str) and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value))
        if key == "desktopId":
            need(len(value) <= 255 and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*\.desktop", value))
        elif key == "path":
            need(value.startswith("/") and not value.startswith("//") and len(value.encode()) <= 4096)
        else:
            raise Failure("invalid")
    return context


def run_worker(code, payload, env, allowed, *, timeout=DEADLINE):
    # The child has a fresh interpreter, no local/site imports and no inherited credentials in its
    # environment. As a normal local user process it can still access that user's files/services.
    child_env = {key: env[key] for key in ("HOME", "LANG", "LC_ALL", "DISPLAY", "WAYLAND_DISPLAY",
                 "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME",
                 "XDG_STATE_HOME", "XDG_RUNTIME_DIR") if env.get(key)}
    child_env["PATH"] = os.defpath
    parent = os.getpid()
    prctl = ctypes.CDLL(None, use_errno=True).prctl

    def stop_with_parent():
        if prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
            os._exit(125)

    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"
    with tempfile.TemporaryFile() as script, tempfile.TemporaryFile() as source:
        script.write(code)
        script.flush()
        script.seek(0)
        source.write(data)
        source.seek(0)
        need(not cancelled and allowed(), "cancelled")
        process = subprocess.Popen([sys.executable, "-I", "-B", "-S", f"/proc/self/fd/{script.fileno()}"],
                                   pass_fds=(script.fileno(),), cwd="/", env=child_env, stdin=source,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                                   preexec_fn=stop_with_parent)
        try:
            end = time.monotonic() + timeout
            while True:
                need(not cancelled and allowed(), "cancelled")
                left = end - time.monotonic()
                need(left > 0, "timeout")
                # Keep the leader unreaped until after killpg so Linux cannot reuse its group ID.
                status = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if status is None:
                    time.sleep(min(0.10, left))
                    continue
                need(status.si_code == os.CLD_EXITED and status.si_status == 0, "failed")
                return dict(ok=True)
        finally:
            # Even a successful worker may not leave its process group running in the background.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def dispatch(request, env=os.environ):
    need(isinstance(request, dict))
    op = request.get("operation")
    if op == "list":
        return listing(request, env)
    need(op in ("grant", "run"))
    owner, key, revision = (request.get(k) for k in ("ownerId", "id", "revision"))
    need(owner_ok(owner) and isinstance(key, str) and isinstance(revision, str) and DIGEST.fullmatch(revision))
    folder = plugins_root(env) / owner
    identity = os.stat(folder, follow_symlinks=False)
    p, script = snapshot(owner, env)
    verified = os.stat(folder, follow_symlinks=False)
    need((identity.st_dev, identity.st_ino, identity.st_ctime_ns) ==
         (verified.st_dev, verified.st_ino, verified.st_ctime_ns) and p["revision"] == revision, "changed")
    a = next((a for a in p["actions"] if a["id"] == key), None)
    is_job = key == BACKGROUND and p["background"] is not None
    need(a is not None or is_job)
    if op == "grant":
        enabled = request.get("enabled")
        need(type(enabled) is bool)
        with lock(env, "grants"):
            owners = state(env)
            old, _ = grants_for(owners, p)
            need(isinstance(old, list), "io")
            new = sorted(({*old, key} if enabled else set(old) - {key}))
            if new:
                owners[owner] = dict(revision=revision, grants=new)
            else:
                owners.pop(owner, None)
            write_state(owners, env)
        return dict(ok=True)
    granted, _ = grants_for(state(env), p)
    need(isinstance(granted, list) and key in granted, "denied")
    if is_job:
        need(request.get("context", {}) == {})
        payload = dict(apiVersion=1, event="background.tick")
    else:
        payload = dict(apiVersion=1, event=POINT, actionId=key, context=projected(a, request.get("context")))

    def still_enabled():
        try:
            s = os.stat(folder, follow_symlinks=False)
            grants, _ = grants_for(state(env), p)
            return s.st_ino == identity.st_ino and s.st_dev == identity.st_dev and s.st_ctime_ns == identity.st_ctime_ns and key in grants
        except (OSError, ValueError, Failure):
            return False

    with lock(env, "owner-" + owner), contextlib.ExitStack() as slots:
        for i in range(2):
            try:
                slots.enter_context(lock(env, "slot-" + str(i)))
                break
            except Failure as err:
                if str(err) != "busy" or i == 1:
                    raise
        return run_worker(script, payload, env, still_enabled)


def main():
    def cancel(*_):
        global cancelled
        cancelled = True
    signal.signal(signal.SIGTERM, cancel)
    signal.signal(signal.SIGINT, cancel)
    try:
        data = sys.stdin.buffer.readline(32769)
        need(len(data) <= 32768)
        out = dispatch(strict_json(data))
    except Failure as error:
        out = dict(ok=False, reason=str(error))
    except FileNotFoundError:
        out = dict(ok=False, reason="missing")
    except (OSError, ValueError, OverflowError, TypeError, RecursionError, AttributeError):
        out = dict(ok=False, reason="io")
    print(json.dumps(out, ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
