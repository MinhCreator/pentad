"""One-shot app contexts: persistence and command trust boundaries."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import pentad_launch_context as context
import pentad_routes as routes
import pentad_tunnel as tunnel
from pentad_files import Conflict
sys.path.pop(0)


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.app = 'editor.desktop'
        self.argv = ['/usr/bin/editor', 'a "file"; $HOME']
        self.proxy = dict(name='Local proxy', kind='proxy', target='socks5h://localhost:9000')
        self.enterContext(patch.object(context, 'native_command', return_value=self.argv))
        self.process = self.enterContext(patch.object(context, 'process_state', return_value=''))
        self.spawn = self.enterContext(patch.object(routes, 'spawn'))

    def request(self, op, **args):
        return routes.handle(dict(operation=op, root=self.root, app=self.app, argv=self.argv, **args))

    def enable(self):
        return self.request('save', experimental=True, revision=self.request('read')['revision'])

    def profile(self, name='test', data=None):
        return self.request('save', profileId=name, profile=data or self.proxy,
                            revision=self.request('read')['revision'])

    def launch(self, **args):
        return self.request('launch', profileId='test', profileRevision=self.request('read')['revision'], **args)

    def test_one_shot_never_persists_or_changes_default(self):
        prior = self.request('save', rule={'kind':'proxy','target':'http://localhost:8080'}, revision=None)
        self.assertFalse(prior['experimental'])
        self.profile()
        self.assertEqual(self.launch()['reason'], 'experimental-disabled')
        self.enable()
        record = Path(self.root, 'app-routes.json')
        original = record.read_bytes()
        with patch.dict(os.environ, {'NO_PROXY':'*'}):
            self.assertTrue(self.launch()['ok'])
            self.assertEqual(self.spawn.call_args.args[0], self.argv)
            self.assertEqual(self.spawn.call_args.args[2]['ALL_PROXY'], self.proxy['target'])
            self.assertNotIn('NO_PROXY', self.spawn.call_args.args[2])
        self.assertEqual(record.read_bytes(), original)
        self.assertTrue(self.request('launch')['ok'])
        self.assertEqual(self.spawn.call_args.args[2]['ALL_PROXY'], 'http://localhost:8080')

    def test_stale_removed_and_running_without_fallback(self):
        self.enable()
        saved = self.profile()
        self.profile(data=dict(self.proxy, target='http://localhost:8081'))
        self.assertEqual(self.request('launch', profileId='test', profileRevision=saved['revision'])['reason'], 'profile-stale')
        self.process.return_value = 'app-running'
        self.assertEqual(self.launch()['reason'], 'app-running')
        self.process.return_value = 'process-list-unavailable'
        self.assertEqual(self.launch()['reason'], 'process-list-unavailable')
        self.request('save', profileId='test', profile=None, revision=self.request('read')['revision'])
        self.assertEqual(self.launch()['reason'], 'profile-missing')
        self.spawn.assert_not_called()

    def test_profile_validation_and_revision_conflicts(self):
        self.enable()
        saved = self.profile()
        for key, data in [
            ('bad/id', self.proxy), ('test', dict(self.proxy, extra='surprise')),
            ('test', dict(self.proxy, target='socks5://user:pass@localhost:80')),
            ('test', dict(self.proxy, name='\x00bad')), ('test', dict(name='Sandbox',kind='sandbox',target='/home')),
            ('test', dict(name='VM',kind='vm',target='--connect=ssh://other')),
            ('test', dict(name='VPN',kind='tailscale',target='100.64.0.2/32')),
        ]:
            with self.subTest(key=key,data=data), self.assertRaises(ValueError):
                self.request('save', profileId=key, profile=data, revision=saved['revision'])
        with self.assertRaises(Conflict):
            self.request('save', profileId='test', profile=None, revision=None)

    def test_wireguard_failure_no_fallback_and_private_environment(self):
        self.enable()
        self.profile(data=dict(name='Tunnel',kind='wireguard',target='/tmp/vpn.conf'))
        with patch.object(routes,'isolated',return_value=False) as isolate, patch.dict(os.environ, {
            'DBUS_SESSION_BUS_ADDRESS':'unix:path=/run/user/session/bus', 'DISPLAY':':0', 'SSH_AUTH_SOCK':'/run/auth',
            'NO_PROXY':'*'
        }):
            self.assertEqual(self.launch(), {'ok':False,'reason':'tunnel'})
            env = isolate.call_args.args[3]
            self.assertEqual(env['DBUS_SESSION_BUS_ADDRESS'],'unix:path=/dev/null')
            self.assertNotIn('DISPLAY',env)
            self.assertNotIn('SSH_AUTH_SOCK',env)
        self.spawn.assert_not_called()

    def test_tailscale_wrong_node_does_not_change_exit_or_launch_direct(self):
        self.enable()
        self.profile(data=dict(name='Exit two',kind='tailscale',target='100.64.0.2'))
        with patch.object(routes,'tailscale_ready',return_value=True), patch.object(routes.subprocess,'run') as command:
            command.return_value.stdout = 'exit-node\n'
            self.assertEqual(self.launch()['reason'],'tailscale-exit-node')
            command.assert_called_once()
            self.assertEqual(command.call_args.args[0],['sudo','-n','--',routes.TAILSCALE_LAUNCHER])
            self.assertEqual(json.loads(command.call_args.kwargs['input'])['target'],'100.64.0.2')
        self.spawn.assert_not_called()

    def test_sandbox_unavailable_never_runs_host_command(self):
        self.enable()
        self.profile(data=dict(name='Offline',kind='sandbox',target=''))
        with patch.object(context,'sandbox_ready',return_value=False), patch.object(context,'launch_sandbox') as execute:
            self.assertEqual(self.launch()['reason'],'sandbox-unavailable')
            execute.assert_not_called()
        with patch.object(context,'sandbox_ready',return_value=True), patch.object(context,'launch_sandbox',return_value=False):
            self.assertEqual(self.launch(),{'ok':False,'reason':'sandbox'})
        self.spawn.assert_not_called()

    def test_vm_console_is_not_app_launch_and_never_guesses_guest_command(self):
        self.enable()
        self.profile(data=dict(name='Guest',kind='vm',target='dev_vm'))
        self.assertEqual(self.launch()['reason'],'unsupported')
        revision = self.request('read')['revision']
        with patch.object(context,'vm_state',return_value='vm-not-running'):
            self.assertEqual(self.request('launch-vm', profileId='test',profileRevision=revision)['reason'],'vm-not-running')
        self.spawn.assert_not_called()
        with patch.object(context,'vm_state',return_value=''), patch.object(context,'fixed_binary',return_value='/usr/bin/virt-viewer'):
            self.spawn.return_value.poll.return_value=None
            self.assertTrue(self.request('launch-vm',profileId='test',profileRevision=revision)['ok'])
            self.assertEqual(self.spawn.call_args.args[0],['/usr/bin/virt-viewer','--connect','qemu:///session','--','dev_vm'])
        self.assertEqual(self.request('launch-vm',profileId='test')['reason'],'profile-stale')


class ContextBoundaries(unittest.TestCase):
    def test_direct_command_only(self):
        with patch.object(context.shutil,'which',return_value='/usr/bin/echo'):
            self.assertEqual(context.native_command(['echo',';evil'],''),[str(Path('/usr/bin/echo').resolve()),';evil'])
            for argv in [['sh','-c','echo'],['flatpak','run','org.foo'],['env','FOO=1','echo'],['echo','\x00']]:
                with self.assertRaises(ValueError):
                    context.native_command(argv,'')

    def test_process_check_matches_exact_command_in_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp,'123')
            p.mkdir()
            (p/'comm').write_text('editor\n')
            (p/'cmdline').write_bytes(b'/usr/bin/editor\0argument\0')
            (p/'exe').symlink_to('/usr/bin/editor')
            self.assertEqual(context.process_state('editor.desktop',['/usr/bin/editor'],tmp),'app-running')
            self.assertEqual(context.process_state('other.desktop',['/usr/bin/other'],tmp),'')
            (p/'cmdline').unlink()
            (p/'comm').unlink()
            (p/'exe').unlink()
            p.rmdir()
            self.assertEqual(context.process_state('editor.desktop',['/usr/bin/editor'],tmp),'process-list-unavailable')

    def test_sandbox_command_no_host_directories_or_broker(self):
        with patch.object(context,'fixed_binary',return_value='/usr/bin/bwrap'), patch.object(context,'wayland_socket',return_value='/run/user/1000/wayland-7'), patch.object(os,'getuid',return_value=1000):
            cmd = context.sandbox_command(['/usr/bin/editor',';evil'],{},'/tmp/private-launch-ack')
        for option in ('--unshare-user','--unshare-net','--unshare-pid','--unshare-ipc','--disable-userns','--clearenv'):
            self.assertIn(option,cmd)
        self.assertNotIn('--share-net',cmd)
        self.assertEqual(cmd.count('--bind'),1)
        self.assertEqual(cmd[cmd.index('--bind')+1:cmd.index('--bind')+3],['/tmp/private-launch-ack','/run/pentad/started'])
        self.assertNotIn('/run/user/1000/bus',cmd)
        self.assertIn('/run/user/1000/wayland-7',cmd)
        self.assertIn('unix:path=/dev/null',cmd)
        self.assertEqual(cmd[-2:],['/usr/bin/editor',';evil'])
        self.assertIn(context.SANDBOX_START,cmd)

    @patch.object(tunnel.os, 'getuid', return_value=1000)
    @patch.object(tunnel.os, 'geteuid', return_value=1000)
    @patch.object(tunnel.os, 'readlink', return_value='private')
    @patch.object(tunnel.subprocess, 'check_output')
    @patch.object(tunnel.subprocess, 'run')
    def test_strict_wireguard_ipv6_route(self, run, ip, *_):
        request = dict(namespace='host', uid=1000, strict=True)
        for result, expected in [
            (Mock(returncode=0, stdout='[{"dev":"wg0"}]'), True),
            (Mock(returncode=0, stdout='[{"dev":"veth0"}]'), False),
            (Mock(returncode=2, stderr='RTNETLINK answers: Network is unreachable'), True),
            (Mock(returncode=1, stderr='permission denied'), False),
        ]:
            ip.side_effect = ['[{"ifname":"wg0","flags":["UP"]}]', '[{"dev":"wg0"}]']
            run.return_value = result
            self.assertEqual(tunnel.ready(request),expected)

    def test_actual_cli_one_shot_proxy_for_native_process(self):
        if not Path('/usr/bin/python3').is_file():
            self.skipTest('system Python unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script, marker = root/'pentad-context-receipt-probe', root/'receipt'
            script.write_text("#!/usr/bin/python3\nimport os,sys,pathlib\n"
                              "pathlib.Path(sys.argv[1]).write_text(os.environ.get('ALL_PROXY','')+'|'+os.environ.get('NO_PROXY',''))\n")
            script.chmod(0o700)
            helper = [sys.executable,str(ROOT/'tools/pentad_routes.py')]
            def cmd(**payload):
                proc = subprocess.run(helper,input=json.dumps(dict(payload,root=tmp)),text=True,
                                      capture_output=True,check=True)
                return json.loads(proc.stdout)
            a = cmd(operation='save',revision=None,experimental=True)
            b = cmd(operation='save',revision=a['revision'],profileId='one',
                    profile=dict(name='Local',kind='proxy',target='socks5h://localhost:9000'))
            record = Path(tmp,'app-routes.json').read_bytes()
            # This only reads environment variables in a process. It never uses the proxy/network.
            with patch.dict(os.environ, {'NO_PROXY':'*'}):
                reply = cmd(operation='launch',profileId='one',profileRevision=b['revision'],
                            app=script.name+'.desktop',argv=[str(script),str(marker)],cwd=tmp)
            if reply.get('reason') == 'process-list-unavailable':
                self.skipTest('proc visibility unavailable in this sandbox')
            self.assertTrue(reply['ok'],reply)
            for _ in range(50):
                if marker.exists():
                    break
                time.sleep(.025)
            self.assertEqual(marker.read_text(),'socks5h://localhost:9000|')
            self.assertEqual(Path(tmp,'app-routes.json').read_bytes(),record)

    def test_cli_json_schema_and_disabled_profile(self):
        with tempfile.TemporaryDirectory() as root:
            helper = [sys.executable,str(ROOT/'tools/pentad_routes.py')]
            def cmd(payload):
                proc = subprocess.run(helper,input=json.dumps(dict(payload,root=root)),text=True,
                                      capture_output=True,check=True)
                return json.loads(proc.stdout)
            self.assertFalse(cmd({'operation':'read'})['experimental'])
            self.assertEqual(cmd({'operation':'launch','profileId':'missing','app':'editor.desktop','argv':['echo']}),
                             {'ok':False,'reason':'experimental-disabled'})


if __name__ == '__main__':
    unittest.main()
