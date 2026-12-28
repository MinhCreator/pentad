"""Fresh-profile browser exceptions must never redirect into the ordinary browser."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import pentad_launch_context as Context
import pentad_routes as routes
sys.path.pop(0)


class NativeBrowser(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.firefox = dict(family='firefox', binary='/usr/lib/firefox/firefox',
                            commands=['firefox', '/usr/bin/firefox','/usr/lib/firefox/firefox'])
        self.chromium = dict(family='chromium', binary='/usr/lib/chromium/chromium',
                             commands=['chromium','/usr/bin/chromium','/usr/lib/chromium/chromium'])

    def test_support_fails_closed_for_missing_binary_policy_and_wrong_resolved_launcher(self):
        # Actual browser advertises no wrapper merely from a matching desktop ID.
        def trusted(path, *, elf=False):
            if path in ('/usr/lib/firefox/firefox','/usr/bin/firefox'):
                return path
            return None
        with patch.object(Context, 'trusted_program', side_effect=trusted), \
                patch.object(Context, 'unmanaged_browser',return_value=True), \
                patch.object(Context.shutil, 'which', return_value='/tmp/fake-firefox'):
            support = Context.browser_support()
            self.assertIn('firefox.desktop',support)
            self.assertNotIn('firefox',support['firefox.desktop']['commands'])
            self.assertIn('/usr/bin/firefox',support['firefox.desktop']['commands'])
            self.assertNotIn('chromium.desktop',support)
        with patch.object(Context, 'trusted_program', side_effect=trusted), \
                patch.object(Context, 'unmanaged_browser',return_value=False):
            self.assertEqual(Context.browser_support(),{})

    def test_capability_report_only_when_opted_in_with_wayland(self):
        with patch.object(Context,'browser_support',return_value={'firefox.desktop':self.firefox}) as supported, \
                patch.object(Context,'wayland_socket',return_value='/run/user/1000/wayland-0'):
            self.assertEqual(routes.handle(dict(root=str(self.root),operation='read'))['browserSupport'],{})
            supported.assert_not_called()
            saved=routes.handle(dict(root=str(self.root),operation='save',revision=None,experimental=True))
            self.assertEqual(saved['browserSupport']['firefox.desktop'],self.firefox)
        with patch.object(Context,'wayland_socket',return_value=None):
            self.assertEqual(routes.handle(dict(root=str(self.root),operation='read'))['browserSupport'],{})

    @patch.object(Context,'browser_support')
    def test_exact_native_entry_and_arguments(self,support):
        support.return_value = {'firefox.desktop':self.firefox}
        for argv in [['firefox'],['/usr/bin/firefox','%U'],['/usr/lib/firefox/firefox','%u']]:
            self.assertEqual(Context.browser_for('firefox.desktop',argv,''),self.firefox)
        for argv in [['firefox','-profile','/home/user/default'],['firefox','--remote-debugging-port=9333'],
                     ['firefox','https://domain'],['flatpak','run','org.mozilla.firefox'],
                     ['/tmp/fake-firefox'],['firefox','%u','--new-window']]:
            self.assertIsNone(Context.browser_for('firefox.desktop',argv,''))
        self.assertIsNone(Context.browser_for('renamed.desktop',['firefox'],''))
        self.assertIsNone(Context.browser_for('firefox.desktop',['firefox'],'relative'))

    def test_unique_private_profile_and_environment_for_two_instances(self):
        # Redirect mkdtemp to a private fixture so each allocated directory can be
        # inspected and cleaned without launching or touching a real browser profile.
        original = tempfile.mkdtemp
        def private(**_):
            return original(prefix='browser-',dir=self.root)
        env = dict(os.environ, HOME='/existing/home', XDG_CONFIG_HOME='/existing/config',
                   XDG_DATA_HOME='/existing/data', CHROME_USER_DATA_DIR='/existing/chrome',
                   CHROME_WRAPPER='/another/browser', XRE_PROFILE_PATH='/existing/firefox', MOZ_NO_REMOTE='1')
        with patch.object(Context.tempfile,'mkdtemp',side_effect=private):
            ff1, home1, env1 = Context.browser_instance(self.firefox,env)
            ff2, home2, env2 = Context.browser_instance(self.firefox,env)
            ch, home3, env3 = Context.browser_instance(self.chromium,env)
        self.assertEqual(ff1[:3], ['/usr/lib/firefox/firefox','-new-instance','-profile'])
        self.assertEqual(ff1[-1],'about:blank')
        self.assertNotIn('-no-remote',ff1)
        self.assertNotEqual(ff1[3],ff2[3])
        self.assertNotEqual(home1,home2)
        self.assertEqual(ch[1],'--user-data-dir='+env3['CHROME_USER_DATA_DIR'])
        self.assertIn('--ozone-platform=wayland',ch)
        self.assertNotIn('--no-sandbox',ch)
        for argv,home,new in ((ff1,home1,env1),(ff2,home2,env2),(ch,home3,env3)):
            self.assertEqual(new['HOME'],home)
            self.assertNotIn('XRE_PROFILE_PATH',new)
            self.assertNotIn('CHROME_WRAPPER',new)
            for path in (home,new['XDG_CONFIG_HOME'],new['XDG_DATA_HOME'],new['XDG_CACHE_HOME'],new['XDG_STATE_HOME']):
                self.assertEqual(Path(path).stat().st_mode & 0o777,0o700)
                self.assertTrue(Path(path).is_relative_to(self.root))
            self.assertNotIn('/existing',json.dumps(argv))
        self.assertEqual(env['HOME'],'/existing/home')

    def test_browser_flags_only_on_selected_vpn_profiles(self):
        # A mocked native binary is enough to prove the exact args passed to the existing
        # route implementation. No real network, no remote page, no existing profile read.
        wg = self.root/'vpn.conf'
        wg.touch()
        app='firefox.desktop'
        args = dict(app=app,argv=['firefox'],root=str(self.root),operation='launch',separateBrowser=True)
        profiles = {'wg':dict(name='VPN',kind='wireguard',target=str(wg)),
                    'ts':dict(name='Other VPN',kind='tailscale',target='100.64.0.2'),
                    'proxy':dict(name='Proxy',kind='proxy',target='http://localhost:9000')}
        rev=routes.handle(dict(root=str(self.root),operation='save',experimental=True,revision=None))['revision']
        for key,profile in profiles.items():
            rev=routes.handle(dict(root=str(self.root),operation='save',profileId=key,profile=profile,revision=rev))['revision']
        with patch.object(Context,'browser_for',return_value=self.firefox), \
                patch.object(Context,'wayland_socket',return_value='/run/user/1000/wayland-0'), \
                patch.object(Context,'browser_instance',side_effect=[
                    (['/usr/lib/firefox/firefox','-new-instance','-profile','/private/profile1','about:blank'],
                     '/private/home1',{'HOME':'/private/home1'}),
                    (['/usr/lib/firefox/firefox','-new-instance','-profile','/private/profile2','about:blank'],
                     '/private/home2',{'HOME':'/private/home2'})]), \
                patch.object(routes,'wireguard_ready',return_value=True), patch.object(routes,'isolated',return_value=True) as isolate, \
                patch.object(routes,'tailscale_ready',return_value=True), patch.object(routes.subprocess,'run') as command, \
                patch.object(Context,'process_state',return_value='app-running') as running, \
                patch.object(routes,'spawn') as host:
            command.return_value.stdout='started\n'
            reply = routes.handle(dict(args,profileId='wg',profileRevision=rev))
            self.assertTrue(reply['ok'])
            self.assertEqual(isolate.call_args.args[1][-2],'/private/profile1')
            self.assertTrue(isolate.call_args.kwargs['strict'])
            self.assertEqual(isolate.call_args.args[3]['DBUS_SESSION_BUS_ADDRESS'],'unix:path=/dev/null')
            self.assertNotEqual(isolate.call_args.args[3].get('HOME'),'/private/home1')
            self.assertEqual(isolate.call_args.kwargs['app_env']['HOME'],'/private/home1')
            reply = routes.handle(dict(args,profileId='ts',profileRevision=rev))
            self.assertTrue(reply['ok'])
            sent = json.loads(command.call_args.kwargs['input'])
            self.assertEqual(sent['argv'][-2],'/private/profile2')
            self.assertEqual(sent['target'],'100.64.0.2')
            reply = routes.handle(dict(args,profileId='proxy',profileRevision=rev))
            self.assertEqual(reply['reason'],'unsupported')
            running.assert_not_called()
            host.assert_not_called()

    def test_no_exception_for_unsupported_browser_or_missing_profile(self):
        with patch.object(Context,'browser_for',return_value=None), patch.object(routes,'spawn') as spawn:
            req = {'app':'firefox.desktop','argv':['firefox'],'separateBrowser':True}
            self.assertEqual(routes.launch(req,{},override=dict(kind='tailscale',target='100.64.0.2'))['reason'],
                             'browser-unavailable')
            self.assertEqual(routes.launch(req,{})['reason'],'unsupported')
            spawn.assert_not_called()


if __name__ == '__main__':
    unittest.main()
