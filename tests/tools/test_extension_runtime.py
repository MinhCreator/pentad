"""Installed helper + SDK/Plugins contract, isolated under a private HOME/XDG tree."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "tools/pentad_extensions.py"
EXAMPLE = ROOT / "packages/widget-api/v1/examples/extension"


class ExtensionRuntime(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.env = dict(PATH=os.defpath, HOME=str(home), PYTHONDONTWRITEBYTECODE="1",
                        XDG_STATE_HOME=str(home / "state"), XDG_CONFIG_HOME=str(home / "config"))
        self.owner = "example.hello"
        self.path = home / "config/pentad/plugins" / self.owner
        shutil.copytree(EXAMPLE, self.path)
        self.record = home / "event"

    def call(self, operation, **kwargs):
        proc = subprocess.run([sys.executable, "-B", str(HELPER)], input=json.dumps(dict(operation=operation, **kwargs)),
                              text=True, capture_output=True, timeout=14, env=self.env, cwd=self.temp.name)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        return json.loads(proc.stdout)

    def report(self):
        return self.call("list", ids=[self.owner])["items"][0]

    def grant(self, key, enabled=True, rev=None):
        return self.call("grant", ownerId=self.owner, id=key, revision=rev or self.report()["revision"], enabled=enabled)

    def run_action(self, ctx, rev=None, id="hello"):
        return self.call("run", ownerId=self.owner, id=id, revision=rev or self.report()["revision"], context=ctx)

    def worker(self, source=None):
        self.path.joinpath("worker.py").write_text(source or 'import json,os,sys\nfrom pathlib import Path\nPath(os.environ["HOME"],"event").write_text(json.dumps(json.load(sys.stdin)))\n')

    def edit(self, transform):
        path = self.path / "manifest.json"
        m = json.loads(path.read_text())
        transform(m)
        path.write_text(json.dumps(m))

    def test_discovery_grants_separate_and_send_only_context(self):
        self.worker()
        p = self.report()
        self.assertTrue(p["available"])
        self.assertFalse(p["actions"][0]["enabled"])
        self.assertFalse(p["background"]["enabled"])
        self.assertFalse(self.record.exists())
        self.assertFalse(Path(self.env["XDG_STATE_HOME"]).exists())
        self.assertEqual(self.run_action({"kind":"file"})["reason"], "denied")
        self.assertTrue(self.grant("hello")["ok"])
        self.assertTrue(self.report()["actions"][0]["enabled"])
        self.assertFalse(self.report()["background"]["enabled"])
        self.assertFalse(self.record.exists())
        self.assertTrue(self.run_action({"kind":"file"})["ok"])
        self.assertEqual(json.loads(self.record.read_text()), {"apiVersion":1,"event":"spotlight.result","actionId":"hello","context":{"kind":"file"}})
        self.assertTrue(self.grant("@background")["ok"])
        self.assertTrue(self.grant("hello",False)["ok"])
        self.assertTrue(self.run_action({}, id="@background")["ok"])
        self.assertEqual(json.loads(self.record.read_text()), {"apiVersion":1,"event":"background.tick"})
        self.assertEqual(self.run_action({"kind":"app"})["reason"], "denied")
        state = Path(self.env["XDG_STATE_HOME"])/"pentad/extension-grants-v1.json"
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)

    def test_selected_file_path_is_opaque_data_and_missing_field_rejected(self):
        self.worker()
        def choose(m):
            m["contributes"]["hooks"]["spotlight.result"][0].update(kinds=["file"], fields=["path"])
        self.edit(choose)
        self.grant("hello")
        for ctx in ({"kind":"file"}, {"kind":"file","path":"relative"}, {"kind":"app","path":"/tmp/test"},
                    {"kind":"file","path":"/selected","query":"never disclose this"},
                    {"kind":"file","path":"/bad\npath"}):
            self.assertFalse(self.run_action(ctx)["ok"])
        name = "/tmp/example ' image (1) $sample"
        self.assertTrue(self.run_action({"kind":"file","path":name})["ok"])
        self.assertEqual(json.loads(self.record.read_text())["context"], {"kind":"file","path":name})

    def test_package_code_or_installation_change_never_inherits_a_grant(self):
        self.worker()
        rev = self.report()["revision"]
        self.assertTrue(self.grant("hello", rev=rev)["ok"])
        self.worker("import sys\nsys.exit(1)\n")
        self.assertEqual(self.run_action({"kind":"app"},rev=rev)["reason"],"changed")
        p = self.report()
        self.assertEqual(p["reason"],"changed")
        self.assertFalse(p["actions"][0]["enabled"])
        self.assertEqual(self.grant("hello",rev=rev)["reason"],"changed")
        self.worker()  # Even restoring the old bytes later is a new revision.
        self.assertNotEqual(self.report()["revision"], rev)
        self.assertFalse(self.report()["actions"][0]["enabled"])
        self.assertTrue(self.grant("@background")["ok"])
        self.assertFalse(self.report()["actions"][0]["enabled"])
        self.assertFalse(self.record.exists())
        saved=self.path.with_name("old")
        self.path.rename(saved)
        shutil.copytree(saved,self.path)
        self.assertFalse(self.report()["background"]["enabled"])

    def test_widget_declares_actions_without_a_headless_shim(self):
        self.edit(lambda m: (m.pop("kind"),m.update(entry="View.qml",allowedSlots=["tools"],pentads=["right"])))
        (self.path/"View.qml").write_text("import QtQml\nQtObject {}\n")
        self.assertEqual(self.report()["kind"],"widget")
        self.assertTrue(self.grant("hello")["ok"])
        self.assertTrue(self.run_action({"kind":"app"})["ok"])

    def test_manifest_changes_unknown_hooks_and_links_rejected(self):
        self.grant("hello")
        self.edit(lambda m: m["contributes"]["hooks"].update({"future.surface":[]}))
        self.assertFalse(self.report()["available"])
        shutil.copyfile(EXAMPLE/"manifest.json",self.path/"manifest.json")
        work=self.path/"worker.py"
        work.unlink()
        work.symlink_to(EXAMPLE/"worker.py")
        self.assertFalse(self.report()["available"])
        work.unlink()
        os.mkfifo(work)
        self.assertFalse(self.report()["available"])
        self.assertFalse(self.call("list",ids=["pentad.clock"])["ok"])
        self.assertFalse(self.call("list",ids=["../other"])["ok"])

    def wait_marker(self):
        for _ in range(90):
            if self.record.exists() and self.record.read_text().isdigit():
                return int(self.record.read_text())
            time.sleep(.025)
        self.fail("worker did not start")

    def start_sleeping_worker(self):
        self.worker('import os,time\nfrom pathlib import Path\nPath(os.environ["HOME"],"event").write_text(str(os.getpid()))\ntime.sleep(25)\n')
        p=self.report()
        self.grant("hello")
        run=subprocess.Popen([sys.executable, "-B", str(HELPER)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                             text=True,env=self.env)
        self.addCleanup(self.cleanup_process, run)
        run.stdin.write(json.dumps(dict(operation="run", ownerId=self.owner,id="hello",revision=p["revision"],context={"kind":"file"}))+"\n")
        run.stdin.close()
        return run, self.wait_marker()

    @staticmethod
    def cleanup_process(proc):
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=8)
        proc.stdout.close()
        proc.stderr.close()

    def test_overlap_revocation_and_removal_cancel_worker(self):
        for mode in ("revoke","uninstall"):
            with self.subTest(mode=mode):
                run,pid=self.start_sleeping_worker()
                self.assertEqual(self.run_action({"kind":"file"})["reason"],"busy")
                if mode=="revoke":
                    self.assertTrue(self.grant("hello",False)["ok"])
                else:
                    self.path.rename(self.path.with_name("removed"))
                run.wait(timeout=4)
                self.assertEqual(json.loads(run.stdout.read())["reason"],"cancelled")
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid,0)
                self.record.unlink()

    def test_helper_sigterm_propagates_to_owned_worker(self):
        run,pid=self.start_sleeping_worker()
        run.send_signal(signal.SIGTERM)
        run.wait(timeout=4)
        self.assertEqual(json.loads(run.stdout.read())["reason"],"cancelled")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid,0)

    def test_timeout_and_worker_failure_dont_echo_worker_output(self):
        run,pid=self.start_sleeping_worker()
        run.wait(timeout=9)
        self.assertEqual(json.loads(run.stdout.read())["reason"],"timeout")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid,0)
        self.worker('import sys\nprint("private",file=sys.stderr)\nprint("private")\nsys.exit(1)\n')
        self.grant("hello")
        self.assertEqual(self.run_action({"kind":"app"}),{"ok":False,"reason":"failed"})

    @unittest.skipUnless(shutil.which("node"), "optional developer SDK needs Node")
    def test_cli_scaffold_validate_pack_and_inspect(self):
        # The public launcher resolves the SDK relative to its checkout; no shell or session.
        base=Path(self.temp.name)
        env=dict(self.env,PATH=os.environ["PATH"])
        def sdk(*args):
            p=subprocess.run([str(ROOT/"scripts/pentad"),"sdk",*map(str,args)],
                             env=env,cwd=base,capture_output=True,text=True,timeout=12)
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout)
        dest=base/"scaffold"
        self.assertTrue(sdk("init","extension",dest,"--id","sample.demo","--name","Demo")["ok"])
        self.assertFalse((dest/"View.qml").exists())
        self.assertEqual(sdk("validate",dest)["kind"],"extension")
        self.assertTrue(sdk("pack",dest,base/"demo.tar")["ok"])
        r=sdk("inspect",base/"demo.tar")
        self.assertEqual(r["contributions"]["worker"],"worker.py")
        self.assertFalse(self.record.exists())


if __name__ == "__main__":
    unittest.main()
