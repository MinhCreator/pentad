#!/usr/bin/python3 -I
"""Root-installed entry point. Desktop commands and their environment are read after dropping privileges."""

import ctypes
import ipaddress
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys


NAMESPACE = 'pentad-tailscale'
SOCKET = '/run/pentad-tailscale/tailscaled.sock'
ROOT_ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'}


def command_json(*argv, env=ROOT_ENV):
    return json.loads(subprocess.check_output(argv, env=env, stdin=subprocess.DEVNULL, timeout=2))


def guard_active():
    entries = command_json('nft', '-j', '-n', 'list', 'chain', 'inet', 'pentad_app', 'output')['nftables']
    chain, = (entry['chain'] for entry in entries if 'chain' in entry)
    if (chain.get('type'), chain.get('hook'), chain.get('policy')) != ('filter', 'output', 'drop'):
        return False
    rules = [entry['rule']['expr'] for entry in entries if 'rule' in entry]
    expected = [
        ({'meta': {'key': 'oifname'}}, 'lo', 'accept'),
        ({'meta': {'key': 'skuid'}}, 0, 'accept'),
        ({'payload': {'protocol': 'ip', 'field': 'daddr'}}, {'prefix': {'addr': '100.64.0.0', 'len': 10}}, 'drop'),
        ({'payload': {'protocol': 'ip6', 'field': 'daddr'}}, {'prefix': {'addr': 'fd7a:115c:a1e0::', 'len': 48}}, 'drop'),
        ({'meta': {'key': 'oifname'}}, 'tailscale0', 'accept'),
    ]
    return rules == [[{'match': {'left': left, 'op': '==', 'right': right}}, {verdict: None}]
                     for left, right, verdict in expected]


def exit_ips():
    status = command_json('tailscale', f'--socket={SOCKET}', 'status', '--json')
    node = status.get('ExitNodeStatus') or {}
    if status.get('BackendState') != 'Running' or node.get('Online') is not True:
        return set()
    return {ipaddress.ip_interface(prefix).ip for prefix in node.get('TailscaleIPs') or []}


def isolate_resolver():
    # ip netns exec bind-mounts the profile's resolver files in a private mount namespace.
    for name in ('resolv.conf', 'nsswitch.conf'):
        if not os.path.samefile(f'/etc/{name}', f'/etc/netns/{NAMESPACE}/{name}'):
            raise ValueError('missing namespace resolver')
    hosts = [line.partition('#')[0].split() for line in Path('/etc/nsswitch.conf').read_text().splitlines()]
    if [line for line in hosts if line and line[0] == 'hosts:'] != [['hosts:', 'files', 'dns']]:
        raise ValueError('invalid namespace resolver')
    for socket in ('/run/nscd/socket', '/var/run/nscd/socket', '/run/systemd/resolve/io.systemd.Resolve', SOCKET):
        if Path(socket).is_socket():
            subprocess.run(['mount', '--bind', '/dev/null', socket], env=ROOT_ENV,
                           stdin=subprocess.DEVNULL, check=True, timeout=2)


def drop_privileges(uid, gid):
    # Prevent exec from gaining privileges via setuid or file capabilities.
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), 'PR_SET_NO_NEW_PRIVS')
    os.initgroups(pwd.getpwuid(uid).pw_name, gid)
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid):
        raise ValueError('failed to drop privileges')


def start_application(request):
    env = request['env']
    for key in ('DISPLAY', 'WAYLAND_SOCKET', 'DBUS_STARTER_ADDRESS', 'DBUS_STARTER_BUS_TYPE',
                'PULSE_SERVER', 'SSH_AUTH_SOCK'):
        env.pop(key, None)
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'DBUS_SYSTEM_BUS_ADDRESS'):
        env[key] = 'unix:path=/dev/null'
    env['GIO_USE_VFS'] = 'local'
    subprocess.Popen(request['argv'], cwd=request['cwd'] or None, env=env, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def main(args):
    if os.getuid() != 0 or os.geteuid() != 0:
        raise ValueError('requires the root-installed entry point')
    if not args:
        uid, gid = (int(os.environ[name]) for name in ('SUDO_UID', 'SUDO_GID'))
        parent_ns = os.readlink('/proc/self/ns/net')
        # No user-supplied command, environment, working directory or config path reaches ip.
        os.execvpe('ip', ['ip', 'netns', 'exec', NAMESPACE, sys.executable, '-I',
                          str(Path(__file__).resolve()), str(uid), str(gid), parent_ns], ROOT_ENV)
    uid, gid = map(int, args[:2])
    if (uid <= 0 or gid <= 0 or os.readlink('/proc/self/ns/net') == args[2]
            or not os.path.samefile('/proc/self/ns/net', f'/run/netns/{NAMESPACE}') or not guard_active()):
        raise ValueError('missing isolated network or output filter')
    addresses = exit_ips()
    if not addresses:
        return 'exit-node'
    isolate_resolver()
    drop_privileges(uid, gid)
    request = json.loads(sys.stdin.buffer.read(512 * 1024 + 1))
    if ipaddress.ip_address(request['target']) not in addresses:
        return 'exit-node'
    try:
        routes = command_json('ip', '-j', 'route', 'get', '192.0.2.1')
    except subprocess.CalledProcessError:
        return 'exit-node'
    if not routes or routes[0].get('dev') != 'tailscale0':
        return 'exit-node'
    start_application(request)
    return 'started'


if __name__ == '__main__':
    try:
        print(main(sys.argv[1:]))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        sys.exit(1)
