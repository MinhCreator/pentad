import json
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import pentad_links as links
import pentad_routes as routes
import pentad_tunnel as tunnel
import pentad_tailscale_launch as tailscale_launch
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

    @patch.object(routes, 'spawn')
    @patch.object(routes, 'tailscale_ready')
    @patch.object(routes.subprocess, 'run')
    def test_tailscale_rule_is_fail_closed_and_can_recover(self, run, ready, spawn):
        for target in ['exit.example', '100.64.0.2/32', 'fe80::1%lo', '--exit-node=100.64.0.2']:
            with self.assertRaises(ValueError):
                self.request('save', rule=dict(kind='tailscale', target=target), revision=None)
        rule = dict(kind='tailscale', target='100.64.0.2')
        saved = self.request('save', rule=rule, revision=None)
        self.assertEqual(self.request('read')['rules'][self.app], rule)
        ready.return_value = False
        self.assertEqual(self.request('launch')['reason'], 'tailscale-profile')
        run.assert_not_called()
        ready.return_value = True
        run.return_value.stdout = 'exit-node\n'
        self.assertEqual(self.request('launch')['reason'], 'tailscale-exit-node')
        run.side_effect = subprocess.TimeoutExpired(['sudo'], 15)
        self.assertEqual(self.request('launch')['reason'], 'tailscale-profile')
        run.side_effect = None
        run.return_value.stdout = 'started\n'
        self.assertEqual(self.request('launch'), {'ok': True})
        self.assertEqual(run.call_args.args[0], ['sudo', '-n', '--', routes.TAILSCALE_LAUNCHER])
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['argv'], self.argv)
        self.request('save', revision=saved['revision'], rule=None)
        self.assertTrue(self.request('launch')['standard'])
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


class TailscaleLaunch(unittest.TestCase):
    def test_guard_rejects_accept_policy_or_extra_output_rules(self):
        chain = dict(type='filter', hook='output', policy='drop')
        rules = [dict(rule=dict(expr=[dict(match=dict(left=left, op='==', right=right)), {verdict: None}]))
                 for left, right, verdict in [
                     (dict(meta=dict(key='oifname')), 'lo', 'accept'),
                     (dict(meta=dict(key='skuid')), 0, 'accept'),
                     (dict(payload=dict(protocol='ip', field='daddr')), dict(prefix=dict(addr='100.64.0.0', len=10)), 'drop'),
                     (dict(payload=dict(protocol='ip6', field='daddr')), dict(prefix=dict(addr='fd7a:115c:a1e0::', len=48)), 'drop'),
                     (dict(meta=dict(key='oifname')), 'tailscale0', 'accept'),
                 ]]
        with patch.object(tailscale_launch, 'command_json', return_value=dict(nftables=[dict(chain=chain), *rules])) as nft:
            self.assertTrue(tailscale_launch.guard_active())
            nft.return_value['nftables'].append(dict(rule=dict(expr=[dict(accept=None)])))
            self.assertFalse(tailscale_launch.guard_active())
            nft.return_value['nftables'].pop()
            chain['policy'] = 'accept'
            self.assertFalse(tailscale_launch.guard_active())

    def test_main_checks_namespace_exit_and_route_before_starting_application(self):
        request = dict(target='100.64.0.2', argv=['editor'], cwd='', env={})
        status = dict(BackendState='Running', ExitNodeStatus=dict(Online=True, TailscaleIPs=['100.64.0.2/32']))
        checks = {'os.getuid': Mock(return_value=0), 'os.geteuid': Mock(return_value=0),
                  'os.readlink': Mock(return_value='isolated'), 'os.path.samefile': Mock(return_value=True),
                  'guard_active': Mock(return_value=True), 'isolate_resolver': Mock(), 'drop_privileges': Mock(),
                  'start_application': Mock(), 'command_json': Mock()}
        for name, stub in checks.items():
            owner, _, field = name.rpartition('.')
            self.enterContext(patch(f'pentad_tailscale_launch.{owner}.{field}' if owner
                                    else f'pentad_tailscale_launch.{field}', stub))
        launch = checks['start_application']
        args = ['1000', '1000', 'host']
        with self.assertRaises(ValueError):
            tailscale_launch.main(['1000', '1000', 'isolated'])
        checks['command_json'].return_value = dict(BackendState='Stopped')
        self.assertEqual(tailscale_launch.main(args), 'exit-node')
        launch.assert_not_called()
        for dev in ['veth0', 'tailscale0']:
            checks['command_json'].side_effect = [status, [dict(dev=dev)]]
            stdin = Mock(buffer=io.BytesIO(json.dumps(request).encode()))
            with patch.object(tailscale_launch.sys, 'stdin', stdin):
                self.assertEqual(tailscale_launch.main(args), 'started' if dev == 'tailscale0' else 'exit-node')
            self.assertEqual(launch.call_count, int(dev == 'tailscale0'))
        checks['drop_privileges'].assert_called_with(1000, 1000)
        launch.assert_called_once_with(request)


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
