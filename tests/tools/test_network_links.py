import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import pentad_links as links
import pentad_routes as routes
import pentad_tunnel as tunnel
from pentad_files import Conflict
sys.path.pop(0)


class Routes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.app = 'editor.desktop'
        self.argv = ['editor', 'a "file"; $HOME']
        self.proxy = dict(kind='proxy', target='socks5://localhost:9000')

    def request(self, op, **args):
        return routes.handle(dict(operation=op, root=self.root, app=self.app, argv=self.argv, **args))

    @patch.object(routes, 'spawn')
    def test_isolated_proxy_and_revert(self, spawn):
        self.assertTrue(self.request('launch')['standard'])
        saved = self.request('save', rule=self.proxy, revision=None)
        with patch.dict(routes.os.environ, {'NO_PROXY': '*'}):
            self.assertTrue(self.request('launch')['ok'])
            argv, _, env = spawn.call_args.args
            self.assertEqual(argv, self.argv)
            self.assertNotIn('NO_PROXY', env)
            self.assertEqual(env['ALL_PROXY'], self.proxy['target'])
            self.assertEqual(routes.os.environ['NO_PROXY'], '*')
        with self.assertRaises(Conflict):
            self.request('save', rule=None, revision=None)
        self.request('save', revision=saved['revision'], rule=None)
        self.assertTrue(self.request('launch')['standard'])
        spawn.assert_called_once()

    @patch.object(routes, 'spawn')
    def test_invalid_or_missing_route_never_falls_back(self, spawn):
        for url in ['http://user:pass@localhost:80', 'https://example.org', 'socks5://localhost:0']:
            with self.assertRaises(ValueError):
                self.request('save', rule=dict(kind='proxy', target=url), revision=None)
        self.request('save', rule=dict(kind='wireguard', target=self.root + '/missing.conf'), revision=None)
        self.assertFalse(self.request('launch')['ok'])
        Path(self.root, 'app-routes.json').write_text('invalid')
        with self.assertRaises(ValueError):
            self.request('launch')
        spawn.assert_not_called()

    @patch.object(tunnel.os, 'getuid', return_value=1000)
    @patch.object(tunnel.os, 'geteuid', return_value=1000)
    @patch.object(tunnel.os, 'readlink', return_value='private')
    @patch.object(tunnel.subprocess, 'check_output')
    def test_requires_distinct_namespace_and_wireguard_route(self, ip, *_):
        self.assertFalse(tunnel.ready(dict(namespace='private', uid=1000)))
        ip.assert_not_called()
        for dev in ['veth0', 'wg0']:
            ip.side_effect = ['[{"ifname":"wg0","flags":["UP"]}]', json.dumps([dict(dev=dev)])]
            self.assertEqual(tunnel.ready(dict(namespace='host', uid=1000)), dev == 'wg0')


class Links(unittest.TestCase):
    @patch.object(links, 'config', side_effect=ValueError)
    @patch.object(links.subprocess, 'run')
    def test_missing_service_then_peer_and_exit(self, run, _):
        run.side_effect = FileNotFoundError
        self.assertFalse(links.handle({})['tail']['ok'])
        run.side_effect = None
        run.return_value.stdout = json.dumps(dict(BackendState='Running', Peer={'k': dict(
            TailscaleIPs=['100.64.0.2'], HostName='peer', ExitNodeOption=True, Online=True)}))
        reply = links.handle(dict(action='exit', target='100.64.0.2'))
        self.assertTrue(reply['tail']['peers'][0]['exit'])
        self.assertFalse(reply['sync']['ok'])
        self.assertEqual(run.call_args_list[-2].args[0], ['tailscale', 'set', '--exit-node=100.64.0.2'])

    @patch.object(links, 'config', return_value=('127.0.0.1', 8384, 'dummy-key'))
    @patch.object(links.http.client, 'HTTPConnection')
    def test_folder_pause_progress_and_failure(self, http, _):
        client = http.return_value
        def respond(body):
            response = Mock(status=200)
            response.read.return_value = json.dumps(body).encode()
            return response
        client.getresponse.side_effect = [respond(v) for v in [
            {}, {'connections': {'a': {'connected': True}}}, [{'deviceID': 'a'}],
            [{'id': 'a/b', 'paused': True}, {'id': 'b'}, {'id': 'c'}],
            {'state': 'syncing', 'globalBytes': 16, 'needBytes': 4}, {}]]
        result = links.syncthing('pause', 'a/b')
        self.assertEqual(client.request.call_args_list[0].args[:2], ('PATCH', '/rest/config/folders/a%2Fb'))
        self.assertTrue(result['devices'][0]['online'])
        self.assertEqual(result['folders'][1]['percent'], 75)
        self.assertTrue(result['folders'][2]['error'])
        self.assertNotIn('dummy-key', json.dumps(result))
