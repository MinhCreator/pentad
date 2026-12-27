"""Local filesystem statistics and reviewed actions for the telemetry popover."""

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import sys
import tempfile


def mounts(lines, home, destinations=None):
    groups = {}
    boundaries = set()
    for line in lines:
        fields = line.split()
        target = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
        boundaries.add(target)
        source = fields[fields.index("-") + 2]
        if target != "/" and not source.startswith("/dev/"):
            continue
        if target.startswith(("/dev/", "/run/credentials/", "/sys/", "/proc/")):
            continue
        groups.setdefault(source, []).append(target)

    volumes = []
    for paths in groups.values():
        paths.sort(key=lambda p: (p != "/", p != "/home", len(p)))
        labels = [p for p in paths if p == "/" or home == p or home.startswith(p + "/")]
        for path in paths:
            try:
                info = os.statvfs(path)
            except OSError:
                continue
            if info.f_blocks:
                if (destinations is not None and not labels and path.startswith(("/mnt/", "/media/", "/run/media/"))
                        and os.access(path, os.W_OK) and not info.f_flag & os.ST_RDONLY):
                    destinations.append(dict(path=path, device=str(os.stat(path).st_dev),
                                             free=info.f_bavail * info.f_frsize))
                volumes.append(dict(name=" · ".join(labels) or path,
                                    total=info.f_blocks * info.f_frsize,
                                    used=(info.f_blocks - info.f_bfree) * info.f_frsize,
                                    free=info.f_bavail * info.f_frsize))
                break
    return volumes, boundaries


def scan(home, boundaries, details=False):
    largest = []
    caches = {}
    sizes = {}
    links = set()
    partial = False

    def skipped(_error):
        nonlocal partial
        partial = True

    # fwalk opens directories relative to their parent and never follows symlinks.
    cache_paths = {os.path.join(home, name) + "/": name for name in CACHE_DIRS} if details else {}
    for path, dirs, files, fd in os.fwalk(home, onerror=skipped):
        cache = next((name for prefix, name in cache_paths.items() if (path + "/").startswith(prefix)), None)
        dirs[:] = [d for d in dirs if os.path.join(path, d) not in boundaries]
        top = os.path.relpath(path, home).split(os.sep)[0]
        if top != ".":
            sizes.setdefault(top, 0)
        for name in files:
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError as error:
                skipped(error)
                continue
            if info.st_nlink > 1:
                key = (info.st_dev, info.st_ino)
                if key in links:
                    continue
                links.add(key)
            if details and stat.S_ISREG(info.st_mode):
                location = os.path.join(path, name)
                if info.st_blocks:
                    largest.append((info.st_blocks * 512, location))
                    if len(largest) >= 128:
                        largest = sorted(largest, reverse=True)[:20]
                if cache:
                    caches[cache] = caches.get(cache, 0) + info.st_blocks * 512
            sizes[top] = sizes.get(top, 0) + info.st_blocks * 512

    folders = [dict(name=name, size=size, url=(Path(home) / name).as_uri())
               for name, size in sorted(sizes.items(), key=lambda pair: -pair[1])]
    if details:
        return dict(folders=folders[:30], partial=partial,
                    files=[dict(name=os.path.relpath(path, home), size=size, url=Path(path).parent.as_uri())
                           for size, path in sorted(largest, reverse=True)[:20]],
                    caches=[dict(name=k, size=v) for k, v in sorted(caches.items(), key=lambda x: -x[1])])
    return dict(folders=folders, partial=partial)


CACHE_DIRS = (".cache/thumbnails", ".cache/pip/http-v2", ".cache/go-build", ".npm/_cacache")


