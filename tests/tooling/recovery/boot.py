"""Opt-in QEMU test. Pass a trusted Arch kernel package, never a disk device."""
import importlib.util
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "native/pentad-recovery/recovery.py"
spec = importlib.util.spec_from_file_location("recovery", SOURCE)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)
TAG = "pentad-0123456789abcdef"
OLDER = "pentad-fedcba9876543210"
UUID = "11111111-2222-3333-4444-555555555555"


def exercise(tmp, package, backup):
    env = dict(PATH="/usr/bin", HOME=str(tmp), LC_ALL="C", MTOOLSRC="/dev/null")

    def run(*args, data=None, limit=30):
        result = subprocess.run(args, cwd=tmp, env=env, input=data, timeout=limit,
                                stdout=subprocess.PIPE, check=True)
        return result.stdout

    def extract(package):
        path = run("bsdtar", "-tf", package, "usr/lib/modules/*/vmlinuz").decode().splitlines()
        if len(path) != 1:
            raise ValueError("Expected one kernel in package")
        return Path(path[0]).parent.name, run("bsdtar", "-xOf", package, path[0])
    run("gcc", "-static", "-Os", "-Wall", "-Werror", HERE / "init.c", "-o", "init")
    initrd = run("cpio", "-o", "-H", "newc", "--quiet", data=b"init\n")
    clone = "@/." + TAG
    older_clone = "@/." + OLDER
    for subvol, label in (("@", "trial"), (clone, "backup"), (older_clone, "older")):
        folder = tmp / "tree" / subvol
        folder.mkdir(parents=True)
        (folder / "generation").write_text(label)
    base = "linux-lts" if package.name.startswith("linux-lts-") else "linux"
    if backup.name.startswith("linux-lts-") != (base == "linux-lts"):
        raise ValueError("Both kernels must use the same package name")
    config = dict(loader="grub", kernel=base, root_uuid=UUID, boot_uuid="1234-ABCD",
                  options=["console=ttyS0", "quiet", "panic=1"])
    entries = [recovery.entry(config, TAG, "@"), recovery.entry(config, TAG, clone, True)]

    archived = tmp / "tree" / older_clone / "boot"
    archived.mkdir()
    previous_release, previous_kernel = extract(backup)
    (archived / f"vmlinuz-{base}").write_bytes(previous_kernel)
    (archived / f"initramfs-{base}.img").write_bytes(initrd)
    with (tmp / "root.img").open("wb") as file:
        file.truncate(256 << 20)
    run("mkfs.btrfs", "-q", "-U", UUID, "--rootdir", "tree", "--subvol", "rw:@",
        "--subvol", "rw:" + clone, "--subvol", "rw:" + older_clone, "root.img")

    def generation(tag, volume, release):
        return dict(tag=tag, root="@", clone=volume, before=dict(versions={base: release}))

    include = run("sh", SOURCE.parent / "42_pentad").decode()
    # Equivalent to GRUB's saved default and next_entry handling on this test disk.
    (tmp / "early.cfg").write_text("""search --fs-uuid --set=root 1234-ABCD
set prefix=($root)/grub
normal
""")
    (tmp / "grub.cfg").write_text("""serial --unit=0 --speed=115200
terminal_output serial
load_env
set default="${saved_entry}"
if [ "${next_entry}" ]; then
    set default="${next_entry}"
    set next_entry=
    save_env next_entry
fi
set timeout=0
""" + include)
    run("grub-mkimage", "-O", "x86_64-efi", "-o", "BOOTX64.EFI", "-p", "/grub",
        "-c", "early.cfg", "normal", "fat", "btrfs", "search", "search_fs_uuid", "linux",
        "loadenv", "serial", "configfile", "test", "echo", "sleep", "boot")
    run("grub-editenv", "grubenv", "create")
    run("grub-editenv", "grubenv", "set", "saved_entry=" + entries[1][0],
        "next_entry=" + entries[0][0])
    run("mformat", "-i", "esp.img", "-C", "-T", "262144", "-F", "-N", "0x1234abcd", "::")
    run("mmd", "-i", "esp.img", "::EFI", "::EFI/BOOT", "::grub", "::pentad", "::pentad/" + TAG)
    run("mcopy", "-i", "esp.img", "BOOTX64.EFI", "::EFI/BOOT/")
    run("mcopy", "-i", "esp.img", "grub.cfg", "grubenv", "::grub/")
    image_name = f"initramfs-{base}.img"
    kernel_name = f"vmlinuz-{base}"
    (tmp / image_name).write_bytes(initrd)
    releases = {}
    for folder, source in (("::/", package), ("::pentad/" + TAG + "/", backup)):
        release, kernel = extract(source)
        releases[source] = release
        (tmp / kernel_name).write_bytes(kernel)
        run("mcopy", "-i", "esp.img", kernel_name, image_name, folder)

    manual = dict(config, mode="manual", boot_uuid=UUID)
    previous = recovery.manual_menu(manual, OLDER, older_clone, {base: previous_release}, "")
    menu = recovery.grub_menu(config, generation(TAG, clone, releases[backup]), previous)
    (tmp / "pentad.cfg").write_text(menu)
    run("grub-script-check", "pentad.cfg")
    run("mcopy", "-i", "esp.img", "pentad.cfg", "::grub/")

    firmware = Path("/usr/share/edk2/x64")
    shutil.copyfile(firmware / "OVMF_VARS.4m.fd", tmp / "vars.fd")

    def boot(loader, suffix, label, release, tag=TAG):
        output = run("qemu-system-x86_64", "-machine", "q35,accel=tcg", "-cpu", "max",
                     "-m", "768", "-display", "none", "-serial", "stdio", "-monitor", "none",
                     "-no-reboot", "-nic", "none", "-no-user-config",
                     "-drive", f"if=pflash,format=raw,readonly=on,file={firmware}/OVMF_CODE.4m.fd",
                     "-drive", "if=pflash,format=raw,file=vars.fd",
                     "-drive", "if=ide,format=raw,file=esp.img",
                     "-drive", "if=virtio,format=raw,file=root.img,readonly=on", limit=60)
        expected = f"PENTAD_BOOT {tag}-{suffix} {label} {release}"
        if expected.encode() not in output.splitlines():
            raise RuntimeError(output[-1500:])
        print(loader, expected, flush=True)

    boot("GRUB", "normal", "trial", releases[package])
    run("mcopy", "-i", "esp.img", "::grub/grubenv", "consumed")
    variables = run("grub-editenv", "consumed", "list").decode().splitlines()
    if "saved_entry=" + entries[1][0] not in variables or "next_entry=" + entries[0][0] in variables:
        raise RuntimeError("GRUB did not consume the one-shot entry")
    run("mdel", "-i", "esp.img", "::" + kernel_name, "::" + image_name)
    boot("GRUB", "last", "backup", releases[backup])

    # Select a previous generation after replacing the main GRUB configuration.
    run("grub-editenv", "consumed", "set", "next_entry=" + OLDER + "-kernel-" + base)
    run("mcopy", "-o", "-i", "esp.img", "consumed", "::grub/grubenv")
    run("mcopy", "-o", "-i", "esp.img", "grub.cfg", "::grub/grub.cfg")
    boot("GRUB Btrfs history", "kernel-" + base, "older", releases[backup], OLDER)

    # The second loader must also be able to boot with no primary files.
    config["loader"] = "systemd-boot"
    run("mmd", "-i", "esp.img", "::loader", "::loader/entries")
    run("mcopy", "-o", "-i", "esp.img", "/usr/lib/systemd/boot/efi/systemd-bootx64.efi",
        "::EFI/BOOT/BOOTX64.EFI")
    for suffix in ("last", "rescue"):
        name, body = recovery.entry(config, TAG, clone, True, rescue=suffix == "rescue")
        (tmp / (name + ".conf")).write_text(body)
        (tmp / "loader.conf").write_text(f"default {name}.conf\ntimeout 0\n")
        run("mcopy", "-o", "-i", "esp.img", "loader.conf", "::loader/")
        run("mcopy", "-i", "esp.img", name + ".conf", "::loader/entries/")
        boot("systemd-boot", suffix, "backup", releases[backup])


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    if len(sys.argv) != 3:
        sys.exit("Usage: boot.py TRIAL_KERNEL_PACKAGE BACKUP_KERNEL_PACKAGE")
    packages = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
    if not all(path.is_file() for path in packages):
        sys.exit("Expected kernel package files")
    with tempfile.TemporaryDirectory(prefix="pentad-boot-") as directory:
        exercise(Path(directory), *packages)
