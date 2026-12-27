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
    return bool(tunnels and ip('route', 'get', '192.0.2.1')[0].get('dev') in tunnels)


if __name__ == '__main__':
    base = Path(sys.argv[0]).parent
    request = json.loads((base / 'request').read_text())
    if not ready(request):
        sys.exit(1)
    child = subprocess.Popen(request['argv'], cwd=request['cwd'] or None)
    (base / 'started').touch()
    sys.exit(child.wait())