def processes(proc=Path("/proc")):
    rows = []
    for path in proc.glob("[0-9]*"):
        try:
            rss = int((path / "statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            name = (path / "comm").read_text(errors="replace").strip()
        except (OSError, ValueError, IndexError):
            continue
        if rss:
            rows.append(dict(name=name, pid=path.name, size=rss))
    return sorted(rows, key=lambda row: -row["size"])[:15]


def snapshots(home):
    rows = []
    for base in dict.fromkeys((Path("/"), home.parent, home)):
        folder = base / ".snapshots"
        try:
            if folder.is_symlink():
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False) and entry.stat().st_ino == 256:
                        rows.append(entry.path)
        except OSError:
            continue
    return sorted(rows, reverse=True)


def require(condition):
    if not condition:
        raise ValueError("unavailable")


def folder_in_home(home, relative):
    require(isinstance(relative, str) and not Path(relative).is_absolute())
    folder = home / relative
    require(folder.resolve(strict=True) == folder and folder.is_dir() and folder.is_relative_to(home))
    return folder


def inventory(folder, boundaries):
    """Fingerprint exactly what was reviewed. Refuse mounts, links and special files."""
    require(not any(p == str(folder) or p.startswith(str(folder) + "/") for p in boundaries))
    require(folder.is_dir() and folder.resolve(strict=True) == folder)
    digest = hashlib.sha256()
    size = count = 0

    for path, dirs, files, fd in os.fwalk(folder, onerror=raise_error):
        for name in ["."] + sorted(dirs + files):
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(info.st_uid == os.getuid())
            if stat.S_ISDIR(info.st_mode):
                require(info.st_ino != 256 and os.access(name, os.W_OK, dir_fd=fd))
            else:
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
                count += 1
                size += info.st_size
            # Renaming the reviewed directory changes only its own ctime.
            location = os.path.relpath(path, folder)
            changed = 0 if location == "." and name == "." else info.st_ctime_ns
            digest.update(repr((location, name, info.st_dev, info.st_ino, info.st_size,
                                info.st_mode, info.st_mtime_ns, changed)).encode("utf-8", "surrogateescape"))
        dirs.sort()
    return dict(token=digest.hexdigest(), size=size, count=count)


def plan(home, request, boundaries, destinations):
    relative = request["source"]
    source = folder_in_home(home, relative)
    require(source != home and str(source.relative_to(home)) == relative)
    result = dict(source=relative, action=request["action"])
    if request["action"] == "clean":
        require(relative in CACHE_DIRS)
    else:
        require(request["action"] == "move" and all(not part.startswith(".") for part in Path(relative).parts))
        target = next((v for v in destinations if v["path"] == request["target"]
                       and v["device"] == request["device"]), None)
        require(target and str(source.stat().st_dev) != target["device"])
        mount = Path(target["path"])
        destination = mount / source.name
        require(mount.resolve(strict=True) == mount and not os.path.lexists(destination))
        require(not mount.is_relative_to(source) and not source.is_relative_to(mount))
        result.update(target=str(mount), device=target["device"], destination=str(destination))
    result.update(inventory(source, boundaries))
    if result["action"] == "move":
        require(result["size"] < target["free"])
    return result


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.digest()


def sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def exchange(left, right):
    # Atomic exchange keeps the original path usable even if the UI closes mid-move.
    if ctypes.CDLL(None, use_errno=True).renameat2(-100, os.fsencode(left), -100, os.fsencode(right), 2):
        raise OSError(ctypes.get_errno(), "renameat2")


def in_use(folder):
    prefix = str(folder) + "/"
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            for entry in (proc / "cwd", proc / "exe", *(proc / "fd").iterdir()):
                try:
                    path = os.readlink(entry)
                except OSError:
                    continue
                if path == str(folder) or path.startswith(prefix):
                    return True
            with (proc / "maps").open(errors="replace") as stream:
                if any(prefix in line for line in stream):
                    return True
        except OSError:
            continue
    return False


def execute(home, request, boundaries, destinations):
    reviewed = plan(home, request, boundaries, destinations)
    require(request == reviewed)
    source = home / reviewed["source"]
    require(not in_use(source))
    if reviewed["action"] == "clean":
        require(inventory(source, boundaries)["token"] == reviewed["token"])
        shutil.rmtree(source)
        return
    destination = Path(reviewed["destination"])
    # Create exclusively. Only our private staging directory is removed on failure.
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".pentad-copy-") as stage:
        copied = Path(stage) / "data"
        shutil.copytree(source, copied, symlinks=True)
        verified = 0
        for path, dirs, files in os.walk(copied, topdown=False, onerror=raise_error):
            for name in dirs:
                require(not (Path(path) / name).is_symlink())
            for name in files:
                item = Path(path) / name
                require(not item.is_symlink() and file_hash(item) == file_hash(source / item.relative_to(copied)))
                with item.open("rb") as stream:
                    os.fsync(stream.fileno())
                verified += 1
            sync_directory(path)
        require(verified == reviewed["count"])
        require(plan(home, reviewed, boundaries, destinations) == reviewed)
        require(str(destination.parent.stat().st_dev) == reviewed["device"])
        # RENAME_NOREPLACE prevents overwriting an item created during the copy.
        if ctypes.CDLL(None, use_errno=True).renameat2(-100, os.fsencode(copied), -100, os.fsencode(destination), 1):
            raise OSError(ctypes.get_errno(), "renameat2")
    sync_directory(destination.parent)
    # Never auto-remove the original on an exception. Only discard it after
    # verifying the switch and checking for processes still using the old path.
    require(not in_use(source))
    require(inventory(source, boundaries)["token"] == reviewed["token"])
    stage = Path(tempfile.mkdtemp(dir=source.parent, prefix=".pentad-move-"))
    link = stage / "original"
    try:
        link.symlink_to(destination, target_is_directory=True)
        exchange(source, link)
        try:
            require(source.samefile(destination) and not in_use(link))
            require(inventory(link, boundaries)["token"] == reviewed["token"])
            sync_directory(source.parent)
        except (ValueError, OSError):
            exchange(source, link)
            raise
        shutil.rmtree(link)
    finally:
        if link.is_symlink():
            link.unlink()
        if not link.exists():
            stage.rmdir()


def raise_error(error):
    raise error


def snapshot(request):
    home = Path.home().resolve()
    destinations = []
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as stream:
        volumes, boundaries = mounts(stream, str(home), destinations)
    result = {}
    if request.get("mode") == "scan":
        relative = request.get("folder", "")
        folder = folder_in_home(home, relative)
        result = scan(str(folder), boundaries, True)
        result.update(folder=relative, url=folder.as_uri())
        if relative:
            result["caches"] = []
    elif request.get("mode") == "plan":
        return dict(review=plan(home, request["item"], boundaries, destinations))
    elif request.get("mode") == "apply":
        execute(home, request["item"], boundaries, destinations)
        return snapshot({})
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value, *_ = line.split()
        memory[key] = int(value) * 1024
    total = memory["MemTotal:"]
    result.update(volumes=volumes, destinations=destinations, processes=processes(), snapshots=snapshots(home),
                  memory=dict(total=total, free=memory["MemAvailable:"], used=total - memory["MemAvailable:"]),
                  swap=dict(total=memory["SwapTotal:"], free=memory["SwapFree:"]))
    return result


def interrupted(_signum, _frame):
    raise SystemExit(1)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    try:
        print(json.dumps(snapshot(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})))
    except (OSError, ValueError, KeyError, shutil.Error):
        print(json.dumps(dict(error=True)))
        sys.exit(1)
