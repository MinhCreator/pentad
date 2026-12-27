# Pentad System Recovery

Experimental, for disposable Arch Linux test machines only. No production boot
has been validated. The main Pentad package does not install or activate it.
The optional package does nothing on a normal update until a root administrator
provides its configuration. It has no network or graphical runtime requirement.

## Manual GRUB history with /boot inside the root subvolume

On an unencrypted Arch system with GRUB and the standard kernel layout,
the optional manual mode leaves the existing boot default alone. It requires
/boot, the modules and the pacman database on the root Btrfs subvolume.
A separate EFI partition at /boot/efi is fine. Use a visible GRUB menu,
the standard custom.cfg loader or the packaged 42_pentad include, and
a working lsinitrd or lsinitcpio. Test this in a disposable guest first.

After installing the package, run pentad-recovery manual-setup as root once
from a working kernel. This saves the current system and enables a pacman
hook for subsequent kernel transactions. It creates a root-owned
/etc/pentad-recovery.json with mode manual. It can create a missing
/boot/grub/custom.cfg if grub.cfg already loads it. It refuses to overwrite
an unrelated custom.cfg. Run pentad-recovery check as root to check the
current images and menu syntax.

Each Saved kernel entry loads the kernel, microcode and initramfs from
the same writable snapshot as its modules. The snapshot includes the old
system files. Separate data subvolumes remain shared. Select the entry
manually at startup. Restart to return to the original default. Do updates
from the original root. This mode does not select a trial, start the timer,
provide automatic rollback or warn on shutdown. Snapshots consume space
as files diverge and are never automatically pruned. If verification fails,
the pre-transaction hook stops kernel changes. Moving the configuration
aside disables future captures without deleting existing snapshots or
entries. The automatic mode below requires a separate boot volume.

## Automatic mode

Before upgrades, removals and new kernel installs, a pacman hook saves the
installed kernels and startup images. It checks the running kernel, creates a
writable Btrfs system snapshot with the matching modules, fixes its root mount
and removes the copied transaction lock. It publishes **Last working system**
as the default before pacman can remove files. A failed preparation stops the
transaction. The extra Snapper or Timeshift snapshot, if requested, belongs
to that tool. The boot menu uses the private clone so manager cleanup cannot
remove it. Existing third-party snapshots are not imported.

The late hook checks kernel bytes against the modules tree and looks for
the matching module release in every startup archive. It arms **Start normally**
for one boot. After 90 seconds, the systemd timer checks the boot ID, entry,
root, running release, files and failed units before promoting the new system.
If the trial hangs, a reset is still necessary. The next boot should use the
saved default. There is no hardware watchdog. A second protected transaction
is refused until the trial succeeds or recovery completes. This can interrupt
multi-transaction package helpers.

If startup files are unverified, Pentad blocks its restart and shutdown actions.
**Restore System** requests administrator authorization to schedule **System
Recovery** for the next restart. Restart again through the power menu after
authorization. External shutdown commands bypass this UI. The emergency boot
uses the backup with a text login on tty1. Sign in with an administrator
account whose login shell sources /etc/profile.d and authenticate with sudo.
The menu also runs directly as root with pentad-recovery menu.

* **Start normally** retries the original verified entry.
* **Last working system** selects the private clone once.
* **Repair automatically** rebuilds kernels and startup images on the original
  system. On the rescue clone it asks before restoring the saved files.
* **Restore snapshot** confirms keeping the running rescue clone and copies
  the saved startup files back. The previous root remains on disk.
* **Advanced diagnostics** shows the recovery stage, subvolume, backup ID
  and running kernel.

Shared volumes, including separate home directories, remain shared. Files
inside the original root can appear older after recovery. Keep independent
backups. No snapshot, boot entry or kernel copy is garbage-collected. Each
transaction requires room for copies and regenerated images. Plan manual
retention in the test machine. Never delete an active or pending generation.

## Test machine requirements

Build this directory with makepkg. The package needs Python 3.11+, pacman,
systemd, util-linux, btrfs-progs, dialog and sudo. Choose GRUB or systemd-boot,
Dracut or mkinitcpio, and optionally Timeshift or Snapper. Pentad's button needs
pkexec and an authentication agent. Test with an unencrypted Btrfs root
subvolume, one root entry in /etc/fstab, ordinary directories for /usr, /etc,
and the pacman database, and a separate, root-owned /boot. Use the standard
Arch vmlinuz-PACKAGE and initramfs-PACKAGE.img layout. No UKIs, Secure Boot,
custom initramfs names, separate module volumes or embedded root arguments.
The layout checks cannot detect every unsupported combination.

