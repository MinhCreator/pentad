"""Called inside a vopono namespace. Reject host networking and missing WireGuard routes."""
import json
import os
from pathlib import Path
import subprocess
import sys


def ready(request):
    if (not os.getuid() or os.getuid() != request['uid'] or os.geteuid() != request['uid']
            or os.readlink('/proc/self/ns/net') == request['namespace']):
        return False

    def ip(*args):
        return json.loads(subprocess.check_output(['ip', '-j', *args], timeout=2))

    tunnels = {link['ifname'] for link in ip('link', 'show', 'type', 'wireguard') if 'UP' in link['flags']}
    # A route lookup sends no packets. A veth-only default is not an acceptable fallback.
    if not tunnels or ip('route', 'get', '192.0.2.1')[0].get('dev') not in tunnels:
        return False
    if request.get('strict') is True:
        # This is a local route lookup, not a ping. Reject a usable IPv6 route via
        # any non-WireGuard interface; an explicitly unreachable IPv6 destination
        # is acceptable. Unknown probe errors fail closed.
        probe = subprocess.run(['ip', '-j', '-6', 'route', 'get', '2001:db8::1'],
                               capture_output=True, text=True, timeout=2,
                               env=dict(os.environ, LC_ALL='C'))
        if probe.returncode:
            return probe.returncode == 2 and probe.stderr.strip() == 'RTNETLINK answers: Network is unreachable'
        ipv6 = json.loads(probe.stdout)
        if not ipv6 or ipv6[0].get('dev') not in tunnels:
            return False
    return True


if __name__ == '__main__':
    base = Path(sys.argv[0]).parent
    request = json.loads((base / 'request').read_text())
    if not ready(request):
        sys.exit(1)
    # The browser's separate HOME must not affect the vopono control process.
    child = subprocess.Popen(request['argv'], cwd=request['cwd'] or None, env=request.get('env'))
    (base / 'started').touch()
    sys.exit(child.wait())
