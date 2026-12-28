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

    def test_install_opens_fixed_terminal_transaction_but_never_calls_package_manager_itself(self):
        self.install('xdg-terminal-exec')
        self.install('pacman')
        self.install('paru')
        self.assertTrue(self.status()['canInstall'])
        self.assertFalse((self.root / 'calls').exists())
        data = json.dumps({'operation': 'voice-action', 'action': 'install', 'provider': 'voxtype'})
        self.assertTrue(json.loads(self.invoke('pentad_system.py', [], data).stdout)['ok'])
        import time
        for _ in range(50):
            if (self.root / 'calls').exists():
                break
            time.sleep(.02)
        calls = (self.root / 'calls').read_text().splitlines()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith('xdg-terminal-exec bash -c '))
        self.assertTrue(calls[0].endswith('pentad-voice-install ' + str(self.root / 'paru') + ' voxtype-bin'))
        self.assertIn('read -r answer', calls[0])
