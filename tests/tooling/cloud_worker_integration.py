"""Run only with the site's disposable local Worker wrapper. No production URL accepted."""
from pathlib import Path
import copy,json,os,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import pentad_cloud as c
from test_pentad_cloud import FIXTURE
origin=os.environ.get('SYNC_TEST_ORIGIN','')
client=c.Client(origin,test_loopback=True)
assert origin!=c.ORIGIN

def refused(reason,call):
    try:call()
    except c.CloudError as e:assert e.reason==reason,(e.reason,reason)
    else:raise AssertionError('Expected refusal '+reason)
with tempfile.TemporaryDirectory(prefix='pentad-cloud-d1-client-') as d:
    base=Path(d)
    def store(name):return c.LocalStore({'XDG_STATE_HOME':str(base/name),'HOME':d})
    def call(s,op,**args):return c.operate({'operation':op,'confirmed':True,**args},s,client,home=base)
    a,b,w=store('A'),store('B'),store('wrong')
    assert call(a,'init')['revision']==0; pair=a.load()['pair']; recovery=call(a,'export-recovery')['path'];assert Path(recovery).stat().st_mode&0o777==0o600
    assert call(a,'push',file=FIXTURE)['revision']==1
    assert call(b,'pair',path=recovery)['requiresPull'];refused('pull-required',lambda:call(b,'push',file=FIXTURE))
    assert call(b,'pull')['file']==c.portable(FIXTURE)
    changed=copy.deepcopy(FIXTURE);changed['theme']['accent']='#648AA6';assert call(a,'push',file=changed)['revision']==2
    refused('conflict',lambda:call(b,'push',file=FIXTURE));assert b.load()['revision']==1
    assert call(b,'pull')['file']==c.portable(changed);assert b.load()['revision']==2
    bad=copy.deepcopy(pair);bad['key']=c.encoded(b'\x11'*32);w.ensure();w.save({'pair':bad,'revision':None,'paired':True});refused('authentication-failed',lambda:call(w,'pull'));assert w.load()['revision'] is None
    wrongtoken=copy.deepcopy(pair);wrongtoken['token']=c.encoded(b'\x22'*32);refused('unavailable-slot',lambda:client.request('GET',wrongtoken))
    unknown=copy.deepcopy(wrongtoken);unknown['id']=c.encoded(b'\x44'*16);refused('unavailable-slot',lambda:client.request('GET',unknown))
    expired=copy.deepcopy(pair);expired['id']=c.encoded(b'\x11'*16);expired['token']=c.encoded(b'\x22'*32);refused('expired',lambda:client.request('GET',expired))
    # Tampered envelope (genuine API store) cannot be decrypted; local state remains at revision 2.
    encrypted=c.encrypt(pair,3,changed);data=bytearray(c.decoded(encrypted['ciphertext'],limit=c.MAX_PLAINTEXT+16));data[-1]^=1;encrypted['ciphertext']=c.encoded(data)
    assert client.request('PUT',pair,{'expectedRevision':2,'envelope':encrypted})['revision']==3
    refused('authentication-failed',lambda:call(a,'pull'));assert a.load()['revision']==2
    # Repair test slot directly through a valid encrypted CAS write, then authenticated pull/delete.
    assert client.request('PUT',pair,{'expectedRevision':3,'envelope':c.encrypt(pair,4,changed)})['revision']==4
    assert call(a,'pull')['revision']==4;refused('conflict',lambda:call(b,'delete'));assert b.path.exists()
    assert not call(a,'delete')['paired'];refused('unavailable-slot',lambda:client.request('GET',pair));assert b.path.exists()
    refused('unavailable-slot',lambda:client.request('POST',pair,{'expectedRevision':0,'envelope':c.encrypt(pair,1,FIXTURE)}))
print('PASS real disposable D1 Worker: init/recovery, encrypted create/pull/update, stale CAS refusal, wrong key/token, authenticated expiry, tamper, valid repair, stale delete, authenticated delete and non-reuse; no production writes.')
