"""Experimental launch mechanisms. No direct-launch fallback, host changes, or installs."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time
import tempfile

# Wrappers are opaque: they may launch through a pre-existing host process, broker or terminal.
WRAPPERS = frozenset({
    'flatpak', 'snap', 'sh', 'bash', 'dash', 'zsh', 'fish', 'env', 'gtk-launch', 'xdg-open',
    'gio', 'dbus-launch', 'dbus-run-session', 'systemd-run', 'steam', 'wine', 'wine64',
    'bwrap', 'firejail', 'sudo', 'pkexec', 'appimage-run', 'python', 'python3', 'node', 'electron',
})
VM_URI = 'qemu:///session'


def fixed_binary(name):
    """Only normal system executables for the privileged-boundary-adjacent helpers."""
    for folder in ('/usr/bin', '/bin'):
        candidate = Path(folder, name)
        try:
            s = candidate.stat()
            if stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022 and os.access(candidate, os.X_OK):
                return str(candidate)
        except OSError:
            pass
    return None


def native_command(argv, cwd):
    """Resolve a direct native executable; explicit profiles never launch opaque brokers."""
    if not argv or not isinstance(argv, list) or len(argv) > 256 or not all(
        isinstance(s, str) and '\x00' not in s and len(s) <= 8192 for s in argv
    ) or not argv[0] or argv[0].startswith('-'):
        raise ValueError('unsupported')
    executable = shutil.which(argv[0])
    if not executable:
        raise ValueError('unsupported')
    exe = Path(executable).resolve()
    name = exe.name.lower()
    if name in WRAPPERS or Path(argv[0]).name.lower() in WRAPPERS or name.endswith('.appimage'):
        raise ValueError('unsupported')
    if cwd and (not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).is_dir()):
        raise ValueError('unsupported')
    return [str(exe), *argv[1:]]


def process_state(app, argv, proc='/proc'):
    """Conservative direct process check. Unreadable same-user live processes block launch."""
    names = {Path(argv[0]).name.casefold(), app.removesuffix('.desktop').casefold()}
    if '.' in app.removesuffix('.desktop'):
        names.add(app.removesuffix('.desktop').rsplit('.', 1)[-1].casefold())
    exec_path = Path(argv[0]).resolve()
    try:
        children = list(Path(proc).iterdir())
    except OSError:
        return 'process-list-unavailable'
    if not any(p.name.isdecimal() for p in children):
        return 'process-list-unavailable'
    uid = os.getuid()
    for process in children:
        if not process.name.isdecimal() or int(process.name) == os.getpid():
            continue
        try:
            if process.stat().st_uid != uid:
                continue
            with (process / 'cmdline').open('rb') as fd:
                cmd = fd.read(128 * 1024).split(b'\0')
            if not cmd[0]:  # kernel thread or zombie
                continue
            first = Path(os.fsdecode(cmd[0])).name.casefold()
            comm = (process / 'comm').read_text(errors='replace').strip().casefold()
            if first in names or comm in names or comm in {name[:15] for name in names}:
                return 'app-running'
            try:
                if Path(os.readlink(process / 'exe')).resolve() == exec_path:
                    return 'app-running'
            except FileNotFoundError:
                continue
        except FileNotFoundError:
            continue  # process exited during scan
        except (OSError, ValueError):
            return 'process-list-unavailable'
    return ''


def tunnel_environment(env):
    # No D-Bus or X11 delegation. Still not a filesystem sandbox: an application may use
    # a shared local socket or delegate through a host service on its own.
    env = dict(env)
    for key in ('DISPLAY', 'WAYLAND_SOCKET', 'DBUS_STARTER_ADDRESS', 'DBUS_STARTER_BUS_TYPE',
                'PULSE_SERVER', 'SSH_AUTH_SOCK'):
        env.pop(key, None)
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'DBUS_SYSTEM_BUS_ADDRESS'):
        env[key] = 'unix:path=/dev/null'
    env['GIO_USE_VFS'] = 'local'
    return env


def wayland_socket(env):
    runtime = env.get('XDG_RUNTIME_DIR', '')
    name = env.get('WAYLAND_DISPLAY', '')
    if not runtime or not Path(runtime).is_absolute() or not re.fullmatch(r'wayland[-\w.]{0,80}', name):
        return None
    if name in ('.', '..'):
        return None
    path = Path(runtime) / name
    try:
        info = path.lstat()
        if info.st_uid == os.getuid() and stat.S_ISSOCK(info.st_mode):
            return str(path)
    except OSError:
        pass
    return None


def sandbox_ready(env):
    return bool(fixed_binary('bwrap') and wayland_socket(env) and os.getuid())


# The wrapper runs only inside the new sandbox after bubblewrap has finished setup.
# A one-file acknowledgement avoids trusting bwrap's early namespace info (it can
# be emitted even if a later mount or network setup fails).
SANDBOX_START = r"""
import json, os, subprocess, sys
from pathlib import Path
host = json.loads(sys.argv[1])
if os.getuid() != host.pop('uid') or any(os.readlink('/proc/self/ns/' + name) == previous
                                       for name, previous in host.items()):
    sys.exit(1)
