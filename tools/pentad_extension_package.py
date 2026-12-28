"""Read the installed plugin folder by descriptor; never import its code.

Extension API v1 has one flat Python worker. The *entire* package (and its installed
directory identity) is fingerprinted. The exact worker bytes read during verification
are the ones run. Symlinks, writable aliases, special files and unbounded scans fail closed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat

from pentad_widgets import MAX_FILE, MAX_FILES, MAX_MANIFEST, MAX_TREE, MARKER, plugins_root

POINT = "spotlight.result"
BACKGROUND = "@background"
OWNER = re.compile(r"[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*")
SYMBOL = re.compile(r"[a-z][a-z0-9-]{0,47}")
WORKER = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*\.py")
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?", re.ASCII)
LABEL_BAD = re.compile(r"[<>\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
REG = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


class Failure(Exception):
    """Stable non-sensitive failure code; never echo worker output, paths, or request data."""


def need(test, reason="invalid"):
    if not test:
        raise Failure(reason)


def owner_ok(s):
    return isinstance(s, str) and len(s) <= 100 and OWNER.fullmatch(s) and s not in ("pentad", "constructor") and not s.startswith("pentad.")


def label(s):
    return isinstance(s, str) and 0 < len(s.encode("utf-16-le", "surrogatepass")) // 2 <= 64 and s == s.strip() and not LABEL_BAD.search(s)


def symbol(s):
    return isinstance(s, str) and SYMBOL.fullmatch(s) and s != "constructor"


def strict_json(data):
    def pairs(items):
        result = dict(items)
        need(len(result) == len(items))
        return result
    return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=lambda _: need(False))


def keys(obj, supported):
    return isinstance(obj, dict) and obj.keys() <= set(supported)


def descriptor(m, owner):
    need(isinstance(m, dict) and m.get("id") == owner and owner_ok(owner) and label(m.get("name")))
    need(type(m.get("apiVersion")) is int and m["apiVersion"] == 1)
    version = m.get("version")
    need(isinstance(version, str) and len(version) <= 80 and VERSION.fullmatch(version))
    kind = m.get("kind", "widget")
    need(kind in ("extension", "widget"))
    if kind == "extension":
        need(isinstance(m.get("$schema", ""), str))
        need(keys(m, ("$schema", "kind", "id", "name", "version", "apiVersion", "contributes")))
    else:
        need(isinstance(m.get("entry"), str) and m["entry"].endswith(".qml") and isinstance(m.get("allowedSlots"), list) and m["allowedSlots"])
    c = m.get("contributes")
    need(keys(c, ("apiVersion", "worker", "hooks", "background")) and type(c.get("apiVersion")) is int and c["apiVersion"] == 1)
    name = c.get("worker")
    need(isinstance(name, str) and len(name) <= 100 and WORKER.fullmatch(name))
    hooks = c.get("hooks", {})
    need(keys(hooks, (POINT,)))
    actions = hooks.get(POINT, [])
    need(isinstance(actions, list) and len(actions) <= 8 and (actions or "background" in c))
    seen = set()
    normalized = []
    for a in actions:
        need(keys(a, ("id", "title", "icon", "kinds", "fields")))
        key = a.get("id")
        need(symbol(key) and key not in seen and label(a.get("title")) and symbol(a.get("icon", "info")))
        seen.add(key)
        kinds = a.get("kinds")
        need(isinstance(kinds, list) and 0 < len(kinds) <= 2 and all(k in ("app", "file") for k in kinds) and len(set(kinds)) == len(kinds))
        fields = a.get("fields", [])
        need(fields == [] or (kinds == ["app"] and fields == ["desktopId"]) or (kinds == ["file"] and fields == ["path"]))
        normalized.append(dict(id=key, title=a["title"], icon=a.get("icon", "info"), kinds=kinds, fields=fields))
    background = None
    if "background" in c:
        job = c["background"]
        need(keys(job, ("title", "intervalSeconds")) and label(job.get("title")) and type(job.get("intervalSeconds")) is int and 60 <= job["intervalSeconds"] <= 86400)
        background = dict(title=job["title"], intervalSeconds=job["intervalSeconds"])
    return dict(ownerId=owner, title=m["name"], version=version, kind=kind, actions=normalized, background=background), name


def read_regular(directory, name, max_bytes):
    fd = os.open(name, REG, dir_fd=directory)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= max_bytes)
        chunks, size = [], 0
        while size <= max_bytes:
            block = os.read(fd, min(65536, max_bytes + 1 - size))
            if not block:
                break
            chunks.append(block)
            size += len(block)
        after = os.fstat(fd)
        need(before.st_size == size <= max_bytes and before.st_ctime_ns == after.st_ctime_ns, "changed")
        return b"".join(chunks)
    finally:
        os.close(fd)


def snapshot(owner, env, budget=None):
    need(owner_ok(owner))
    plug_fd = os.open(plugins_root(env), DIR)
    try:
        root = os.open(owner, DIR, dir_fd=plug_fd)
    finally:
        os.close(plug_fd)
    try:
        manifest = read_regular(root, "manifest.json", MAX_MANIFEST)
        report, worker = descriptor(strict_json(manifest), owner)
        digest = hashlib.sha256()
        identity = os.fstat(root)
        # Reinstalling the same bytes in a different folder does not inherit approval.
        digest.update(f"pentad-extension-v1:{identity.st_dev}:{identity.st_ino}:{identity.st_ctime_ns}\n".encode())
        nodes = total = 0
        code = None

        def walk(directory, prefix="", depth=0):
            nonlocal code, nodes, total
            need(depth <= 12)
            names = []
            with os.scandir(directory) as entries:
                for entry in entries:
                    nodes += 1
                    need(nodes <= MAX_FILES)
                    if prefix == "" and entry.name == ".git":
                        continue  # git history is not part of an installed package
                    names.append(entry.name)
            for name in sorted(names):
                need(len(name) <= 100 and (name == MARKER or re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9._+-]*", name)))
                rel = prefix + name
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    child = os.open(name, DIR, dir_fd=directory)
                    try:
                        walk(child, rel + "/", depth + 1)
                    finally:
                        os.close(child)
                else:
                    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX_FILE)
                    need(total + info.st_size <= MAX_TREE and (budget is None or info.st_size <= budget[0]))
                    limit = min(MAX_FILE, MAX_TREE - total, budget[0] if budget is not None else MAX_FILE)
                    data = read_regular(directory, name, limit)
                    total += len(data)
                    if budget is not None:
                        budget[0] -= len(data)
                    if rel == "manifest.json":
                        need(data == manifest, "changed")
                    if rel == worker:
                        code = data
                    # Reverting edited bytes or recreating a file does not resurrect stale consent.
                    stamp = f"{info.st_dev}:{info.st_ino}:{info.st_ctime_ns}:{info.st_mode}:".encode()
                    digest.update(rel.encode() + b"\x00" + stamp + hashlib.sha256(data).digest())

        walk(root)
        need(code is not None and bool(code))
        need(os.fstat(root).st_ctime_ns == identity.st_ctime_ns, "changed")
        report.update(revision=digest.hexdigest(), available=True, reason="")
        return report, code
    finally:
        os.close(root)