For GRUB, use saved defaults, a visible menu and a writable environment block.
The package installs /etc/grub.d/42_pentad. Regenerate grub.cfg in the test
guest after installation so it sources /boot/grub/pentad.cfg when present.
Existing installations that source this file from grub/custom.cfg can keep
that include. The generated menu guards against loading it twice.

Each protected transaction keeps one GRUB entry per installed kernel,
including linux and linux-lts when both are present. The release and short
snapshot ID distinguish copies. Each saved entry uses its own kernel,
microcode if configured, startup image and matching Btrfs root. New entries
appear first. Regenerating grub.cfg keeps this history because the package
writes it separately. The normal entry follows the current boot files.
Only the latest snapshot participates in automatic recovery. Older entries
are for manual boot and do not replace the current default. Versions removed
before protection was enabled cannot be recovered from the menu.

For systemd-boot mount the active ESP at /boot with root-only permissions
and an existing loader/entries directory. Verify the firmware supports writing
the default and one-shot entries. On either loader, prove that a one-shot boot
returns to the previous default on the following restart before enabling.
Check the boot entry arguments and microcode against a successful boot.
Enable pentad-recovery.timer in the test image. Verify hook ordering before
kernel removal and after image generation, including local hooks.

Example /etc/pentad-recovery.json for a disposable guest, owned by root.
Replace both volume identifiers and select the running kernel's package.
Set one_shot_tested to true only after the two-boot test. An invalid
configuration blocks protected transactions.

```json
{
  "loader": "grub",
  "generator": "dracut",
  "provider": "btrfs",
  "kernel": "linux",
  "root_uuid": "11111111-2222-3333-4444-555555555555",
  "boot_uuid": "AAAA-BBBB",
  "microcode": [],
  "options": [],
  "one_shot_tested": false
}
```

Run pentad-recovery check as root for the layout and image checks. The
pre and post commands belong to pacman, health to the timer, and rescue
to the authenticated desktop action. No user arguments are forwarded.
Version 1 state lives in /boot/pentad/state.json. It records the generation,
configuration, roots, boot ID, phase, releases and SHA-256 digests. Unknown
versions and configuration changes block reuse. /run/pentad-recovery exposes
only the phase. To retire the package, first restore and boot an independent
default entry in the guest, disable the timer and move the configuration
aside. Removing the package does not delete snapshots or reset the bootloader.

## Recovery tests

From the checkout root, run the transaction simulations with no privileges.

```sh
timeout 15 python3 -B -m unittest discover -s tests/tooling -p test_recovery.py
```

The optional x86-64 boot test takes two trusted local Arch packages from
the same kernel family (linux or linux-lts), newest first. It needs QEMU
with TCG, edk2-ovmf, GRUB EFI tools, systemd-boot, btrfs-progs with
mkfs.btrfs --subvol, mtools, bsdtar, cpio and GCC with static libc.
The kernels need built-in Btrfs, virtio PCI and virtio block drivers.
Set TRIAL and BACKUP to the package paths and run as a regular user.

```sh
timeout 360 python3 -B tests/tooling/recovery/boot.py "$TRIAL" "$BACKUP"
```

The harness creates disposable FAT and Btrfs images without mounting them
on the host. It boots five times with no network or display. GRUB consumes
a one-shot trial, then loads the saved default after the test removes the
primary files. The test replaces grub.cfg using the packaged include
and selects a manual entry with its kernel and startup image inside a
Btrfs subvolume with its own marker. systemd-boot loads the backup and rescue entries via
loader.conf. The guest checks the selected subvolume, kernel release and
entry ID over the serial port. The rescue check also requires the console
target and recovery flag.

These tests use generated entries, a minimal test initramfs and pre-created
subvolumes. They do not execute pacman, the snapshot providers, bootctl,
the systemd health timer or the interactive menu inside the guest.

## Release gate

For both loaders and generators, start with two kernels in an isolated VM.
Interrupt the transaction after removal, fail archive generation, fill the
boot volume, boot a wrong entry, then fail and pass a trial. Check the actual
mounted root, networking, package database, login, menu and rollback after
each restart. Test a second upgrade and a restoration with shared home data.
Until these checks pass, file checks and simulated transitions cannot establish
bootability.
