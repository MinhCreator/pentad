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
args = sys.argv[1:]
with open('calls', 'a') as log:
    print(*args, file=log)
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
        self.env = {'PATH': folder.name, 'TMPDIR': folder.name, 'XDG_CURRENT_DESKTOP': 'niri'}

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
        self.assertEqual((self.root / 'calls').read_text().splitlines(), [toggle, toggle, toggle, '--cancel'])
