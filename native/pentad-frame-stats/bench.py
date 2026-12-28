#!/usr/bin/env python3
"""Time the same Game Hub CLI in private XDG dirs before/after, verifying the JSON each run.

Usage: python3 bench.py /path/to/old/pentad_game_stats.py /path/to/built/pentad-frame-stats
No display, real game, real state or privileged cache eviction. Linux's DONTNEED is a hint only.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2] / 'tools' / 'pentad_game_stats.py'


def fixture(folder, count):
    folder.mkdir(parents=True)
    files = [folder / f'session_{j}.csv' for j in range(2)]
    for j, path in enumerate(files):
        with path.open('w') as stream:
            stream.write('os,cpu,gpu,ram,kernel,driver,cpuscheduler\nLinux,7800X3D,AMD,32,6.18,Mesa,\n'
                         'fps,frametime,cpu_load,gpu_load,cpu_temp,gpu_temp,elapsed\n')
            x = 918 + j
            for i in range((count + 1 - j) // 2):
                x = (1_664_525 * x + 1_013_904_223) & 0xFFFFFFFF
                frame = 4200 + (x % 12500 if i % 50 else x % 41000)
                stream.write(f'{1000000 // frame},{frame // 1000}.{frame % 1000:03d},40,92,55,78,{i * 10000}\n')
            stream.flush()
            os.fsync(stream.fileno())
    return files


def rss_group(group):
    """Sum RSS only for our isolated subprocess group (shared pages may count twice)."""
    pages = 0
    for entry in os.listdir('/proc'):
        if not entry.isascii() or not entry.isdecimal():
            continue
        try:
            if os.getpgid(int(entry)) == group:
                with open(f'/proc/{entry}/statm') as memory:
                    pages += int(memory.read().split()[1])
        except (OSError, ValueError, IndexError):
            continue  # process exited between samples
    return pages * os.sysconf('SC_PAGE_SIZE')


def run(script, env):
    start = time.perf_counter()
    peak = 0
    with subprocess.Popen([sys.executable, str(script), 'frames', '0'], stdout=subprocess.PIPE, env=env,
                          start_new_session=True) as proc:
        while proc.poll() is None:
            if time.perf_counter() - start > 30:
                os.killpg(proc.pid, signal.SIGKILL)
                raise TimeoutError('Game Hub helper timed out')
            peak = max(peak, rss_group(proc.pid))
            time.sleep(.003)
        duration = time.perf_counter() - start
        output, _ = proc.communicate()
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, script)
    return json.loads(output), duration * 1000, peak / 2**20


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('old', type=Path)
    cli.add_argument('binary', type=Path)
    cli.add_argument('--samples', type=int, default=600000)
    cli.add_argument('--runs', type=int, default=7)
    args = cli.parse_args()
    if args.runs < 1 or args.samples < 1:
        cli.error('runs and samples must be positive')
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        env = dict(os.environ, HOME=temp, XDG_STATE_HOME=str(root / 'state'))
        logs = fixture(root / 'state/pentad/frames', args.samples)
        scripts = {}
        for name, source in [('baseline', args.old), ('candidate', SOURCE)]:
            (root / name).mkdir()
            scripts[name] = root / name / SOURCE.name
            shutil.copyfile(source, scripts[name])
        shutil.copy2(args.binary, root / 'candidate/pentad-frame-stats')
        expected = run(scripts['baseline'], env)[0]
        spec = importlib.util.spec_from_file_location('game_stats', scripts['candidate'])
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        if sum(f.stat().st_size for f in logs) >= helper.NATIVE_MIN_BYTES and helper.native_stats(logs) != expected:
            raise ValueError('native path did not produce the reference result')
        results = {}
        for mode in ('cold_hint', 'warm'):
            rows = {name: [] for name in scripts}
            for i in range(args.runs):
                for name in (list(scripts) if i % 2 == 0 else list(reversed(scripts))):
                    for log in logs:
                        with log.open('rb') as file:
                            if mode == 'cold_hint':
                                os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                            else:
                                while file.read(1 << 20):
                                    pass
                    got, ms, rss = run(scripts[name], env)
                    if got != expected:
                        raise ValueError(f'{name}: {got!r} != {expected!r}')
                    rows[name].append((ms, rss))
            results[mode] = {name: {'median_ms': round(statistics.median(x for x, _ in vals), 2),
                                    'median_peak_tree_mib': round(statistics.median(y for _, y in vals), 2),
                                    'raw': [[round(x, 2), round(y, 2)] for x, y in vals]}
                             for name, vals in rows.items()}
        print(json.dumps(dict(samples=args.samples, csv_bytes=sum(f.stat().st_size for f in logs),
                              runs_per_case=args.runs, summary=expected, results=results), indent=2))


if __name__ == '__main__':
    main()
