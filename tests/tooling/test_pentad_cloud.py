import copy, hashlib, json, os, pathlib, sys, tempfile, threading, unittest, subprocess
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'));import pentad_cloud as c
# The public fixture is the actual portable v1 schema, not private local settings.
FIXTURE={'format':'pentad-desktop','version':1,'name':'My private name should not carry over','theme':{'appearance':'dark','accent':'#869677','motionStyle':'smooth','fontFamily':'Geist'},'layout':{'barHeight':36,'barEdge':'top','barAutoHide':False,'barTransparent':False,'showActiveTitle':True,'showWorkspaces':True,'showSeconds':False,'clockLayout':'stacked','clockSize':16,'clockFormat':'24h','clockDate':'day-month','trayIcons':'soft','showBatteryPercent':False,'showDeviceBattery':False,'workspaceCount':4,'zones':{'left':[{'moduleId':'pentad.telemetry'}],'center':[{'moduleId':'pentad.activity'}],'right':[{'moduleId':'pentad.clock'}],'right-menu':[]}}}
@contextmanager
def mock_server():
    slots={};calls=[];flags={};history={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,status,data):
            raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        def operation(self):
            length=int(self.headers.get('Content-Length',0));raw=self.rfile.read(length);body=json.loads(raw) if raw else None;slot=self.path.split('/')[-1];auth=self.headers.get('Authorization','');calls.append((self.command,self.path,auth,raw));tokenhash=hashlib.sha256(auth.encode()).hexdigest()
            row=slots.get(slot)
            if flags.get('redirect'):self.send_response(302);self.send_header('Location','http://127.0.0.1:1/leak');self.end_headers();return
            if self.command=='POST':
                if row is not None:self.reply(409,{'ok':False,'reason':'conflict'});return
                assert body['expectedRevision']==0;slots[slot]={'revision':1,'envelope':body['envelope'],'hash':tokenhash};self.reply(201,{'ok':True,'revision':1});return
            if not row or row.get('deleted') or row['hash']!=tokenhash:self.reply(401,{'ok':False,'reason':'unauthorized'});return
            if row.get('expired'):self.reply(410,{'ok':False,'reason':'expired'});return
            if self.command=='GET':
                value=history[slot] if flags.get('rollback') else row
                self.reply(200,{'ok':True,'revision':value['revision'],'envelope':value['envelope']});return
            if body['expectedRevision']!=row['revision']:self.reply(409,{'ok':False,'reason':'conflict'});return
            history[slot]=copy.deepcopy(row);row['revision']+=1
            if self.command=='PUT':row['envelope']=body['envelope']
            else:row['deleted']=True
            self.reply(200,{'ok':True,'revision':row['revision']})
        do_GET=do_POST=do_PUT=do_DELETE=operation
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield c.Client(f'http://127.0.0.1:{server.server_port}',test_loopback=True),slots,calls,flags
    finally:server.shutdown();server.server_close();thread.join()
