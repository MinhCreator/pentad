"""Private per-desktop-entry rules. Re-read the store at launch, even after an external edit."""
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from pentad_files import read_document, write_document

TAILSCALE_LAUNCHER = '/usr/local/libexec/pentad-tailscale-launch'


def tailscale_ready():
    return bool(shutil.which('sudo') and os.access(TAILSCALE_LAUNCHER, os.X_OK)
                and Path('/run/netns/pentad-tailscale').exists()
                and Path('/run/pentad-tailscale/tailscaled.sock').is_socket())



def validate(app, rule):
    if not re.fullmatch(r'[^/\x00-\x1f]+\.desktop', app):
        raise ValueError
    target = rule['target']
    if not target or target != target.strip() or any(ord(c) < 32 for c in target):
        raise ValueError
    if rule['kind'] == 'wireguard':
        if not Path(target).is_absolute() or not target.endswith('.conf'):
            raise ValueError
    elif rule['kind'] == 'proxy':
        url = urlsplit(target)
        if (url.scheme not in ('http', 'socks5', 'socks5h') or not url.hostname or not url.port
                or url.username is not None or url.path or url.fragment or url.query
                or any(c.isspace() or c in '\\?#' for c in target)):
            raise ValueError
    elif rule['kind'] == 'tailscale':
        if not re.fullmatch(r'[0-9a-fA-F:.]+', target):
            raise ValueError
        ipaddress.ip_address(target)
    else:
        raise ValueError


def spawn(argv, cwd, env):
    return subprocess.Popen(argv, cwd=cwd or None, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def isolated(target, argv, cwd, env):
    if not (Path(target).is_file() and Path('/run/vopono.sock').is_socket()
            and shutil.which('vopono') and shutil.which('ip')):
        return False
    # vopono takes one command string. Only a generated path goes there. Desktop file
    # arguments travel as JSON in a private directory and never through a shell.
    with tempfile.TemporaryDirectory(prefix='pentad-wg-', dir='/tmp') as tmp:
        base = Path(tmp)
        (base / 'run.py').symlink_to(Path(__file__).with_name('pentad_tunnel.py').resolve())
        (base / 'request').write_text(json.dumps(dict(argv=argv, cwd=cwd, uid=os.getuid(),
                                                     namespace=os.readlink('/proc/self/ns/net'))))
        child = spawn(['vopono', 'exec', '--custom', target, '--protocol', 'wireguard',
                       f'python3 -I {base}/run.py'], None, env)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if (base / 'started').exists():
                return True
            if child.poll() is not None:
                return False
            time.sleep(.05)
        child.terminate()
        try:
            child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        return False


def launch(req, rules):
    app = req['app']
    if app not in rules:
        return {'ok': True, 'standard': True}
    argv = req.get('argv')
    if not argv or not isinstance(argv, list) or not all(isinstance(s, str) for s in argv) or req.get('terminal'):
        return {'ok': False, 'reason': 'unsupported'}
    rule = rules[app]
    target = rule['target']
    env = os.environ.copy()
    for key in list(env):
        if key.lower() in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy', 'ftp_proxy'):
            del env[key]
    cwd = req.get('cwd')
    if rule['kind'] == 'wireguard':
        return {'ok': isolated(target, argv, cwd, env), 'reason': 'tunnel'}
    if rule['kind'] == 'tailscale':
        if not tailscale_ready():
            return {'ok': False, 'reason': 'tailscale-profile'}
        try:
            result = subprocess.run(['sudo', '-n', '--', TAILSCALE_LAUNCHER], text=True,
                                    input=json.dumps(dict(target=target, argv=argv, cwd=cwd, env=env)),
                                    capture_output=True, timeout=15, check=True)
            if result.stdout.strip() == 'started':
                return {'ok': True}
            if result.stdout.strip() == 'exit-node':
                return {'ok': False, 'reason': 'tailscale-exit-node'}
        except (OSError, subprocess.SubprocessError):
            pass
        return {'ok': False, 'reason': 'tailscale-profile'}
    for key in ('http_proxy', 'https_proxy', 'all_proxy'):
        env[key] = env[key.upper()] = target
    spawn(argv, cwd, env)
    return {'ok': True}


def handle(req):
    root = req['root']
    record = read_document(root, 'app-routes')
    doc = json.loads(record['text']) if 'text' in record else {'version': 1, 'tray': False, 'rules': {}}
    if doc['version'] != 1 or not isinstance(doc['tray'], bool):
        raise ValueError
    rules = doc['rules']
    for app, rule in rules.items():
        validate(app, rule)
    op = req['operation']
    if op == 'launch':
        return launch(req, rules)
    if op == 'save':
        if 'tray' in req:
            if not isinstance(req['tray'], bool):
                raise ValueError
            doc['tray'] = req['tray']
        elif req.get('rule') is None:
            rules.pop(req['app'], None)
        else:
            validate(req['app'], req['rule'])
            rules[req['app']] = req['rule']
        record = write_document(root, 'app-routes', json.dumps(doc, indent=2) + '\n', req['revision'])
    elif op != 'read':
        raise ValueError
    return dict(ok=True, revision=record['revision'], rules=rules, tray=doc['tray'],
                tailscaleReady=tailscale_ready(),
                vpnReady=bool(shutil.which('vopono') and shutil.which('ip') and Path('/run/vopono.sock').is_socket()))


if __name__ == '__main__':
    try:
        print(json.dumps(handle(json.load(sys.stdin))))
    except Exception:
        print('{"ok":false,"reason":"route"}')
