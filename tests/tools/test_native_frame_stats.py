"""Parity at Game Hub's existing Python CLI, with a real release-built Rust accelerator."""
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'tools/pentad_game_stats.py'
SPEC = importlib.util.spec_from_file_location('game_stats', SOURCE)
stats = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stats)


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('cargo'), 'Linux and cargo needed for helper parity')
class NativeFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        top = Path(tmp.name)
        subprocess.run(['cargo', 'build', '--offline', '--locked', '--release', '--manifest-path',
                        str(ROOT / 'native/pentad-frame-stats/Cargo.toml'), '--target-dir', str(top / 'target')],
                       check=True, timeout=60, capture_output=True)
        cls.helpers = top / 'helpers'
        cls.helpers.mkdir()
        cls.binary = cls.helpers / 'pentad-frame-stats'
        shutil.copy2(top / 'target/release/pentad-frame-stats', cls.binary)
        shutil.copy2(SOURCE, cls.helpers / SOURCE.name)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'state/pentad/frames'
        self.folder.mkdir(parents=True)
        substitute = patch.object(stats, 'FRAME_HELPER', self.binary)
        substitute.start()
        self.addCleanup(substitute.stop)

    def log(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_native_matches_reference_deterministically(self):
        rng = random.Random(101)
        for count in (0, 9, 10, 99, 100, 101, 1000, 9001):
            with self.subTest(count=count):
                values = [str(rng.uniform(.25, 1975)) if i % 25 == 0 else str(rng.randint(2, 8)) for i in range(count)]
                sources = []
                reference = []
                for j, rows in enumerate((values[::2], values[1::2])):
                    csv = ('ignored\r\n fps,frametime,gpu \r\n' + '\n'.join(f'99,{val},80' for val in rows) +
                           '\n1,0,ok\n1,2000,ok\n1,NaN,ok\n1,inf,ok\n1,-4,ok\n1,8\n1,bad,ok\n')
                    sources.append(self.log(f'part{j}.csv', csv.encode()))
                    reference.extend(stats.frame_times(csv))
                self.assertEqual(stats.native_stats(sources), stats.stats(reference))

    def test_cli_and_parsing_stay_native_on_large_realistic_logs(self):
        rows = (b'120,4.0,82\n' * 990 + b'50,20.0,88\n' * 10) * 160
        self.log('this-game.csv', b'fps,frametime,gpu\n' + rows)
        self.log('empty.csv', b'no matching header\n')
        stale = self.log('expired.csv', b'fps,frametime\n1,22\n')
        os.utime(stale, (0, 0))
        os.mkfifo(self.folder / 'not-a-log.csv')
        expected = stats.stats(stats.frame_times('fps,frametime,gpu\n' + rows.decode()))
        with patch.object(stats, 'frame_times', side_effect=AssertionError('unexpected fallback')):
            self.assertEqual(stats.frames(0, self.folder), expected)
        self.assertFalse(stale.exists())
        env = dict(os.environ, XDG_STATE_HOME=str(self.folder.parents[1]))
        result = subprocess.run([sys.executable, self.helpers / SOURCE.name, 'frames', '0'], env=env,
                                check=True, capture_output=True, timeout=10)
        self.assertEqual(json.loads(result.stdout), expected)

    def test_noncanonical_log_falls_back_to_same_reader(self):
        values = 'fps,frametime\r1,２\r1,1_0\r' + '1,16\r' * 99
        p = self.log('elsewhere.csv', values.encode())
        self.assertIsNone(stats.native_stats([p]))
        with patch.object(stats, 'NATIVE_MIN_BYTES', 0):
            self.assertEqual(stats.frames(0, self.folder), stats.stats(stats.frame_times(values)))

    def test_ties_and_cross_interpreter_sum_boundary(self):
        path = self.log('ties.csv', b'fps,frametime\n' + b'1,16\n' * 100)
        self.assertEqual(stats.native_stats([path]), {'fps':62, 'low1':62, 'samples':100})
        # Here the 10k-row sequential and compensated means straddle 60.5 FPS.
        values = 'fps,frametime\n' + '1,16.52892561983471\n' * 10000
        path.write_text(values)
        self.assertIsNone(stats.native_stats([path]))
        with patch.object(stats, 'NATIVE_MIN_BYTES', 0):
            self.assertEqual(stats.frames(0, self.folder), stats.stats(stats.frame_times(values)))

    def test_absent_or_failed_binary_and_small_logs(self):
        values = 'fps,frametime\n' + '1,5\n' * 50
        self.log('short.csv', values.encode())
        with patch.object(stats, 'native_stats', side_effect=AssertionError('small log spawned helper')):
            self.assertEqual(stats.frames(0, self.folder), stats.stats(stats.frame_times(values)))
        with patch.object(stats, 'NATIVE_MIN_BYTES', 0), patch.object(stats, 'FRAME_HELPER', self.folder / 'absent'):
            self.assertEqual(stats.frames(0, self.folder), stats.stats(stats.frame_times(values)))
        with patch.object(stats, 'NATIVE_MIN_BYTES', 0), patch.object(stats, 'FRAME_HELPER', Path('/bin/false')):
            self.assertEqual(stats.frames(0, self.folder), stats.stats(stats.frame_times(values)))


if __name__ == '__main__':
    unittest.main()