@unittest.skipUnless(c.crypto_ready(),'cryptography not installed')
class CloudTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=pathlib.Path(self.tmp.name)
    def store(self,name):return c.LocalStore({'XDG_STATE_HOME':str(self.base/name),'HOME':str(self.base)})
    def request(self,store,client,op,**args):return c.operate({'operation':op,'confirmed':True,**args},store,client,home=self.base)
    def test_two_devices_opt_in_cas_private_transport_and_delete(self):
        with mock_server() as (client,slots,calls,flags):
            a=self.store('A');b=self.store('B');self.assertFalse(self.request(a,client,'status')['paired']);self.assertFalse(a.folder.exists());self.assertEqual(calls,[])
            self.request(a,client,'init');self.assertEqual(calls,[]);pair=a.load()['pair'];recovery=self.request(a,client,'export-recovery')['path'];self.assertEqual(os.stat(recovery).st_mode&0o777,0o600);self.assertEqual(calls,[])
            self.assertEqual(self.request(a,client,'push',file=FIXTURE)['revision'],1);slot=pair['id'];self.assertEqual(len(slots),1)
            method,url,auth,body=calls[-1];self.assertEqual(auth,'Bearer '+pair['token']);self.assertNotIn(pair['token'],url);self.assertNotIn(pair['key'],url+auth+body.decode());self.assertNotIn(pair['token'],body.decode());self.assertNotIn('private name',body.decode());self.assertNotIn('#869677',body.decode());self.assertNotIn('pentad.telemetry',body.decode())
            self.request(b,client,'pair',path=recovery);self.assertIsNone(b.load()['revision'])
            with self.assertRaisesRegex(c.CloudError,'pull-required'):self.request(b,client,'push',file=FIXTURE)
            pulled=self.request(b,client,'pull');self.assertEqual(pulled['file'],c.portable(FIXTURE));self.assertEqual(pulled['revision'],1)
            changed=copy.deepcopy(FIXTURE);changed['theme']['accent']='#648AA6';self.assertEqual(self.request(a,client,'push',file=changed)['revision'],2)
            with self.assertRaisesRegex(c.CloudError,'conflict'):self.request(b,client,'push',file=FIXTURE)
            self.assertEqual(b.load()['revision'],1);self.assertEqual(self.request(b,client,'pull')['file']['theme']['accent'],'#648AA6')
            flags['rollback']=True
            with self.assertRaisesRegex(c.CloudError,'rollback-detected'):self.request(b,client,'pull')
            flags.clear();self.assertEqual(self.request(b,client,'delete')['paired'],False);self.assertTrue(slots[slot]['deleted']);self.assertFalse(b.path.exists())
            with self.assertRaisesRegex(c.CloudError,'unauthorized'):self.request(a,client,'pull')
            self.assertTrue(a.path.exists())
    def test_wrong_key_tamper_expiry_and_redirect_do_not_change_revision(self):
        with mock_server() as (client,slots,calls,flags):
            a=self.store('A');self.request(a,client,'init');self.request(a,client,'push',file=FIXTURE);state=a.load();row=slots[state['pair']['id']]
            b=self.store('B');bad=copy.deepcopy(state['pair']);bad['key']=c.encoded(b'\x11'*32);b.ensure();b.save({'pair':bad,'revision':None,'paired':True})
            with self.assertRaisesRegex(c.CloudError,'authentication-failed'):self.request(b,client,'pull')
            self.assertIsNone(b.load()['revision']);b.forget();bad=copy.deepcopy(state['pair']);bad['token']=c.encoded(b'\x22'*32);b.save({'pair':bad,'revision':None,'paired':True})
            with self.assertRaisesRegex(c.CloudError,'unauthorized'):self.request(b,client,'pull')
            original=copy.deepcopy(row['envelope']);mut=bytearray(c.decoded(original['ciphertext'],limit=c.MAX_PLAINTEXT+16));mut[-1]^=1;row['envelope']['ciphertext']=c.encoded(mut)
            with self.assertRaisesRegex(c.CloudError,'authentication-failed'):self.request(a,client,'pull')
            row['envelope']=original;row['expired']=True
            with self.assertRaisesRegex(c.CloudError,'expired'):self.request(a,client,'pull')
            row.pop('expired');flags['redirect']=True
            with self.assertRaisesRegex(c.CloudError,'redirect-denied'):self.request(a,client,'pull')
            self.assertEqual(a.load()['revision'],1)
    def test_allowlist_and_crypto_unavailable(self):
        a=self.store('A');self.request(a,None,'init');pair=a.load()['pair']
        for mutate in [lambda x:x.update({'secrets':'fake'}),lambda x:x['theme'].update({'fontFamily':'/home/private'}),lambda x:x['layout']['zones']['left'].append({'moduleId':'evil.widget'}),lambda x:x['layout']['zones']['left'][0].update({'settings':{'token':'secret'}})]:
            file=copy.deepcopy(FIXTURE);mutate(file)
            with self.assertRaises(c.CloudError):c.encrypt(pair,1,file)
        with patch.object(c,'AESGCM',None):
            self.assertFalse(self.request(a,None,'status')['cryptoAvailable'])
            with self.assertRaisesRegex(c.CloudError,'crypto-unavailable'):self.request(a,None,'push',file=FIXTURE)
        with self.assertRaisesRegex(c.CloudError,'invalid-origin'):c.Client('http://example.test',test_loopback=True)
        with self.assertRaisesRegex(c.CloudError,'invalid-origin'):c.Client('http://127.0.0.1:1234')
        with self.assertRaisesRegex(c.CloudError,'confirmation-required'):c.operate({'operation':'forget'},a)
        self.assertTrue(a.path.exists())
    def test_real_cli_local_only_and_recovery_permissions(self):
        env=dict(os.environ,HOME=str(self.base),XDG_STATE_HOME=str(self.base/'state'),XDG_CONFIG_HOME=str(self.base/'config'))
        def cli(*args):return subprocess.run([str(ROOT/'scripts/pentad'),'cloud',*args],capture_output=True,text=True,env=env,timeout=10)
        state=cli('status');self.assertEqual(state.returncode,0,state.stderr);self.assertFalse(json.loads(state.stdout)['paired']);self.assertFalse((self.base/'state').exists())
        self.assertNotEqual(cli('init').returncode,0)
        self.assertEqual(cli('init','--confirm').returncode,0)
        reply=cli('export-recovery','--confirm');self.assertEqual(reply.returncode,0,reply.stderr);file=pathlib.Path(json.loads(reply.stdout)['path']);raw=file.read_text();self.assertEqual(file.stat().st_mode&0o777,0o600);self.assertNotIn(json.loads(raw)['key'],reply.stdout);self.assertNotIn(json.loads(raw)['token'],reply.stdout)
        self.assertNotEqual(cli('forget').returncode,0);self.assertEqual(cli('forget','--confirm').returncode,0);self.assertFalse(json.loads(cli('status').stdout)['paired'])
    def test_recovery_mode_and_symlink_refused(self):
        a=self.store('A');self.request(a,None,'init');file=pathlib.Path(self.request(a,None,'export-recovery')['path']);b=self.store('B');file.chmod(0o644)
        with self.assertRaisesRegex(c.CloudError,'unsafe-storage'):self.request(b,None,'pair',path=str(file))
        file.chmod(0o600);link=self.base/'link';link.symlink_to(file)
        with self.assertRaises(OSError):self.request(b,None,'pair',path=str(link))
        self.assertFalse(b.path.exists())
if __name__=='__main__':unittest.main()
