import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[2] / 'tools'
FAKE = """
from pathlib import Path
import sys
import json
args = sys.argv[1:]
name = Path(sys.argv[0]).name
if name == 'pacman' and args[:2] == ['-Si', '--']:
    import json
    repo = json.loads(Path('repositories').read_text()) if Path('repositories').exists() else {}
    package = args[-1]
    if package in repo:
        print('Name            : ' + package)
        print('URL             : ' + repo[package])
        sys.exit(0)
    sys.exit(1)
if name in ('pkexec', 'xdg-terminal-exec') and ('pentad-packages' in args or 'pentad-voice-install' in args):
    import shutil
    receipt = Path(args[args.index('pentad-voice-install') + 1]) if name == 'xdg-terminal-exec' else None
    package = args[-1]
    provider = package.removeprefix('aur/').removesuffix('-bin')
    status = Path('transaction-status').read_text().strip() if Path('transaction-status').exists() else '0'
    with open('calls', 'a') as log:
        print(name, *args, file=log)
    if receipt:
        (receipt / 'started').write_text('started')
    if status == '0' and not Path('omit-binary').exists():
        shutil.copyfile(sys.argv[0], provider)
        Path(provider).chmod(0o700)
    if receipt:
        (receipt / 'result').write_text(status)
        sys.exit(0)  # launcher exit is not the package transaction exit
    sys.exit(int(status))
if '--help' in args:
    print('--toggle-transcription --cancel --output-file configure')
    sys.exit(0)
if name == 'pgrep':
    print('123')
    sys.exit(0)
if name == 'systemctl' and 'show' in args:
    print('loaded')
    sys.exit(0)
if name == 'systemctl' and 'is-active' in args:
    print('active' if Path('active').exists() else 'inactive')
    sys.exit(0)
if args[:1] == ['status']:
    print(json.dumps({'alt': Path('state').read_text() if Path('state').exists() else 'idle'}))
    sys.exit(0)
with open('calls', 'a') as log:
    print(name, *args, file=log)
if args[:2] == ['record', 'start']:
    Path('destination').write_text(args[3])
if args == ['record', 'stop']:
    Path(Path('destination').read_text()).write_text('Draft text')
"""


class VoiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = {'PATH': folder.name, 'TMPDIR': folder.name, 'HOME': folder.name, 'XDG_CURRENT_DESKTOP': 'niri'}

    def install(self, name):
        app = self.root / name
        app.write_text(f'#!{sys.executable}\n' + FAKE)
        app.chmod(0o700)

    def invoke(self, script, args, data):
        return subprocess.run([sys.executable, '-I', str(TOOLS / script), *args], input=data,
                              capture_output=True, text=True, timeout=8, env=self.env, cwd=self.root)

    def discover(self):
        reply = self.invoke('pentad_system.py', [], '{"operation":"voice-apps"}')
        return json.loads(reply.stdout)['installed']

    def test_discovery_and_missing_executable(self):
        self.assertEqual(self.discover(), [])
        self.install('handy')
        self.assertEqual(self.discover(), ['handy'])
        (self.root / 'handy').unlink()
        self.assertEqual(self.discover(), [])
        self.assertNotEqual(self.invoke('pentad_voice.py', ['handy'], 'stop\n').returncode, 0)
        self.assertNotEqual(self.invoke('pentad_voice.py', ['other'], 'stop\n').returncode, 0)

    def test_voxtype_returns_only_completed_drafts_and_cleans_up(self):
        self.install('voxtype')
        self.install('pgrep')
        for action in ['stop\n', 'cancel\n', '']:
            result = self.invoke('pentad_voice.py', ['voxtype'], action)
            self.assertEqual(result.returncode, 0, result.stderr)
            events = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(events[0], {'state': 'recording'})
            self.assertEqual(events[1:], [{'state': 'done', 'text': 'Draft text'}] if action == 'stop\n' else [])
            self.assertFalse(Path((self.root / 'destination').read_text()).parent.exists())

    def test_handy_finishes_or_cancels_on_close(self):
        self.install('handy')
        for action in ['stop\n', '']:
            result = self.invoke('pentad_voice.py', ['handy'], action)
            self.assertEqual(result.returncode, 0, result.stderr)
        toggle = '--toggle-transcription'
        self.assertEqual((self.root / 'calls').read_text().splitlines(), [f'handy {toggle}'] * 3 + ['handy --cancel'])

    def status(self):
        return json.loads(self.invoke('pentad_system.py', [], '{"operation":"voice-apps"}').stdout)

    def test_voxtype_idle_is_not_ready_without_daemon_and_busy_never_records(self):
        self.install('voxtype')
        self.assertEqual(self.status()['providers']['voxtype']['state'], 'daemon-stopped')
        self.assertNotEqual(self.invoke('pentad_voice.py', ['voxtype'], 'stop\n').returncode, 0)
        self.install('pgrep')
        self.assertEqual(self.status()['providers']['voxtype']['state'], 'available')
        (self.root / 'state').write_text('recording')
        self.assertEqual(self.status()['providers']['voxtype']['state'], 'busy')
        self.assertNotEqual(self.invoke('pentad_voice.py', ['voxtype'], 'stop\n').returncode, 0)
        self.assertFalse((self.root / 'calls').exists())

    def test_only_shortcut_is_exposed_and_external_hotkey_is_not_claimed(self):
        self.install('handy')
        self.install('voxtype')
        handy = self.root / '.local/share/com.pais.handy/settings_store.json'
        handy.parent.mkdir(parents=True)
        handy.write_text(json.dumps({'settings': {'bindings': {'transcribe': {'current_binding': 'ctrl+space'}},
                                                  'api_key': 'SECRET'}}))
        voxtype = self.root / '.config/voxtype/config.toml'
        voxtype.parent.mkdir(parents=True)
        voxtype.write_text('[hotkey]\nenabled = false\nkey = "SCROLLLOCK"\n')
        providers = self.status()['providers']
        self.assertEqual(providers['handy']['binding'], 'ctrl+space')
        self.assertEqual(providers['voxtype']['bindingSource'], 'compositor')
        self.assertEqual(providers['voxtype']['binding'], '')
        self.assertNotIn('SECRET', json.dumps(providers))
        voxtype.write_text('[hotkey]\nenabled = true\nkey = "SCROLLLOCK"\nmodifiers = ["LEFTCTRL"]\n')
        self.assertEqual(self.status()['providers']['voxtype']['binding'], 'LEFTCTRL + SCROLLLOCK')

    def test_voice_actions_cannot_be_arbitrary_commands(self):
        self.install('handy')
        for action, provider in [('install', 'handy'), ('configure', 'sh'), ('exec', 'handy'), ('start-service', 'handy')]:
            data = json.dumps({'operation': 'voice-action', 'action': action, 'provider': provider})
            self.assertFalse(json.loads(self.invoke('pentad_system.py', [], data).stdout)['ok'])
        self.assertFalse((self.root / 'calls').exists())

    def test_open_config_is_detached_only_on_explicit_action(self):
        self.install('handy')
        data = json.dumps({'operation': 'voice-action', 'action': 'configure', 'provider': 'handy'})
        self.assertTrue(json.loads(self.invoke('pentad_system.py', [], data).stdout)['ok'])
        import time
        for _ in range(50):
            if (self.root / 'calls').exists():
                break
            time.sleep(.02)
        self.assertEqual((self.root / 'calls').read_text().strip(), 'handy')

    def test_explicit_user_daemon_start_never_enables_autostart(self):
        self.install('voxtype')
        self.install('systemctl')
        self.assertEqual(self.status()['providers']['voxtype']['state'], 'daemon-stopped')
        self.assertFalse((self.root / 'calls').exists())
        data = json.dumps({'operation': 'voice-action', 'action': 'start-service', 'provider': 'voxtype'})
        self.assertTrue(json.loads(self.invoke('pentad_system.py', [], data).stdout)['ok'])
        self.assertEqual((self.root / 'calls').read_text().strip(), 'systemctl --user start voxtype.service')
        (self.root / 'active').touch()
        self.assertFalse(json.loads(self.invoke('pentad_system.py', [], data).stdout)['ok'])
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['systemctl --user start voxtype.service'])

    def package_repo(self, mapping):
        (self.root / 'repositories').write_text(json.dumps(mapping))

    def install_action(self, provider):
        return json.loads(self.invoke('pentad_system.py', [], json.dumps(dict(operation='voice-action', action='install', provider=provider))).stdout)

    def test_native_repo_install_works_without_aur_helper_or_terminal(self):
        self.install('pacman')
        self.install('pkexec')
        self.package_repo({'voxtype': 'https://voxtype.io/', 'handy-bin': 'https://github.com/cjpais/Handy'})
        status = self.status()
        self.assertEqual(status['install']['voxtype'], {'method': 'repo', 'package': 'voxtype'})
        self.assertEqual(status['install']['handy'], {'method': 'repo', 'package': 'handy-bin'})
        self.assertTrue(status['canInstall'])
        self.assertFalse(status['canTerminal'])
        self.assertFalse((self.root / 'calls').exists())
        self.assertEqual(self.install_action('voxtype'), {'ok': True, 'installed': True})
        self.assertIn('voxtype', self.status()['installed'])
        call = (self.root / 'calls').read_text()
        self.assertTrue(call.startswith('pkexec sh -c '))
        self.assertIn('pentad-packages voxtype', call)
        self.assertNotIn('handy-bin', call)

    def test_install_routes_per_app_and_recheck_availability(self):
        self.install('pacman'); self.install('pkexec')
        self.package_repo({'voxtype-bin': 'https://github.com/peteonrails/voxtype', 'handy': 'https://unrelated.example'})
        status = self.status()
        self.assertEqual(status['install']['voxtype']['method'], 'repo')
        self.assertEqual(status['install']['handy']['reason'], 'no-aur-helper')
        self.package_repo({})  # stale UI cannot trigger an old install plan
        self.assertEqual(self.install_action('voxtype'), {'ok': False, 'reason': 'no-aur-helper'})
        self.assertFalse((self.root / 'calls').exists())

    def test_native_denial_and_success_without_provider_do_not_report_installed(self):
        self.install('pacman'); self.install('pkexec')
        self.package_repo({'voxtype': 'https://voxtype.io'})
        (self.root / 'transaction-status').write_text('126')
        self.assertEqual(self.install_action('voxtype'), {'ok':False,'reason':'denied'})
        (self.root / 'transaction-status').write_text('0')
        (self.root / 'omit-binary').touch()
        self.assertEqual(self.install_action('voxtype'), {'ok':False,'reason':'install-not-detected'})
        self.assertNotIn('voxtype',self.status()['installed'])

    def test_aur_terminal_reports_real_receipt_and_rediscovers_provider(self):
        self.install('xdg-terminal-exec'); self.install('pacman'); self.install('paru')
        self.assertEqual(self.status()['install']['voxtype'], {'method':'aur','package':'voxtype-bin'})
        self.assertFalse((self.root / 'calls').exists())
        (self.root / 'transaction-status').write_text('130')
        self.assertEqual(self.install_action('voxtype'), {'ok':False,'reason':'cancelled'})
        (self.root / 'transaction-status').write_text('1')
        self.assertEqual(self.install_action('voxtype'), {'ok':False,'reason':'install-failed'})
        (self.root / 'transaction-status').write_text('0')
        self.assertEqual(self.install_action('voxtype'), {'ok':True,'installed':True})
        calls=(self.root / 'calls').read_text()
        self.assertIn('xdg-terminal-exec bash -c ',calls)
        self.assertIn('read -r answer',calls)
        self.assertIn(str(self.root / 'paru') + ' -Syu --needed --confirm -- aur/voxtype-bin',calls)
        self.assertIn('voxtype',self.status()['installed'])

    def test_missing_unsupported_system_and_terminal_are_explained(self):
        self.assertEqual(self.status()['install']['handy']['reason'], 'unsupported-system')
        self.install('pacman'); self.install('yay')
        self.assertEqual(self.status()['install']['handy']['reason'], 'no-terminal')
        self.assertFalse((self.root / 'calls').exists())

    def test_terminal_wrapper_decline_is_not_a_package_transaction(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('voice', TOOLS/'pentad_voice.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        receipt = self.root/'receipt'; receipt.mkdir()
        self.install('paru')
        command = ['/bin/bash', '-c', module.TERMINAL_INSTALL, 'pentad-voice-install', str(receipt),
                   'voxtype-bin', str(self.root/'paru'), '-Syu', '--needed', '--confirm', '--', 'voxtype-bin']
        decline = subprocess.run(command, input='n\n', text=True, capture_output=True, timeout=5, cwd=self.root, env=self.env)
        self.assertEqual(decline.returncode,130)
        self.assertEqual((receipt/'result').read_text().strip(),'130')
        self.assertFalse((self.root/'calls').exists())
        accept = subprocess.run(command, input='yes\n\n', text=True, capture_output=True, timeout=5, cwd=self.root, env=self.env)
        self.assertEqual(accept.returncode,0)
        self.assertEqual((receipt/'result').read_text().strip(),'0')
        self.assertEqual((self.root/'calls').read_text().strip(),'paru -Syu --needed --confirm -- voxtype-bin')
