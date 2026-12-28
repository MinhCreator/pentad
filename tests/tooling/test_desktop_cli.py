import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("pentad_desktop", ROOT / "tools/pentad_desktop.py")
DESKTOP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DESKTOP)

class DesktopCliTests(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.temp = Path(scope.name)
        self.file = self.temp / "setup.json"
        self.data = {"format":"pentad-desktop", "version":1}
        self.file.write_text(json.dumps(self.data))

    def test_import_bounded_regular_file_no_duplicate_keys(self):
        self.assertEqual(DESKTOP.read_import(str(self.file)), self.data)
        self.file.write_text('{"format":"pentad-desktop","format":"bad"}')
        with self.assertRaises(ValueError):
            DESKTOP.read_import(str(self.file))
        self.file.write_bytes(b' ' * (DESKTOP.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            DESKTOP.read_import(str(self.file))
        fifo = self.temp / "fifo"
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            DESKTOP.read_import(str(fifo))
        link = self.temp / "link"
        link.symlink_to(self.file)
        with self.assertRaises(OSError):
            DESKTOP.read_import(str(link))

    def test_export_is_new_file_private_and_not_overwritten(self):
        a = Path(DESKTOP.save_export(self.data, self.temp))
        b = Path(DESKTOP.save_export(self.data, self.temp))
        self.assertNotEqual(a, b)
        self.assertEqual(stat.S_IMODE(a.stat().st_mode), 0o600)
        self.assertEqual(json.loads(a.read_text()), self.data)

    def test_payload_requires_apply_and_undo_confirmation(self):
        for args in (["apply", str(self.file)], ["undo"]):
            with self.assertRaises(SystemExit):
                DESKTOP.payload(args)
        result = DESKTOP.payload(["apply", str(self.file), "--confirm"])
        self.assertEqual(result, {"action":"apply","file":self.data,"confirmed":True})
        self.assertEqual(DESKTOP.payload(["preview",str(self.file)]), {"action":"preview","file":self.data})

    def test_real_launcher_waits_until_write_receipt(self):
        bin_dir = self.temp / "bin"
        bin_dir.mkdir()
        log = self.temp / "log"
        qs = bin_dir / "qs"
        qs.write_text("""#!/usr/bin/env python3
import json, os, sys
assert sys.argv[1:3] == ['ipc', '--path']
assert sys.argv[4:7] == ['call','pentad','request']
assert sys.argv[7] == 'desktop'
data = json.loads(sys.argv[8])
with open(os.environ['FAKE_QS_LOG'], 'a') as f: f.write(json.dumps(data) + '\\n')
if data['action'] == 'apply':
    print('{"ok":true,"pending":true,"ticket":"desktop-test"}')
elif data['action'] == 'status':
    print('{"ok":true,"pending":false,"ticket":"desktop-test","reason":"applied"}')
else:
    raise AssertionError(data)
""")
        qs.chmod(0o755)
        env = os.environ.copy()
        for key in ["DISPLAY","WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS","HYPRLAND_INSTANCE_SIGNATURE"]:
            env.pop(key, None)
        env.update(PATH=f"{bin_dir}:{env['PATH']}", HOME=str(self.temp), XDG_CONFIG_HOME=str(self.temp),
                   XDG_STATE_HOME=str(self.temp), XDG_CACHE_HOME=str(self.temp), FAKE_QS_LOG=str(log))
        result = subprocess.run([str(ROOT/'scripts/pentad'),"desktop","apply",str(self.file),"--confirm",
                                 "--json","--path",str(self.temp)],capture_output=True,text=True,env=env,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["reason"],"applied")
        records = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(records,[{"action":"apply","file":self.data,"confirmed":True},
                                  {"action":"status","ticket":"desktop-test"}])
