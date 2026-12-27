#!/usr/bin/python3 -I
"""Offline recovery for Arch systems with a Btrfs root."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

BOOT = Path("/boot")
STORE = BOOT / "pentad"
CONFIG = Path("/etc/pentad-recovery.json")
STATUS = Path("/run/pentad-recovery")
LOCK = Path("/var/lib/pacman/db.lck")
ROOT = Path("/")
CMDLINE = Path("/proc/cmdline")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          text=True, timeout=600).stdout.strip()


def write(path, data, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data if isinstance(data, bytes) else data.encode())
            out.flush()
            # FAT uses mount-wide permissions. Never broaden access to boot secrets.
            if temp.stat().st_mode & 0o777 != mode:
                os.chmod(temp, mode)
            os.fsync(out.fileno())
            out.close()
            os.replace(temp, path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temp.unlink(missing_ok=True)


def digest(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size,
            f"Missing or empty file {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def mount(path, field):
    return run("findmnt", "-nro", field, "--mountpoint", str(path))


def check_layout(config):
    require(mount("/", "FSTYPE") == "btrfs", "Btrfs root required")
    require(mount("/", "UUID") == config["root_uuid"] and
            mount("/boot", "UUID") == config["boot_uuid"], "Wrong root or boot volume")
    require(all(re.fullmatch(r"[a-fA-F0-9-]+", config[k]) for k in ("root_uuid", "boot_uuid")), "Invalid volume UUID")
    require(config["loader"] in ("grub", "systemd-boot"), "Unsupported loader")
    require(config["generator"] in ("dracut", "mkinitcpio"), "Unknown generator")
    require(config.get("provider", "btrfs") in ("btrfs", "snapper", "timeshift"),
            "Unsupported snapshot provider")
    require(config.get("one_shot_tested") is True, "Test one-shot boot before enabling protection")
    require(not STORE.is_symlink() and BOOT.stat().st_uid == 0 and
            not BOOT.stat().st_mode & 0o022, "Unsafe boot directory")
    for path in ("usr", "etc", "var", "var/lib/pacman"):
        part = ROOT / path
        require(part.stat().st_dev == ROOT.stat().st_dev and part.stat().st_ino != 256,
                f"Separate {part} is unsupported")
    require(not (ROOT / "usr/lib/modules").is_symlink(), "Unsupported modules layout")
    if config["loader"] == "grub":
        grub = (BOOT / "grub/grub.cfg").read_text()
        require('set default="${saved_entry}"' in grub and "save_env next_entry" in grub,
                "GRUB must use saved defaults and one-shot entries")
        require(has_grub_menu(grub, BOOT / "grub/custom.cfg"),
                "Regenerate grub.cfg to include Pentad recovery entries")
    else:
        run("bootctl", "--esp-path=/boot", "is-installed")
        require(mount("/boot", "FSTYPE") == "vfat" and (BOOT / "loader/entries").is_dir(),
                "Mount the systemd-boot ESP at /boot")
    subvol = mount("/", "FSROOT").lstrip("/")
    require(re.fullmatch(r"[@A-Za-z0-9_./-]+", subvol) and ".." not in subvol,
            "Unsupported root subvolume")
    return subvol


def inspect_images(config, running=False):
    versions = {}
    files = []
    for directory in sorted((ROOT / "usr/lib/modules").glob("*/pkgbase")):
        base = directory.read_text().strip()
        release = directory.parent.name
        require(re.fullmatch(r"[a-zA-Z0-9._+-]+", release), "Invalid kernel version")
        require(re.fullmatch(r"[a-zA-Z0-9._+-]+", base) and base not in versions,
                "Invalid or ambiguous kernel package")
        versions[base] = release
        kernel = BOOT / f"vmlinuz-{base}"
        image = BOOT / f"initramfs-{base}.img"
        require(digest(kernel) == digest(directory.parent / "vmlinuz"), f"Wrong kernel for {base}")
        digest(directory.parent / "modules.dep")
        digest(image)
        listing = (run("lsinitrd", str(image)) if config["generator"] == "dracut"
                   else run("lsinitcpio", "-l", str(image)))
        require(f"lib/modules/{release}/" in listing, f"Wrong initramfs for {base}")
        files.extend((kernel.name, image.name))
    require(config["kernel"] in versions, "Selected kernel is missing")
    if running:
        require(versions[config["kernel"]] == os.uname().release, "Boot the selected kernel first")
    for name in config.get("microcode", []):
        require(name in ("amd-ucode.img", "intel-ucode.img"), "Unknown microcode image")
        files.append(name)
    return {"versions": versions, "hashes": {name: digest(BOOT / name) for name in files}}


def snapshot(config, subvol, tag):
    provider = config.get("provider")
    if provider == "snapper":
        run("snapper", "-c", "root", "create", "-d", tag)
    elif provider == "timeshift":
        run("timeshift", "--create", "--comments", tag, "--tags", "O")
    # Keep a private writable clone outside the snapshot manager's retention policy.
    target = ROOT / ("." + tag)
    run("btrfs", "subvolume", "snapshot", "/", str(target))
    (target / "var/lib/pacman/db.lck").unlink(missing_ok=True)
    new = subvol + "/." + tag
    table = target / "etc/fstab"
    require(not table.is_symlink() and table.is_file(), "Missing snapshot fstab")
    lines = table.read_text().splitlines()
    changed = 0
    for i, line in enumerate(lines):
        fields = line.split()
        if len(fields) >= 4 and not line.startswith("#") and fields[1] == "/":
            options = [opt for opt in fields[3].split(",") if not opt.startswith(("subvol=", "subvolid="))]
            fields[3] = ",".join(options + ["subvol=/" + new])
            lines[i] = "\t".join(fields)
            changed += 1
    require(changed == 1, "Expected one root mount in fstab")
    write(table, "\n".join(lines) + "\n", table.stat().st_mode & 0o777)
    return new


def has_grub_menu(grub, custom):
    def includes(text):
        return any(line.strip() == "source $prefix/pentad.cfg" for line in text.splitlines())

    return includes(grub) or ("custom.cfg" in grub and custom.is_file() and includes(custom.read_text()))


def entry(config, tag, subvol, backup=False, rescue=False, *, archived_kernel=None, release=None):
    base = archived_kernel or config["kernel"]
    prefix = f"/pentad/{tag}/" if backup else "/"
    if config.get("mode") == "manual":
        prefix = f"/{subvol}/boot/"
    images = [prefix + name for name in [*config.get("microcode", []), f"initramfs-{base}.img"]]
    options = [f"root=UUID={config['root_uuid']}", f"rootflags=subvol=/{subvol}", "rw"]
    for arg in config.get("options", []):
        require(re.fullmatch(r"[\w.,=:/@+-]+", arg) and not arg.startswith(("root=", "rootflags=")),
                "Unsupported kernel option")
        options.append(arg)
    title = "Last working system" if backup else "Start normally"
    name = tag + ("-last" if backup else "-normal")
    if rescue:
        name = tag + "-rescue"
        title = "System Recovery"
        options.extend(["systemd.unit=multi-user.target", "pentad.recovery=1"])
    if archived_kernel:
        name = tag + "-kernel-" + base
        title = "Saved kernel"
    if release:
        require(all(re.fullmatch(r"[a-zA-Z0-9._+-]+", value) for value in (base, release)),
                "Invalid saved kernel name or release")
        title += f" - {base} {release}"
    title += " (" + tag[7:15] + ")"
    kernel = prefix + "vmlinuz-" + base
    args = " ".join(options + ["pentad.entry=" + name])
    if config["loader"] == "grub":
        return name, (f"menuentry '{title}' --id {name} {{\n"
                      f"  search --no-floppy --fs-uuid --set=root {config['boot_uuid']}\n"
                      f"  linux {kernel} {args}\n  initrd {' '.join(images)}\n}}\n")
    return name, f"title {title}\nlinux {kernel}\n" + "".join(
        f"initrd {image}\n" for image in images) + f"options {args}\n"


def grub_menu(config, state, previous):
    tag, clone = state["tag"], state["clone"]
    versions = state["before"]["versions"]
    normal, normal_body = entry(config, tag, state["root"])
    rescue, rescue_body = entry(config, tag, clone, True, True)
    # Older normal entries reference mutable /boot paths. Keep them available
    # only while a previous saved default or one-shot selection still needs one.
    current = (f'if [ -z "$pentad_menu_loaded" -o "$default" = "{normal}" -o "$default" = "{rescue}" ]; then\n'
               + normal_body + rescue_body + "fi\nset pentad_menu_loaded=1\n")
    primary = config["kernel"]
    saved = [entry(config, tag, clone, True, release=versions[primary])[1]]
    for base, release in sorted(versions.items()):
        if base != primary:
            saved.append(entry(config, tag, clone, True, archived_kernel=base, release=release)[1])
    return current + "".join(saved) + previous


def publish(config, state):
    tag = state["tag"]
    if config["loader"] == "grub":
        menu = BOOT / "grub/pentad.cfg"
        previous = menu.read_text() if menu.exists() else ""
        candidate = grub_menu(config, state, previous)
        staged = STORE / tag / "menu.cfg"
        write(staged, candidate)
        run("grub-script-check", str(staged))
        write(menu, candidate)
    else:
        entries = [entry(config, tag, state["root"]), entry(config, tag, state["clone"], True),
                   entry(config, tag, state["clone"], True, True)]
        for name, body in entries:
            write(BOOT / "loader/entries" / (name + ".conf"), body)
    for path in (STORE / tag, BOOT):
        fd = os.open(path, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    run("btrfs", "filesystem", "sync", "/")


def select(config, name, once=False):
    if config["loader"] == "grub":
        run("grub-reboot" if once else "grub-set-default", name)
        field = "next_entry" if once else "saved_entry"
        require(f"{field}={name}" in run("grub-editenv", "-", "list").splitlines(),
                "GRUB did not save the selected boot entry")
    else:
        run("bootctl", "set-oneshot" if once else "set-default", name + ".conf")


def save(state, phase):
    state["phase"] = phase
    write(STORE / "state.json", json.dumps(state))
    write(STATUS, phase, 0o644)


def validate_state(state, config):
    require(state["version"] == 1 and re.fullmatch("pentad-[0-9a-f]{16}", state["tag"]),
            "Unsupported recovery state")
    require(state["config"] == config, "Recovery configuration changed")
    require(state["clone"] == state["root"] + "/." + state["tag"], "Wrong recovery volume")
    require(state["phase"] in ("healthy", "updating", "verified", "trial"), "Unknown recovery phase")
    for record in [state["before"]] + ([state["after"]] if "after" in state else []):
        names = set(config.get("microcode", []))
        require(names <= {"amd-ucode.img", "intel-ucode.img"}, "Invalid microcode path")
        require(config["kernel"] in record["versions"], "Missing kernel record")
        for base, release in record["versions"].items():
            require(all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]*", part)
                        for part in (base, release)), "Invalid version record")
            names.update((f"vmlinuz-{base}", f"initramfs-{base}.img"))
        require(set(record["hashes"]) == names, "Unexpected boot file in recovery record")


def verify_backup(state):
    for name, expected in state["before"]["hashes"].items():
        require(digest(STORE / state["tag"] / name) == expected, "Backup checksum mismatch")
    for release in state["before"]["versions"].values():
        digest(ROOT / ("." + state["tag"]) / "usr/lib/modules" / release / "modules.dep")


def prepare(config, subvol, old):
    require(not old or old["phase"] == "healthy", "Finish the pending recovery or trial boot first")
    run("systemctl", "is-enabled", "--quiet", "pentad-recovery.timer")
    before = inspect_images(config, True)
    tag = "pentad-" + secrets.token_hex(8)
    size = sum((BOOT / name).stat().st_size for name in before["hashes"])
    require(shutil.disk_usage(BOOT).free > size * 2 + 1024 * 1024,
            "Insufficient boot space for a backup and regenerated images")
    folder = STORE / tag
    folder.mkdir(mode=0o700)
    for name in before["hashes"]:
        shutil.copyfile(BOOT / name, folder / name)
        with (folder / name).open("rb") as stream:
            os.fsync(stream.fileno())
    clone = snapshot(config, subvol, tag)
    state = dict(version=1, tag=tag, before=before, root=subvol, clone=clone,
                 boot=BOOT_ID.read_text().strip(), config=config)
    verify_backup(state)
    publish(config, state)
    select(config, tag + "-last")
    # Displace a stale one-shot selection before the package manager can remove files.
    select(config, tag + "-last", True)
    save(state, "updating")


def trial(config, state):
    verify_backup(state)
    after = inspect_images(config)
    require(set(state["before"]["versions"]) <= set(after["versions"]),
            "A previously installed kernel is missing")
    state["after"] = after
    state["boot"] = BOOT_ID.read_text().strip()
    save(state, "verified")
    select(config, state["tag"] + "-normal", True)
    save(state, "trial")


def health(config, state, subvol):
    require(state["phase"] == "trial" and state["root"] == subvol and
            state["boot"] != BOOT_ID.read_text().strip() and
            "pentad.entry=" + state["tag"] + "-normal" in CMDLINE.read_text().split(),
            "This is not the expected trial boot")
    run("systemctl", "is-active", "--quiet", "multi-user.target")
    require(not LOCK.exists() and not run("systemctl", "--failed", "--no-legend", "--plain"),
            "System health check failed")
    require(inspect_images(config, True) == state["after"], "Boot files changed after verification")
    select(config, state["tag"] + "-normal")
    save(state, "healthy")


def restore(config, state, subvol):
    require(subvol == state["clone"], "Start System Recovery from the boot menu first")
    require(not LOCK.exists(), "A package transaction is active")
    folder = STORE / state["tag"]
    for name, expected in state["before"]["hashes"].items():
        require(digest(folder / name) == expected, "Damaged backup")
    for name in state["before"]["hashes"]:
        write(BOOT / name, (folder / name).read_bytes())
    require(inspect_images(config, True) == state["before"], "Restore verification failed")
    select(config, state["tag"] + "-last")
    select(config, state["tag"] + "-last", True)
    save(state, "healthy")


def repair(config, state, subvol):
    require(subvol in (state["root"], state["clone"]), "Unexpected system volume")
    require(state["phase"] != "healthy", "No interrupted update to repair")
    if subvol == state["clone"]:
        # Repair the current clone without executing programs from the failed update.
        restore(config, state, subvol)
        return
    verify_backup(state)
    for pkgbase in (ROOT / "usr/lib/modules").glob("*/pkgbase"):
        base = pkgbase.read_text().strip()
        require(re.fullmatch(r"[a-zA-Z0-9._+-]+", base), "Invalid kernel name")
        source = pkgbase.parent / "vmlinuz"
        digest(source)
        write(BOOT / f"vmlinuz-{base}", source.read_bytes())
        if config["generator"] == "dracut":
            run("dracut", "--force", "--hostonly", "--no-hostonly-cmdline",
                str(BOOT / f"initramfs-{base}.img"), pkgbase.parent.name)
    if config["generator"] == "mkinitcpio":
        run("mkinitcpio", "-P")
    trial(config, state)


def menu(config, state, subvol):
    def dialog(*args):
        return subprocess.run(["dialog", "--stdout", *args], stdout=subprocess.PIPE, text=True)

    while True:
        choice = dialog("--menu", "System Recovery", "16", "62", "5",
                        "1", "Start normally", "2", "Last working system",
                        "3", "Repair automatically", "4", "Restore snapshot",
                        "5", "Advanced diagnostics")
        if choice.returncode:
            return
        try:
            if choice.stdout == "5":
                dialog("--msgbox", f"State: {state['phase']}\nRoot: {subvol}\n"
                       f"Backup: {state['tag']}\nRunning: {os.uname().release}", "12", "64")
                continue
            require(not LOCK.exists(), "Wait for the package transaction to finish")
            if choice.stdout == "1":
                if state["phase"] == "healthy":
                    require(subvol == state["root"] or subvol == state["clone"], "Unknown system")
                    inspect_images(config)
                    select(config, state["tag"] + ("-last" if subvol == state["clone"] else "-normal"), True)
                elif subvol == state["root"]:
                    trial(config, state)
                else:
                    require("after" in state, "The update did not finish")
                    for name, expected in state["after"]["hashes"].items():
                        require(digest(BOOT / name) == expected, "Original boot files changed")
                    select(config, state["tag"] + "-normal", True)
            elif choice.stdout == "2":
                select(config, state["tag"] + "-last", True)
            elif choice.stdout == "3":
                if subvol == state["clone"] and dialog(
                        "--yesno", "Repair boot files using this snapshot and keep it as your system?",
                        "9", "60").returncode:
                    continue
                repair(config, state, subvol)
            elif choice.stdout == "4":
                if dialog("--yesno", "Keep this snapshot as your system and restore its boot files?",
                          "9", "60").returncode:
                    continue
                restore(config, state, subvol)
            else:
                return
            dialog("--msgbox", "Ready. Restart to continue.", "7", "48")
            return
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            dialog("--msgbox", str(error), "10", "64")


def manual_config():
    subvol = mount("/", "FSROOT").lstrip("/")
    uuid = mount("/", "UUID")
    require(mount("/", "FSTYPE") == "btrfs" and re.fullmatch(r"[a-fA-F0-9-]+", uuid),
            "A Btrfs root with a filesystem UUID is required")
    require(re.fullmatch(r"[@A-Za-z0-9_./-]+", subvol) and ".." not in subvol,
            "Unsupported root subvolume")
    for path in ("boot", "boot/grub", "etc", "usr", "usr/lib/modules", "var/lib/pacman"):
        part = ROOT / path
        require(not part.is_symlink() and part.stat().st_dev == ROOT.stat().st_dev
                and part.stat().st_uid == 0 and not part.stat().st_mode & 0o022
                and run("findmnt", "-nro", "TARGET", "--target", str(part)) == "/",
                f"{part} must be a trusted directory on the root subvolume")
    require(not (STORE / "state.json").exists(), "Automatic recovery state already exists")
    generator = "dracut" if shutil.which("lsinitrd") else "mkinitcpio"
    selected = (ROOT / "usr/lib/modules" / os.uname().release / "pkgbase").read_text().strip()
    microcode = [name for name in ("amd-ucode.img", "intel-ucode.img") if (BOOT / name).is_file()]
    require(len(microcode) <= 1, "Ambiguous microcode images")
    return dict(mode="manual", loader="grub", kernel=selected, generator=generator,
                microcode=microcode, root_uuid=uuid, boot_uuid=uuid, root=subvol)


def manual_menu(config, tag, clone, versions, previous):
    entries = [entry(config, tag, clone, True, archived_kernel=base, release=release)[1]
               for base, release in sorted(versions.items())]
    return "set pentad_menu_loaded=1\n" + "".join(entries) + previous


def archive_kernels(config, setup=False):
    grub_dir = BOOT / "grub"
    grub = (grub_dir / "grub.cfg").read_text()
    custom = grub_dir / "custom.cfg"
    menu = grub_dir / "pentad.cfg"
    require(not menu.is_symlink() and not custom.is_symlink(), "Unexpected GRUB symlink")
    add_include = not has_grub_menu(grub, custom)
    if add_include:
        require(setup and not custom.exists() and
                re.search(r"(?m)^\s*source\s+\S*/custom\.cfg\s*$", grub),
                "Install the GRUB include before saving kernels")
    previous = menu.read_text() if menu.exists() else ""
    if previous:
        require(previous.startswith("set pentad_menu_loaded=1\n"), "Unrecognized Pentad menu")
        run("grub-script-check", str(menu))
    before = inspect_images(config, running=setup)
    tag = "pentad-" + secrets.token_hex(8)
    clone = snapshot(config, config["root"], tag)
    target = ROOT / ("." + tag)
    for name, expected in before["hashes"].items():
        require(digest(target / "boot" / name) == expected, "Snapshot boot file mismatch")
    for release in before["versions"].values():
        digest(target / "usr/lib/modules" / release / "modules.dep")
    candidate = manual_menu(config, tag, clone, before["versions"], previous)
    with tempfile.TemporaryDirectory(dir=grub_dir) as folder:
        staged = Path(folder) / "menu.cfg"
        write(staged, candidate)
        run("grub-script-check", str(staged))
        run("btrfs", "filesystem", "sync", "/")
        write(menu, candidate)
    if add_include:
        write(custom, "if [ -f $prefix/pentad.cfg ]; then\n  source $prefix/pentad.cfg\nfi\n")
    print("Saved for manual selection in GRUB:", ", ".join(before["versions"].values()))


def manual_action(action, config):
    if action in ("pre", "post", "health"):
        return
    require(action in ("manual-setup", "archive", "check"), "Select a saved kernel in GRUB")
    with open("/run/pentad-recovery.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "manual-setup":
            require(not CONFIG.exists() and not CONFIG.is_symlink() and not LOCK.exists(),
                    "Configuration exists or pacman is busy")
        current = manual_config()
        if config:
            require(current["root_uuid"] == config["root_uuid"] and current["root"] == config["root"],
                    "Boot the original root before updating kernels")
        if action == "check":
            inspect_images(current, True)
            require(has_grub_menu((BOOT / "grub/grub.cfg").read_text(), BOOT / "grub/custom.cfg"),
                    "Missing GRUB include")
            run("grub-script-check", str(BOOT / "grub/pentad.cfg"))
            print("Manual kernel history is configured.")
            return
        archive_kernels(current, setup=action == "manual-setup")
        if action == "manual-setup":
            write(CONFIG, json.dumps(current))


def main(action):
    require(os.geteuid() == 0, "Administrator access required")
    if action == "manual-setup":
        return manual_action(action, None)
    if not CONFIG.exists() and action in ("pre", "post", "health", "archive"):
        return
    config = json.loads(CONFIG.read_text())
    if config.get("mode") == "manual":
        return manual_action(action, config)
    if action == "archive":
        return
    if action == "health":
        # A failed layout check during startup must leave a visible warning.
        if not STATUS.exists():
            write(STATUS, "recovery", 0o644)
    subvol = check_layout(config)
    STORE.mkdir(exist_ok=True, mode=0o700)
    require(STORE.stat().st_uid == 0 and not STORE.stat().st_mode & 0o022, "Unsafe recovery store")
    with open("/run/pentad-recovery.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = STORE / "state.json"
        state = json.loads(path.read_text()) if path.exists() else None
        if state:
            validate_state(state, config)
        if action == "pre":
            prepare(config, subvol, state)
        elif action == "check":
            inspect_images(config, True)
            print("Boot files match the installed kernels.")
        elif action == "health" and (not state or state["phase"] == "healthy"):
            write(STATUS, "healthy", 0o644)
        elif action == "health" and state["boot"] == BOOT_ID.read_text().strip():
            return
        else:
            require(state, "No recovery point available")
            if action == "post":
                require(state["phase"] == "updating" and subvol == state["root"], "No matching update")
                trial(config, state)
            elif action == "health":
                write(STATUS, "recovery", 0o644)
                health(config, state, subvol)
            elif action == "menu":
                menu(config, state, subvol)
            elif action == "rescue":
                require(not LOCK.exists(), "Wait for the package transaction to finish")
                select(config, state["tag"] + "-rescue", True)
                write(STATUS, "rescue", 0o644)
            else:
                raise ValueError("Unknown action")


if __name__ == "__main__":
    os.environ.clear()
    os.environ.update(PATH="/usr/bin", LC_ALL="C", TERM="linux")
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "menu")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"System Recovery failed: {error}")
