"""Simulate the complete transaction without launching any host tools."""
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / "native/pentad-recovery/recovery.py"
spec = importlib.util.spec_from_file_location("recovery", SOURCE)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        boot = root / "boot"
        for path in ("etc", "var/lib/pacman", "boot/grub", "boot/loader/entries"):
            (root / path).mkdir(parents=True)
        (root / "etc/fstab").write_text("UUID=abcd / btrfs rw,subvol=@ 0 0\n")
        (root / "id").write_text("first")
        self.config = dict(kernel="linux", loader="grub", generator="dracut",
                           root_uuid="abcd", boot_uuid="beef")
        self.calls = []
        self.start = patch.multiple(r, ROOT=root, BOOT=boot, STORE=boot / "pentad",
                                    STATUS=root / "status", BOOT_ID=root / "id",
                                    CMDLINE=root / "cmdline", LOCK=root / "var/lib/pacman/db.lck",
                                    run=self.run_fake)
        self.start.start()
        self.addCleanup(self.start.stop)
        r.STORE.mkdir()
        self.release = os.uname().release
        for base, release in (("linux", self.release), ("linux-lts", "test-lts")):
            directory = root / "usr/lib/modules" / release
            directory.mkdir(parents=True)
            (directory / "pkgbase").write_text(base)
            (directory / "vmlinuz").write_text(base)
            (directory / "modules.dep").write_text("module")
            (boot / ("vmlinuz-" + base)).write_text(base)
            (boot / ("initramfs-" + base + ".img")).write_text("lib/modules/" + release + "/")

    def run_fake(self, *args):
        self.calls.append(args)
        if args[0] == "grub-editenv":
            cmd, name = self.calls[-2]
            return ("next_entry=" if cmd == "grub-reboot" else "saved_entry=") + name
        if args[:2] == ("btrfs", "subvolume"):
            target = Path(args[-1])
            for name in ("etc", "usr", "var", "boot"):
                shutil.copytree(self.root / name, target / name)
        if args[0] in ("lsinitrd", "lsinitcpio"):
            return Path(args[-1]).read_text()
        return ""

    def prepare(self):
        r.prepare(self.config, "@", None)
        return r.json.loads((r.STORE / "state.json").read_text())

    def test_interruption_after_removing_both_kernels(self):
        r.LOCK.touch()
        state = self.prepare()
        for path in [*r.BOOT.glob("vmlinuz-*"), *r.BOOT.glob("initramfs-*")]:
            path.unlink()
        shutil.rmtree(self.root / "usr")
        clone = self.root / ("." + state["tag"])
        self.assertFalse((clone / "var/lib/pacman/db.lck").exists())
        self.assertIn(state["clone"], (clone / "etc/fstab").read_text())
        r.verify_backup(state)
        self.assertEqual(self.calls[-2], ("grub-reboot", state["tag"] + "-last"))
        with self.assertRaises(ValueError):
            r.prepare(self.config, "@", state)
        self.assertEqual(r.STATUS.read_text(), "updating")
        with patch.multiple(r, ROOT=clone, LOCK=clone / "var/lib/pacman/db.lck"):
            r.restore(self.config, state, state["clone"])
        self.assertEqual(r.STATUS.read_text(), "healthy")

    def test_new_kernel_trial_requires_fresh_matching_boot(self):
        self.config.update(loader="systemd-boot", generator="mkinitcpio")
        state = self.prepare()
        (r.BOOT / "vmlinuz-linux").write_text("new")
        with self.assertRaises(ValueError):
            r.trial(self.config, state)
        (self.root / "usr/lib/modules" / self.release / "vmlinuz").write_text("new")
        r.trial(self.config, state)
        name = state["tag"] + "-normal"
        self.assertIn(("bootctl", "set-oneshot", name + ".conf"), self.calls)
        r.CMDLINE.write_text("pentad.entry=" + name)
        with self.assertRaises(ValueError):
            r.health(self.config, state, "@")
        r.BOOT_ID.write_text("second")
        with self.assertRaises(ValueError):
            r.health(self.config, state, state["clone"])
        r.health(self.config, state, "@")
        self.assertEqual(self.calls[-1], ("bootctl", "set-default", name + ".conf"))
        self.assertEqual(r.STATUS.read_text(), "healthy")

    def test_corrupted_backup_never_arms_trial(self):
        state = self.prepare()
        (r.STORE / state["tag"] / "vmlinuz-linux").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            r.trial(self.config, state)
        self.assertNotIn(("grub-reboot", state["tag"] + "-normal"), self.calls)

    def test_missing_image_or_failed_copy_stops_before_selection(self):
        with patch.object(r.shutil, "copyfile", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.prepare()
        (r.BOOT / "initramfs-linux-lts.img").unlink()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse((r.STORE / "state.json").exists())
        self.assertFalse(any(args[0] == "grub-set-default" for args in self.calls))

    def test_missing_boot_mount_and_bad_volume(self):
        for result in ("", "wrong-uuid"):
            with patch.object(r, "mount", side_effect=["btrfs", "abcd", result]):
                with self.assertRaisesRegex(ValueError, "volume"):
                    r.check_layout(self.config)
        self.assertFalse(self.calls)

    def test_dracut_repair_after_interrupted_generation(self):
        state = self.prepare()
        (r.BOOT / "vmlinuz-linux").unlink()
        r.repair(self.config, state, "@")
        self.assertEqual((r.BOOT / "vmlinuz-linux").read_text(), "linux")
        self.assertTrue(any(call[0] == "dracut" and call[-1] == self.release for call in self.calls))
        self.assertEqual(r.STATUS.read_text(), "trial")

    def test_snapshot_managers_and_emergency_menu(self):
        for provider in ("timeshift", "snapper"):
            self.config["provider"] = provider
            state = self.prepare()
            self.assertTrue(any(call[0] == provider for call in self.calls))
            menu = (r.BOOT / "grub/pentad.cfg").read_text()
            self.assertIn("pentad.recovery=1", menu)
            self.assertIn("rootflags=subvol=/" + state["clone"], menu)
            self.assertIn("/pentad/" + state["tag"] + "/initramfs-linux.img", menu)

    def test_state_cannot_supply_arbitrary_restore_paths(self):
        state = self.prepare()
        r.validate_state(state, self.config)
        state["before"]["hashes"]["../outside"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Unexpected boot file"):
            r.validate_state(state, self.config)

    def test_failed_service_does_not_promote_trial(self):
        state = self.prepare()
        r.trial(self.config, state)
        r.BOOT_ID.write_text("second")
        r.CMDLINE.write_text("pentad.entry=" + state["tag"] + "-normal")
        with patch.object(r, "run", return_value="failed.service"):
            with self.assertRaisesRegex(ValueError, "health check failed"):
                r.health(self.config, state, "@")
        self.assertEqual(r.STATUS.read_text(), "trial")

    def test_wrong_initramfs_release_keeps_default_on_backup(self):
        state = self.prepare()
        for generator in ("dracut", "mkinitcpio"):
            with self.subTest(generator=generator):
                config = dict(self.config, generator=generator)
                (r.BOOT / "initramfs-linux.img").write_text("usr/lib/modules/other/kernel/")
                with self.assertRaisesRegex(ValueError, "Wrong initramfs"):
                    r.trial(config, state)
                self.assertEqual(r.STATUS.read_text(), "updating")
                self.assertNotIn(("grub-reboot", state["tag"] + "-normal"), self.calls)
                r.verify_backup(state)

    def test_grub_rejects_unsaved_default_before_update(self):
        def ignore_default(*args):
            if args[0] == "grub-editenv":
                return "saved_entry=other"
            return self.run_fake(*args)

        with patch.object(r, "run", ignore_default):
            with self.assertRaisesRegex(ValueError, "GRUB did not save"):
                self.prepare()
        self.assertFalse((r.STORE / "state.json").exists())
        self.assertFalse(any(args[0] == "grub-reboot" for args in self.calls))

    def test_failed_trial_selection_cannot_be_promoted_or_replaced(self):
        state = self.prepare()
        with patch.object(r, "select", side_effect=OSError("read-only firmware")):
            with self.assertRaises(OSError):
                r.trial(self.config, state)
        persisted = r.json.loads((r.STORE / "state.json").read_text())
        self.assertEqual(persisted["phase"], "verified")
        self.assertEqual(r.STATUS.read_text(), "verified")
        with self.assertRaises(ValueError):
            r.health(self.config, persisted, "@")
        with self.assertRaises(ValueError):
            r.prepare(self.config, "@", persisted)
        r.verify_backup(persisted)

    def test_second_update_preserves_previous_boot_files_and_menu(self):
        first = self.prepare()
        r.trial(self.config, first)
        r.BOOT_ID.write_text("second")
        r.CMDLINE.write_text("pentad.entry=" + first["tag"] + "-normal")
        r.health(self.config, first, "@")
        r.prepare(self.config, "@", first)
        second = r.json.loads((r.STORE / "state.json").read_text())
        self.assertNotEqual(first["tag"], second["tag"])
        for point in (first, second):
            r.verify_backup(point)
            self.assertIn("--id " + point["tag"] + "-last", (r.BOOT / "grub/pentad.cfg").read_text())

    def test_power_loss_during_state_replacement_keeps_previous_record(self):
        state = self.prepare()
        with patch.object(r.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                r.trial(self.config, state)
        persisted = r.json.loads((r.STORE / "state.json").read_text())
        self.assertEqual(persisted["phase"], "updating")
        self.assertEqual({p.name for p in r.STORE.iterdir()}, {"state.json", state["tag"]})
        self.assertNotIn(("grub-reboot", state["tag"] + "-normal"), self.calls)

    def test_grub_preserves_each_kernel_version_and_matching_subvolume(self):
        first = self.prepare()
        previous = (r.BOOT / "grub/pentad.cfg").read_text()
        second = dict(first, tag="pentad-aaaaaaaaaaaaaaaa", clone="@/.pentad-aaaaaaaaaaaaaaaa",
                      before={"versions": {"linux": "7.4-new", "linux-lts": "6.19-new"}})
        menu = r.grub_menu(self.config, second, previous)
        for state in (first, second):
            for base, release in state["before"]["versions"].items():
                suffix = "-last" if base == "linux" else "-kernel-linux-lts"
                name = state["tag"] + suffix
                self.assertEqual(menu.count("--id " + name + " {"), 1)
                title, body = menu.split("--id " + name + " {")
                self.assertIn(f"{base} {release}", title.splitlines()[-1])
                body = body.split("\n}")[0]
                self.assertIn(f"linux /pentad/{state['tag']}/vmlinuz-{base} ", body)
                self.assertIn(f"initrd /pentad/{state['tag']}/initramfs-{base}.img", body)
                self.assertIn("rootflags=subvol=/" + state["clone"], body)

    def test_grub_include_supports_generator_and_existing_custom_menu(self):
        custom = r.BOOT / "grub/custom.cfg"
        self.assertFalse(r.has_grub_menu("source $prefix/custom.cfg", custom))
        self.assertTrue(r.has_grub_menu("  source $prefix/pentad.cfg", custom))
        custom.write_text("source $prefix/pentad.cfg\n")
        self.assertTrue(r.has_grub_menu("source $prefix/custom.cfg", custom))
        self.assertFalse(r.has_grub_menu("# source $prefix/pentad.cfg", custom))

    def test_manual_grub_history_preserves_default_and_both_kernel_families(self):
        config = dict(self.config, mode="manual", root="@", boot_uuid="abcd")
        grub = r.BOOT / "grub"
        original = 'set default="0"\n  source ${config_directory}/custom.cfg\n'
        (grub / "grub.cfg").write_text(original)
        r.archive_kernels(config, setup=True)
        self.assertTrue(r.has_grub_menu(original, grub / "custom.cfg"))
        first = (grub / "pentad.cfg").read_text()
        r.archive_kernels(config)
        menu = (grub / "pentad.cfg").read_text()
        self.assertTrue(menu.endswith(first))
        self.assertEqual(menu.count("menuentry "), 4)
        self.assertEqual((grub / "grub.cfg").read_text(), original)
        self.assertNotIn("set default", menu)
        self.assertFalse(any(args[0] in ("grub-reboot", "grub-set-default") for args in self.calls))
        self.assertFalse(r.STATUS.exists())
        for part in menu.split("menuentry ")[1:]:
            name = part.split("--id ")[1].split()[0]
            tag, base = name.split("-kernel-")
            self.assertIn(f"linux /@/.{tag}/boot/vmlinuz-{base} ", part)
            self.assertIn(f"initrd /@/.{tag}/boot/initramfs-{base}.img", part)
            self.assertIn(f"rootflags=subvol=/@/.{tag}", part)
            self.assertTrue((r.ROOT / ("." + tag) / "boot" / ("vmlinuz-" + base)).is_file())

    def test_manual_setup_refuses_to_replace_unrelated_custom_cfg(self):
        grub = r.BOOT / "grub"
        (grub / "grub.cfg").write_text("source $prefix/custom.cfg\n")
        custom = grub / "custom.cfg"
        custom.write_text("# local entries\n")
        with self.assertRaisesRegex(ValueError, "GRUB include"):
            r.archive_kernels(dict(self.config, mode="manual", root="@"), setup=True)
        self.assertEqual(custom.read_text(), "# local entries\n")
        self.assertFalse((grub / "pentad.cfg").exists())