interfaces = [line.partition(':')[0].strip() for line in Path('/proc/net/dev').read_text().splitlines()[2:]]
if any(name != 'lo' for name in interfaces):
    sys.exit(1)
child = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
Path('/run/pentad/started').write_text('started')
sys.exit(child.wait())
"""


def sandbox_command(argv, env, ack_path):
    # A new user, PID, IPC, mount, UTS and IP network namespace. The sandbox gets only
    # system runtime files, an empty temporary HOME and a single Wayland socket.
    # No host D-Bus, X11, /run, /home, devices or writable host data are exposed,
    # except the new private one-file acknowledgement created for this invocation.
    bwrap = fixed_binary('bwrap')
    socket = wayland_socket(env)
    if not bwrap or not socket or not os.getuid():
        raise ValueError('sandbox-unavailable')
    if not Path(argv[0]).is_relative_to('/usr') and not Path(argv[0]).is_relative_to('/opt'):
        raise ValueError('unsupported')
    runtime = '/run/pentad'
    home = '/home/pentad'
    cmd = [bwrap, '--unshare-user', '--unshare-pid', '--unshare-net', '--unshare-ipc',
           '--unshare-uts', '--disable-userns', '--cap-drop', 'ALL', '--new-session',
           '--clearenv', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
           '--tmpfs', '/run', '--dir', runtime, '--chmod', '0700', runtime,
           '--tmpfs', '/home', '--dir', home, '--chmod', '0700', home]
    for folder in ('/usr', '/bin', '/lib', '/lib64', '/sbin', '/opt'):
        cmd.extend(['--ro-bind-try', folder, folder])
    for folder in ('/etc/fonts', '/etc/ld.so.cache', '/etc/ld.so.conf', '/etc/ld.so.conf.d',
                   '/etc/localtime', '/etc/locale.alias', '/etc/machine-id', '/etc/passwd', '/etc/group'):
        cmd.extend(['--ro-bind-try', folder, folder])
    cmd.extend(['--ro-bind', socket, f'{runtime}/wayland-0', '--bind', ack_path, f'{runtime}/started'])
    variables = {'HOME': home, 'PATH': '/usr/bin:/bin', 'XDG_RUNTIME_DIR': runtime,
                 'WAYLAND_DISPLAY': 'wayland-0', 'XDG_SESSION_TYPE': 'wayland',
                 'QT_QPA_PLATFORM': 'wayland', 'GDK_BACKEND': 'wayland',
                 'GIO_USE_VFS': 'local', 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/dev/null',
                 'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=/dev/null', 'LANG': env.get('LANG', 'C.UTF-8')}
    for key, value in variables.items():
        cmd.extend(['--setenv', key, value])
    namespaces = {name: os.readlink('/proc/self/ns/' + name) for name in ('net', 'pid', 'ipc', 'mnt', 'user')}
    namespaces['uid'] = os.getuid()
    return [*cmd, '--chdir', home, '--', '/usr/bin/python3', '-I', '-c', SANDBOX_START,
            json.dumps(namespaces), *argv]


def stop(child):
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=1)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=1)


def launch_sandbox(argv, env):
    child = None
    with tempfile.TemporaryDirectory(prefix='pentad-sandbox-', dir='/tmp') as tmp:
        ack = Path(tmp, 'started')
        ack.touch(mode=0o600)
        try:
            cmd = sandbox_command(argv, env, str(ack))
            child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True,
                                     env={'PATH': '/usr/bin:/bin'})
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if ack.read_bytes() == b'started':
                    status = child.poll()
                    return status is None or status == 0
                if child.poll() is not None:
                    return False
                time.sleep(.025)
            stop(child)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            if child is not None:
                stop(child)
        return False


def vm_ready():
    return bool(fixed_binary('virsh') and fixed_binary('virt-viewer'))


def vm_env():
    return {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': os.path.expanduser('~'),
            'XDG_RUNTIME_DIR': os.environ.get('XDG_RUNTIME_DIR', '')}


def running_vms():
    virsh = fixed_binary('virsh')
    if not virsh or not fixed_binary('virt-viewer'):
        return None
    try:
        # One bounded local read, independent of how many profiles the user creates.
        result = subprocess.run([virsh, '--connect', VM_URI, 'list', '--state-running', '--name'],
                                capture_output=True, text=True, timeout=3, check=True, env=vm_env())
        return {name.strip() for name in result.stdout.splitlines() if name.strip()}
    except (OSError, subprocess.SubprocessError):
        return None


def vm_state(domain):
    virsh = fixed_binary('virsh')
    if not virsh or not fixed_binary('virt-viewer'):
        return 'vm-unavailable'
    # Never start, reconfigure or stop a guest. Read only the explicitly named local session VM.
    try:
        result = subprocess.run([virsh, '--connect', VM_URI, 'domstate', '--domain', domain],
                                capture_output=True, text=True, timeout=3, check=True, env=vm_env())
        return '' if result.stdout.strip() == 'running' else 'vm-not-running'
    except (OSError, subprocess.SubprocessError):
        return 'vm-unavailable'

def launch_vm(domain, spawn):
    reason = vm_state(domain)
    if reason:
        return {'ok': False, 'reason': reason}
    try:
        viewer = fixed_binary('virt-viewer')
        if not viewer:
            return {'ok': False, 'reason': 'vm-unavailable'}
        child = spawn([viewer, '--connect', VM_URI, '--', domain], None, os.environ.copy())
        time.sleep(.15)
        code = child.poll()
        return {'ok': code is None or code == 0, 'reason': 'vm'}
    except OSError:
        return {'ok': False, 'reason': 'vm'}


# Explicit native package variants only. Never invoke distro wrappers which may
# append flags from the ordinary browser profile or managed shell configuration.
BROWSERS = {
    'firefox.desktop': ('firefox', ('firefox',), ('/usr/lib/firefox/firefox', '/usr/lib64/firefox/firefox')),
    'org.mozilla.firefox.desktop': ('firefox', ('firefox',), ('/usr/lib/firefox/firefox', '/usr/lib64/firefox/firefox')),
    'chromium.desktop': ('chromium', ('chromium',), ('/usr/lib/chromium/chromium', '/usr/lib64/chromium/chromium')),
    'chromium-browser.desktop': ('chromium', ('chromium-browser', 'chromium'),
                                 ('/usr/lib/chromium-browser/chromium-browser', '/usr/lib/chromium/chromium')),
    'google-chrome.desktop': ('chromium', ('google-chrome', 'google-chrome-stable'), ('/opt/google/chrome/chrome',)),
    'google-chrome-stable.desktop': ('chromium', ('google-chrome', 'google-chrome-stable'), ('/opt/google/chrome/chrome',)),
}


def trusted_program(path, *, elf=False):
    """Check installed package ownership; for the actual browser require ELF, not a script."""
    try:
        candidate = Path(path).resolve(strict=True)
        for part in (candidate, *candidate.parents):
            st = part.stat()
            if st.st_uid != 0 or st.st_mode & 0o022:
                return None
        if not stat.S_ISREG(candidate.stat().st_mode) or not os.access(candidate, os.X_OK):
            return None
        if elf:
            with candidate.open('rb') as fd:
                if fd.read(4) != b'\x7fELF':
                    return None
        return str(candidate)
    except OSError:
        return None


def unmanaged_browser(family, executable):
    """Do not attempt a fresh profile when system browser policy could override it."""
    if family == 'firefox':
        policy = (Path('/etc/firefox/policies/policies.json'),
                  Path(executable).parent / 'distribution/policies.json')
    else:
        policy = tuple(Path(root, branch) for root in
                       ('/etc/chromium/policies', '/etc/chromium-browser/policies', '/etc/opt/chrome/policies')
                       for branch in ('managed', 'recommended'))
    try:
        for path in policy:
            # Missing policies are normal. Any nonempty administrator-managed policy
            # directory or explicit Firefox policy file is unsupported in this mode.
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(info.st_mode) or any(path.iterdir()):
                return False
    except OSError:
        return False
    return True


def browser_support():
    """Only advertise names/paths which currently resolve to trusted installed native packages."""
    available = {}
    for app, (family, names, binary_paths) in BROWSERS.items():
        binary = next((p for path in binary_paths if (p := trusted_program(path, elf=True))), None)
        if not binary or not unmanaged_browser(family, binary):
            continue
        commands = {binary}
        for name in names:
            launcher = trusted_program('/usr/bin/' + name)
            if launcher:
                commands.add('/usr/bin/' + name)
                found = shutil.which(name)
                if found and trusted_program(found) == launcher:
                    commands.add(name)
        available[app] = {'family': family, 'binary': binary, 'commands': sorted(commands)}
    return available


def browser_for(app, argv, cwd):
    # The Spotlight result opens a blank browser, not a URL, downloaded file,
    # custom profile, debug flag, extension, or desktop action.
    if not isinstance(argv, list) or not argv or argv[1:] not in ([], ['%u'], ['%U']):
        return None
    if cwd and (not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).is_dir()):
        return None
    support = browser_support().get(app)
    if not support or argv[0] not in support['commands']:
        return None
    return support


def browser_instance(browser, env):
    """Allocate a private fresh profile; lifetime is OS temporary-file cleanup.

    Do not remove browser state on return from a launcher or process exit: some
    browser descendants can survive, and deleting their live profile is unsafe.
    Its temporary data may remain until the system cleans /tmp.
    """
    base = Path(tempfile.mkdtemp(prefix='pentad-browser-', dir='/tmp'))
    folders = {name: base / name for name in ('home', 'profile', 'config', 'cache', 'data', 'state')}
    try:
        for folder in folders.values():
            folder.mkdir(mode=0o700)
    except OSError:
        # Only the empty directory tree created by this invocation is eligible.
        for folder in folders.values():
            try:
                folder.rmdir()
            except OSError:
                pass
        try:
            base.rmdir()
        except OSError:
            pass
        raise
    clean = dict(env)
    for key in list(clean):
        if (key.startswith(('MOZ_', 'CHROME_', 'CHROMIUM_', 'XRE_')) or
                key in ('LD_PRELOAD', 'LD_LIBRARY_PATH', 'GTK_MODULES', 'QT_PLUGIN_PATH')):
            clean.pop(key, None)
    clean.update(HOME=str(folders['home']), XDG_CONFIG_HOME=str(folders['config']),
                 XDG_CACHE_HOME=str(folders['cache']), XDG_DATA_HOME=str(folders['data']),
                 XDG_STATE_HOME=str(folders['state']), XDG_SESSION_TYPE='wayland',
                 XDG_CONFIG_DIRS='/etc/xdg', XDG_DATA_DIRS='/usr/local/share:/usr/share')
    profile = str(folders['profile'])
    binary = browser['binary']
    if browser['family'] == 'firefox':
        # Recent Firefox removed -no-remote in favor of the existing -new-instance
        # flag. A different explicit profile scopes its remoting service separately.
        clean['MOZ_ENABLE_WAYLAND'] = '1'
        argv = [binary, '-new-instance', '-profile', profile, 'about:blank']
    else:
        clean['CHROME_USER_DATA_DIR'] = profile
        clean['CHROME_CONFIG_HOME'] = str(folders['config'])
        argv = [binary, '--user-data-dir=' + profile, '--ozone-platform=wayland',
                '--no-first-run', '--no-default-browser-check', 'about:blank']
    return argv, str(folders['home']), clean
