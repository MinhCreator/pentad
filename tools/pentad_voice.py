"""One chat dictation. Closing stdin abandons the draft and ends the recording."""
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import time


def available():
    return dict(ok=True, desktop=os.environ.get('XDG_CURRENT_DESKTOP', ''),
                installed=[app for app in ('handy', 'voxtype') if shutil.which(app)])


def command(argv):
    subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=5, check=True)


def handy_toggle():
    # The first invocation can become the resident GUI. It must not inherit the chat pipes.
    app = subprocess.Popen(['handy', '--toggle-transcription'], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        if app.wait(timeout=1):
            raise OSError('Handy failed')
    except subprocess.TimeoutExpired:
        pass


def emit(**event):
    print(json.dumps(event), flush=True)


def record(provider, stream):
    if provider not in ('handy', 'voxtype'):
        raise ValueError('Unknown app')
    with tempfile.TemporaryDirectory(prefix='pentad-voice-') as folder:
        output = Path(folder) / 'draft.txt'
        if provider == 'voxtype':
            command(['voxtype', 'record', 'start', '--output-file', str(output)])
        else:
            handy_toggle()
        finish = False
        try:
            emit(state='recording')
            if select.select([stream], [], [], 300)[0]:
                finish = stream.readline(16).strip() == 'stop'
        finally:
            if provider == 'voxtype':
                command(['voxtype', 'record', 'stop'])
            elif finish:
                handy_toggle()
            else:
                command(['handy', '--cancel'])
        if not finish:
            return
        if provider == 'handy':
            emit(state='done')
            return
        # The daemon writes the result asynchronously. Never read or replace the clipboard.
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if output.is_file() and output.stat().st_size:
                with output.open('rb') as file:
                    data = file.read(16385)
                if len(data) > 16384:
                    raise ValueError('Draft too large')
                emit(state='done', text=data.decode().strip())
                return
            if select.select([stream], [], [], 0.1)[0]:
                return
        raise TimeoutError()


if __name__ == '__main__':
    try:
        record(sys.argv[1], sys.stdin)
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit(1)
