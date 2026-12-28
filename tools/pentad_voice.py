"""One chat dictation. Closing stdin abandons the draft and ends the recording."""
import json
import os
import re
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import time

try:
    import tomllib
except ImportError:  # Python < 3.11 may still run the shell; shortcut discovery is optional.
    tomllib = None


APPS = {'handy': 'handy-bin', 'voxtype': 'voxtype-bin'}
TERMINALS = (('xdg-terminal-exec', []), ('kitty', ['--']), ('foot', []),
             ('alacritty', ['-e']), ('ghostty', ['-e']), ('wezterm', ['start', '--']),
             ('konsole', ['-e']), ('gnome-terminal', ['--']), ('kgx', ['--']), ('xterm', ['-e']))


def probe(argv):
    """Help/status only; never start a recorder or install/download anything."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors='replace', timeout=2, check=True)
        return done.stdout[:32768]
    except (OSError, subprocess.SubprocessError):
        return ''


def terminal():
    for name, args in TERMINALS:
        path = shutil.which(name)
        if path:
            return [path, *args]
    return []


def aur():
    if not shutil.which('pacman'):
        return ''
    return next((path for name in ('paru', 'yay') if (path := shutil.which(name))), '')


def read_settings(path, decode):
    try:
        if not path.is_file():
            return {}
        with path.open('rb') as handle:
            data = handle.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            return {}
        value = decode(data.decode('utf-8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def short_binding(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_+ -]{1,80}', value) else ''


def shortcut(app):
    # Report only the explicit hotkey, never the rest of the provider config (which may contain secrets).
    if app == 'handy':
        base = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
        value = read_settings(base / 'com.pais.handy/settings_store.json', json.loads)
        settings = value.get('settings', value)
        bindings = settings.get('bindings', {}) if isinstance(settings, dict) else {}
        entry = bindings.get('transcribe', {}) if isinstance(bindings, dict) else {}
        return dict(binding=short_binding(entry.get('current_binding')) if isinstance(entry, dict) else '',
                    bindingSource='provider')
    if tomllib is None:
        return {}
    base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    value = read_settings(base / 'voxtype/config.toml', tomllib.loads)
    hotkey = value.get('hotkey', {})
    if not isinstance(hotkey, dict):
        return {}
    if hotkey.get('enabled') is False:
        return dict(binding='', bindingSource='compositor')
    key = short_binding(hotkey.get('key')) if hotkey.get('enabled') is True else ''
    modifiers = hotkey.get('modifiers', [])
    if not key or not isinstance(modifiers, list) or len(modifiers) > 8:
        return {}
    parts = [short_binding(modifier) for modifier in modifiers]
    if not all(parts):
        return {}
    return dict(binding=short_binding(' + '.join([*parts, key])), bindingSource='provider')


def voice_status(app):
    if app == 'handy':
        help_text = probe(['handy', '--help'])
        return dict(state='available' if all(flag in help_text for flag in
                                             ('--toggle-transcription', '--cancel')) else 'unsupported',
                    **shortcut(app))
    supports_draft = '--output-file' in probe(['voxtype', 'record', 'start', '--help'])
    supports_setup = 'configure' in probe(['voxtype', '--help'])
    service = probe(['systemctl', '--user', 'show', '-p', 'LoadState', '--value', 'voxtype.service']).strip() == 'loaded'
    try:
        status = json.loads(probe(['voxtype', 'status', '--format', 'json']))
        state = status.get('alt', status.get('state', '')) if isinstance(status, dict) else ''
    except ValueError:
        state = ''
    # An idle status file alone may be stale. Require a live process/service as well.
    active = service and probe(['systemctl', '--user', 'is-active', 'voxtype.service']).strip() == 'active'
    if not active:
        active = bool(probe(['pgrep', '-u', str(os.getuid()), '-x', 'voxtype']).strip())
    if not supports_draft:
        code = 'unsupported'
    elif active and state == 'idle':
        code = 'available'
    elif active and state in ('recording', 'transcribing', 'loading', 'processing'):
        code = 'busy'
    elif active:
        code = 'unknown'
    else:
        code = 'daemon-stopped'
    return dict(state=code, service=service, configure=supports_setup, **shortcut(app))


def available():
    installed = [app for app in APPS if shutil.which(app)]
    return dict(ok=True, desktop=os.environ.get('XDG_CURRENT_DESKTOP', ''),
                installed=installed, providers={app: voice_status(app) for app in installed},
                canInstall=bool(aur() and terminal()), canTerminal=bool(terminal()))


def action(request):
    """Explicit, allowlisted setup actions. The terminal keeps package/model prompts visible."""
    provider, operation = request.get('provider'), request.get('action')
    if not isinstance(provider, str) or provider not in APPS:
        return dict(ok=False, reason='invalid-request')
    binary = shutil.which(provider)
    term = terminal()
    argv = None
    if operation == 'install' and not binary and term and aur():
        # AUR helper performs the transaction in the user's terminal with its normal review/prompts.
        # The full Arch transaction is disclosed and separately confirmed, even if an AUR
        # helper was configured to skip its own confirmation prompts.
        prompt = 'printf "Install %s and update the Arch system? [y/N] " "$2"; read -r answer; case "$answer" in y|Y|yes|YES) exec "$1" -Syu --confirm "$2";; esac'
        argv = [*term, 'bash', '-c', prompt, 'pentad-voice-install', aur(), APPS[provider]]
    elif operation == 'configure' and binary:
        if provider == 'handy':
            argv = [binary]
        elif term and 'configure' in probe([binary, '--help']):
            argv = [*term, binary, 'configure']
    elif operation == 'start-service' and provider == 'voxtype' and binary:
        status = voice_status(provider)
        if status['service'] and status['state'] == 'daemon-stopped':
            command(['systemctl', '--user', 'start', 'voxtype.service'])
            return dict(ok=True, launched=False)
    if not argv:
        return dict(ok=False, reason='unavailable')
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return dict(ok=True, launched=True)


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
    if voice_status(provider)['state'] != 'available':
        raise OSError('Dictation provider is not available')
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
