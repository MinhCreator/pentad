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


INSTALL_TIMEOUT = 900
TERMINAL_START_TIMEOUT = 8
APPS = {'handy': 'handy-bin', 'voxtype': 'voxtype-bin'}
UPSTREAMS = {'handy': ('github.com/cjpais/handy', 'handy.computer'),
             'voxtype': ('github.com/peteonrails/voxtype', 'voxtype.io')}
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


def repo_package(provider):
    """Use only configured, locally known repositories; do not sync package DBs on a status read."""
    pacman = shutil.which('pacman')
    if not pacman:
        return ''
    for package in (provider, APPS[provider]):
        try:
            done = subprocess.run([pacman, '-Si', '--', package], stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=2,
                                  env=dict(os.environ, LC_ALL='C'))
        except (OSError, subprocess.SubprocessError):
            continue
        # A dependency/provider match is not proof the exact package is offered.
        fields = dict((parts[0].strip(), parts[1].strip()) for line in done.stdout.splitlines()
                      if len(parts := line.split(':', 1)) == 2 and parts[0].strip() in ('Name', 'URL'))
        url = fields.get('URL', '').lower().removeprefix('https://').removeprefix('http://').rstrip('/').removesuffix('.git')
        # Same-name packages can be unrelated; verify the declared upstream too.
        if done.returncode == 0 and fields.get('Name') == package and url in UPSTREAMS[provider]:
            return package
    return ''


def install_option(provider):
    """Per-provider, read-only capability. The AUR branch reports a known package
    target, not a claim that an online helper already downloaded it."""
    if shutil.which(provider):
        return dict(method='', reason='installed')
    if not shutil.which('pacman'):
        return dict(method='', reason='unsupported-system')
    package = repo_package(provider)
    if package:
        if shutil.which('pkexec'):
            return dict(method='repo', package=package)
        if terminal() and (shutil.which('sudo') or os.geteuid() == 0):
            return dict(method='terminal', package=package)
        return dict(method='', reason='no-package-auth')
    if not aur():
        return dict(method='', reason='no-aur-helper')
    if not terminal():
        return dict(method='', reason='no-terminal')
    return dict(method='aur', package=APPS[provider])


def available():
    installed = [app for app in APPS if shutil.which(app)]
    options = {app: install_option(app) for app in APPS}
    return dict(ok=True, desktop=os.environ.get('XDG_CURRENT_DESKTOP', ''),
                installed=installed, providers={app: voice_status(app) for app in installed},
                install=options, canInstall=any(opt['method'] for opt in options.values()),
                canTerminal=bool(terminal()))


# Fixed wrapper; every executable, package and private receipt directory is a
# separate argument. The receipt comes from the actual terminal child (not its
# launcher, which may detach) and is written before the optional close prompt.
TERMINAL_INSTALL = r'''receipt="$1"; package="$2"; shift 2
finish() { printf '%s\n' "$1" > "$receipt/result"; }
trap 'finish "$?"' EXIT
trap 'exit 130' HUP INT TERM
printf 'started\n' > "$receipt/started" || exit 1
printf 'Install %s and update the Arch system? [y/N] ' "$package"
read -r answer || exit 130
case "$answer" in y|Y|yes|YES) : ;; *) exit 130 ;; esac
"$@"
status=$?
finish "$status"
trap - EXIT
printf '\nPress Enter to close this window. '
read -r _
exit "$status"
'''


def install_in_terminal(provider, option):
    term = terminal()
    if not term:
        return dict(ok=False, reason='no-terminal')
    package = option['package']
    if option['method'] == 'aur':
        helper = aur()
        if not helper:
            return dict(ok=False, reason='no-aur-helper')
        inner = [helper]
    else:
        pacman = shutil.which('pacman')
        sudo = shutil.which('sudo') if os.geteuid() else None
        if not pacman or (os.geteuid() and not sudo):
            return dict(ok=False, reason='no-package-auth')
        inner = [*([sudo] if sudo else []), pacman]
    # Explicit AUR qualification prevents a helper from silently preferring an
    # unrelated same-name repository package or virtual provider.
    target = 'aur/' + package if option['method'] == 'aur' else package
    inner += ['-Syu', '--needed', '--confirm', '--', target]
    with tempfile.TemporaryDirectory(prefix='pentad-voice-install-') as name:
        directory = Path(name)
        proc = subprocess.Popen([*term, 'bash', '-c', TERMINAL_INSTALL,
                                 'pentad-voice-install', name, package, *inner],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        start_deadline = time.monotonic() + TERMINAL_START_TIMEOUT
        deadline = time.monotonic() + INSTALL_TIMEOUT
        while time.monotonic() < deadline:
            result = directory / 'result'
            if result.is_file():
                try:
                    code = result.read_text().strip()
                    if code == '130':
                        return dict(ok=False, reason='cancelled')
                    if code.isdigit():
                        if code != '0':
                            return dict(ok=False, reason='install-failed')
                        return verify_install(provider)
                except OSError:
                    pass
            if not (directory / 'started').is_file() and time.monotonic() >= start_deadline:
                return dict(ok=False, reason='no-terminal')
            # Reap a launcher that has detached; it is not the package transaction.
            proc.poll()
            time.sleep(.15)
    return dict(ok=False, reason='install-timeout')


def verify_install(provider):
    # Successful package-manager exit is not enough: this integration requires
    # the actual runnable provider binary (not an unrelated desktop entry).
    return dict(ok=True, installed=True) if shutil.which(provider) else dict(ok=False, reason='install-not-detected')


def install_provider(provider):
    option = install_option(provider)  # Recompute; discovery/UI is not trusted authorization.
    if not option['method']:
        return dict(ok=False, reason=option['reason'])
    if option['method'] == 'repo':
        from pentad_widgets import install_packages, WidgetError
        try:
            reply = install_packages({'packages': [option['package']]})
        except WidgetError as error:
            return dict(ok=False, reason=error.reason)
        return verify_install(provider) if reply.get('ok') else dict(ok=False, reason='install-failed')
    return install_in_terminal(provider, option)


def action(request):
    """Explicit, allowlisted setup actions. The terminal keeps package/model prompts visible."""
    provider, operation = request.get('provider'), request.get('action')
    if not isinstance(provider, str) or provider not in APPS:
        return dict(ok=False, reason='invalid-request')
    binary = shutil.which(provider)
    term = terminal()
    argv = None
    if operation == 'install' and not binary:
        return install_provider(provider)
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
