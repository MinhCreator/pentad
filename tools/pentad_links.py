"""On-demand Tailscale CLI and local Syncthing REST adapter."""
import http.client
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET


def tailscale(action, target):
    def run(*args):
        return subprocess.run(['tailscale', *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, timeout=4).stdout

    if action in ('up', 'down'):
        run(action)
    elif action == 'exit':
        run('set', '--exit-node=' + (str(ipaddress.ip_address(target)) if target else ''))
    status = json.loads(run('status', '--json'))
    peers = []
    for peer in (status.get('Peer') or {}).values():
        ips = peer.get('TailscaleIPs') or []
        if ips:
            peers.append(dict(name=peer.get('HostName') or ips[0], ip=ips[0], online=bool(peer.get('Online')),
                              exit=bool(peer.get('ExitNodeOption')), selected=bool(peer.get('ExitNode'))))
    return dict(ok=True, state=status['BackendState'], ip=(status.get('TailscaleIPs') or [''])[0], peers=peers)


def config():
    custom = os.getenv('STCONFDIR') or os.getenv('STHOMEDIR')
    dirs = [Path(custom)] if custom else [
        Path(os.getenv('XDG_STATE_HOME') or Path.home() / '.local/state') / 'syncthing',
        Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config') / 'syncthing']
    path = next(p / 'config.xml' for p in dirs if (p / 'config.xml').is_file())
    gui = ET.parse(path).find('gui')
    url = urlsplit('http://' + gui.findtext('address'))
    if (url.hostname not in ('127.0.0.1', '::1', 'localhost') or not url.port
            or gui.get('tls') == 'true' or not gui.findtext('apikey')):
        raise ValueError
    return ('::1' if url.hostname == '::1' else '127.0.0.1', url.port, gui.findtext('apikey'))


def syncthing(action, target):
    host, port, key = config()

    def request(path, method='GET', body=None):
        # No proxy environment or redirects. The key stays in this process.
        client = http.client.HTTPConnection(host, port, timeout=2)
        try:
            client.request(method, '/rest/' + path, body, {'X-API-Key': key, 'Content-Type': 'application/json'})
            response = client.getresponse()
            if response.status not in (200, 204):
                raise ValueError
            data = response.read(4 * 1024 * 1024)
            return json.loads(data) if method == 'GET' else None
        finally:
            client.close()

    if action in ('pause', 'resume') and target:
        request('config/folders/' + quote(target, safe=''), 'PATCH', json.dumps({'paused': action == 'pause'}))
    connections = request('system/connections')['connections']
    devices = [dict(name=d.get('name') or d['deviceID'][:7], online=bool(connections[d['deviceID']].get('connected')))
               for d in request('config/devices') if d['deviceID'] in connections]
    folders = []
    for folder in request('config/folders'):
        identifier = folder['id']
        item = dict(id=identifier, name=folder.get('label') or identifier, paused=bool(folder.get('paused')))
        if not item['paused']:
            try:
                status = request('db/status?folder=' + quote(identifier, safe=''))
                total, need = status['globalBytes'], status['needBytes']
                item.update(error=bool(status.get('error') or status.get('pullErrors') or status['state'] == 'error'),
                            percent=max(0, min(100, int(100 * (total - need) / total))) if total else 100)
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                item['error'] = True
        folders.append(item)
    return dict(ok=True, devices=devices, folders=folders)


def handle(req):
    reply = {}
    action = req.get('action', '')
    for name, read in [('tail', tailscale), ('sync', syncthing)]:
        try:
            reply[name] = read(action, req.get('target', ''))
        except Exception:
            reply[name] = {'ok': False}
    return reply


if __name__ == '__main__':
    print(json.dumps(handle(json.load(sys.stdin))))
