#!/usr/bin/env python3
"""Opt-in single-slot encrypted portable Desktop v1 sync. No shell or network at startup."""
from __future__ import annotations
import argparse, base64, binascii, fcntl, json, os, re, secrets, stat, sys, tempfile
from pathlib import Path
from contextlib import contextmanager
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from socket import timeout as SocketTimeout
try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
except ImportError:
    AESGCM=None
    class InvalidTag(Exception): pass
sys.path.append(str(Path(__file__).resolve().parent))
from pentad_desktop import decode, read_import, save_export

ORIGIN='https://pentad.one'
API='/api/sync/v1/slots/'
MAX_PLAINTEXT=64*1024
MAX_BODY=96*1024
MAX_RECOVERY=4096
MAX_REVISION=2**53-1
PAIR_FORMAT='pentad-cloud-recovery'
class CloudError(Exception):
    def __init__(self,reason): self.reason=reason

def require(condition,reason='invalid-desktop'):
    if not condition: raise CloudError(reason)

def exact(value,required,optional=()): return isinstance(value,dict) and set(required)<=set(value)<=set(required)|set(optional)
def integer(v,low,high):return type(v) is int and low<=v<=high
def enum(v,values):return type(v) is str and v in values

def portable(value):
    """Independent strict allowlist matching desktop-share-contract.mjs, never copy unknown keys.
    Fixed name prevents user-authored text or personal paths from ever reaching sync.
    """
    require(exact(value,['format','version','name','theme','layout']) and value['format']=='pentad-desktop' and type(value['version']) is int and value['version']==1)
    name=value['name'];require(isinstance(name,str) and 1<=len(name.encode('utf-16-le'))//2<=64 and name.strip()==name and not re.search(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',name))
    t=value['theme'];l=value['layout'];require(exact(t,['appearance','accent','motionStyle'],['fontFamily']))
    require(enum(t['appearance'],['dark','light','auto']) and isinstance(t['accent'],str) and re.fullmatch(r'#[A-Fa-f0-9]{6}',t['accent']) and enum(t['motionStyle'],['jelly','smooth']))
    if 'fontFamily' in t:require(enum(t['fontFamily'],['Geist','Noto Sans','DejaVu Sans','Liberation Sans','Sans Serif']))
    booleans=['barAutoHide','barTransparent','showActiveTitle','showWorkspaces','showSeconds','showBatteryPercent','showDeviceBattery']
    choices={'barEdge':['top','bottom','left','right'],'clockLayout':['stacked','emphasis','inline'],'clockFormat':['24h','12h'],'clockDate':['day-month','month-day','hidden'],'trayIcons':['soft','color','monochrome']}
    numbers={'barHeight':(28,40),'clockSize':(14,22),'workspaceCount':(1,8)}
    require(exact(l,booleans+list(choices)+list(numbers)+['zones']))
    require(all(type(l[k]) is bool for k in booleans) and all(enum(l[k],v) for k,v in choices.items()) and all(integer(l[k],*v) for k,v in numbers.items()))
    zones=['left','center','right','right-menu'];require(exact(l['zones'],zones))
    modules={'activity':['center'],'audio-mixer':['left','right','right-menu'],'clock':['left','right','right-menu'],'focus':['left','right'],'pinned-tiles':['left','right'],'player':['center','right-menu'],'shelf':['left','right'],'status':['left','right'],'telemetry':['left','right','right-menu'],'tools':['left','right'],'tray':['left','right'],'weather':['left','right','right-menu'],'work':['left','right'],'workspaces':['right-menu']}
    for zone in zones:
        entries=l['zones'][zone];require(isinstance(entries,list) and len(entries)<=9);seen=set()
        for item in entries:
            require(exact(item,['moduleId'],['size','frame']) and isinstance(item['moduleId'],str));mid=item['moduleId'];require(mid.startswith('pentad.') and mid[7:] in modules and zone in modules[mid[7:]] and mid not in seen);seen.add(mid)
            if 'size' in item:
                sizes=['icon','label','full'] if mid=='pentad.weather' and zone in ['left','right'] else ['icon','row','tile'] if mid in ['pentad.clock','pentad.telemetry'] and zone=='right-menu' else ['XXL'] if mid=='pentad.player' and zone=='center' else []
                require(enum(item['size'],sizes))
            if 'frame' in item:
                f=item['frame'];require(exact(f,[],['margin','padding','background']) and bool(f));require('margin' not in f or type(f['margin']) is int and f['margin'] in [0,4,8,12,16]);require('padding' not in f or type(f['padding']) is int and f['padding'] in [0,4,8,12]);require('background' not in f or enum(f['background'],['none','subtle','solid']))
    return {'format':'pentad-desktop','version':1,'name':'Synced desktop','theme':t,'layout':l}

def encoded(data):return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')
def decoded(value,size=None,limit=None):
    require(isinstance(value,str) and len(value)<=((limit or size or MAX_BODY)*4+2)//3 and re.fullmatch(r'[A-Za-z0-9_-]+',value),'invalid-envelope')
    try: result=base64.b64decode(value+'='*((-len(value))%4),altchars=b'-_',validate=True)
    except (ValueError,binascii.Error):raise CloudError('invalid-envelope') from None
    require(encoded(result)==value and (size is None or len(result)==size) and (limit is None or len(result)<=limit),'invalid-envelope');return result

def pair_validate(p):
    require(exact(p,['format','version','id','token','key']) and p['format']==PAIR_FORMAT and type(p['version']) is int and p['version']==1,'invalid-recovery')
    try:decoded(p['id'],16);decoded(p['token'],32);decoded(p['key'],32)
    except CloudError:raise CloudError('invalid-recovery') from None
    return p

def fresh_pair():return {'format':PAIR_FORMAT,'version':1,'id':encoded(secrets.token_bytes(16)),'token':encoded(secrets.token_bytes(32)),'key':encoded(secrets.token_bytes(32))}
def aad(slot,revision):return f'pentad-sync/v1:{slot}:{revision}'.encode('ascii')
def envelope_valid(e):
    require(exact(e,['version','algorithm','nonce','ciphertext']) and type(e['version']) is int and e['version']==1 and e['algorithm']=='AES-256-GCM','invalid-envelope')
    n=decoded(e['nonce'],12);c=decoded(e['ciphertext'],limit=MAX_PLAINTEXT+16);require(len(c)>16,'invalid-envelope');return n,c

def crypto_ready():return AESGCM is not None

def encrypt(pair,revision,file):
    require(crypto_ready(),'crypto-unavailable');data=portable(file);raw=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8');require(len(raw)<=MAX_PLAINTEXT,'invalid-desktop');nonce=secrets.token_bytes(12)
    ciphertext=AESGCM(decoded(pair['key'],32)).encrypt(nonce,raw,aad(pair['id'],revision));return {'version':1,'algorithm':'AES-256-GCM','nonce':encoded(nonce),'ciphertext':encoded(ciphertext)}

def decrypt(pair,revision,envelope):
    require(crypto_ready(),'crypto-unavailable');n,c=envelope_valid(envelope)
    try: raw=AESGCM(decoded(pair['key'],32)).decrypt(n,c,aad(pair['id'],revision));return portable(decode(raw,MAX_PLAINTEXT))
    except InvalidTag:raise CloudError('authentication-failed') from None
    except (ValueError,UnicodeError,RecursionError):raise CloudError('invalid-desktop') from None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise CloudError('redirect-denied')

class Client:
    def __init__(self,origin=ORIGIN,*,test_loopback=False):
        # Test-only explicit constructor argument; never a CLI/env/config URL override.
        if origin!=ORIGIN:
            p=urlsplit(origin);require(test_loopback and p.scheme=='http' and p.hostname in ('127.0.0.1','::1') and p.port and not p.path and not p.query and not p.fragment and not p.username and not p.password,'invalid-origin')
        self.origin=origin;self.opener=build_opener(ProxyHandler({}),NoRedirect())
    def request(self,method,pair,body=None):
        pair_validate(pair);raw=None if body is None else json.dumps(body,separators=(',',':'),allow_nan=False).encode('utf-8');require(raw is None or len(raw)<=MAX_BODY,'too-large')
        req=Request(self.origin+API+pair['id'],data=raw,method=method,headers={'Authorization':'Bearer '+pair['token'],'Accept':'application/json','Content-Type':'application/json','Cache-Control':'no-store'})
        try:
            with self.opener.open(req,timeout=12) as response:
                data=decode(response.read(MAX_BODY+1),MAX_BODY)
        except HTTPError as e:
            raise CloudError({400:'invalid-envelope',401:'unauthorized',403:'unauthorized',404:'unavailable-slot',409:'conflict',410:'expired',413:'too-large',429:'rate-limited',503:'unavailable'}.get(e.code,'unavailable')) from None
        except (URLError,SocketTimeout,OSError):raise CloudError('unavailable') from None
        except (ValueError,UnicodeError,RecursionError):raise CloudError('invalid-response') from None
        required=['ok','revision','envelope'] if method=='GET' else ['ok','revision'];require(exact(data,required) and data['ok'] is True and integer(data['revision'],1,MAX_REVISION),'invalid-response')
        if method=='GET':envelope_valid(data['envelope'])
        return data

class LocalStore:
    def __init__(self,env=os.environ):self.folder=Path(env.get('XDG_STATE_HOME') or Path(env.get('HOME') or Path.home())/'.local/state')/'pentad/cloud-v1';self.path=self.folder/'pair.json'
    def ensure(self):
        require(not any(p.is_symlink() for p in (self.folder,*self.folder.parents)),'unsafe-storage');self.folder.mkdir(parents=True,mode=0o700,exist_ok=True)
        st=self.folder.stat();require(st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,'unsafe-storage')
    @contextmanager
    def lock(self):
        self.ensure();fd=os.open(self.folder/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            s=os.fstat(fd);require(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'unsafe-storage')
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise CloudError('busy') from None
            yield
        finally:os.close(fd)
    def private_read(self,path):
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as f:
            s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,'unsafe-storage');return decode(f.read(MAX_RECOVERY+1),MAX_RECOVERY)
    def load(self):
        if not self.path.exists() and not self.path.is_symlink():return None
        require(not any(p.is_symlink() for p in (self.path,*self.path.parents)),'unsafe-storage');folder_stat=self.folder.stat();require(folder_stat.st_uid==os.getuid() and stat.S_IMODE(folder_stat.st_mode)==0o700,'unsafe-storage');s=self.private_read(self.path)
        require(exact(s,['pair','revision','paired']) and type(s['paired']) is bool and (s['revision'] is None or integer(s['revision'],0,MAX_REVISION)),'unsafe-storage');pair_validate(s['pair']);return s
    def save(self,state):
        pair_validate(state['pair']);self.ensure();fd,name=tempfile.mkstemp(prefix='.pair-',dir=self.folder)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(state,f,separators=(',',':'));f.flush();os.fsync(f.fileno())
            os.replace(name,self.path);self.sync_dir()
        finally:Path(name).unlink(missing_ok=True)
    def sync_dir(self):
        fd=os.open(self.folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)
    def forget(self):self.path.unlink();self.sync_dir()
    def export_recovery(self,state,home=None):
        fd,name=tempfile.mkstemp(prefix='pentad-cloud-recovery-',suffix='.json',dir=home or Path.home())
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(state['pair'],f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        except BaseException:Path(name).unlink(missing_ok=True);raise
        return name

def status(state):return {'ok':True,'cryptoAvailable':crypto_ready(),'paired':state is not None,'revision':state['revision'] if state else None,'requiresPull':bool(state and state['revision'] is None)}

def operate(request,store=None,client=None,home=None):
    store=store or LocalStore();operation=request.get('operation');require(operation in ['status','init','pair','export-recovery','push','pull','delete','forget'],'invalid-operation')
    if operation=='status':return status(store.load()) # no creation, no network
    require(request.get('confirmed') is True or operation=='pull','confirmation-required')
    if operation not in ['forget','export-recovery','delete']:require(crypto_ready(),'crypto-unavailable')
    with store.lock():
        state=store.load()
        if operation=='init':require(state is None,'already-paired');state={'pair':fresh_pair(),'revision':0,'paired':False};store.save(state);return status(state)
        if operation=='pair':
            require(state is None,'already-paired');pair=pair_validate(store.private_read(request.get('path')));state={'pair':pair,'revision':None,'paired':True};store.save(state);return status(state)
        require(state is not None,'not-paired')
        if operation=='forget':store.forget();return status(None)
        if operation=='export-recovery':return dict(status(state),path=store.export_recovery(state,home))
        client=client or Client();pair=state['pair'];revision=state['revision']
        if operation=='pull':
            reply=client.request('GET',pair);remote=reply['revision'];require(revision is None or remote>=revision,'rollback-detected');file=decrypt(pair,remote,reply['envelope']);store.save({'pair':pair,'revision':remote,'paired':True});return dict(status({'pair':pair,'revision':remote,'paired':True}),file=file)
        require(revision is not None,'pull-required');require(revision<MAX_REVISION,'invalid-revision')
        if operation=='push':
            body={'expectedRevision':revision,'envelope':encrypt(pair,revision+1,request.get('file'))};reply=client.request('POST' if revision==0 else 'PUT',pair,body);require(reply['revision']==revision+1,'invalid-response');state={'pair':pair,'revision':reply['revision'],'paired':True};store.save(state);return status(state)
        require(revision>0,'unavailable-slot');reply=client.request('DELETE',pair,{'expectedRevision':revision});require(reply['revision']==revision+1,'invalid-response');store.forget();return status(None)

HELP='''Pentad Cloud v1 — manual encrypted appearance sync only.
  pentad cloud status
  pentad cloud init --confirm
  pentad cloud export-recovery --confirm
  pentad cloud pair RECOVERY_FILE --confirm
  pentad cloud push DESKTOP_JSON --confirm
  pentad cloud pull
  pentad cloud delete --confirm
  pentad cloud forget --confirm
Only Desktop v1 portable appearance is synced. Pull saves a private local setup file;
review with pentad desktop preview FILE and apply separately. No background sync.'''
def main(args):
    try:
        if not args:request=decode(sys.stdin.buffer.read(MAX_BODY+1),MAX_BODY)
        else:
            if args[0] in ('help','-h','--help'):print(HELP);return 0
            p=argparse.ArgumentParser(prog='pentad cloud',description=HELP);sub=p.add_subparsers(dest='operation',required=True)
            for name in ['status','pull','init','export-recovery','pair','push','delete','forget']:
                s=sub.add_parser(name)
                if name in ['pair','push']:s.add_argument('path')
                if name not in ['status','pull']:s.add_argument('--confirm',dest='confirmed',action='store_true',required=True)
            request=vars(p.parse_args(args))
            if request['operation']=='push':request['file']=read_import(request.pop('path'),MAX_PLAINTEXT)
        response=operate(request)
        if args and request['operation']=='pull':response['path']=save_export(response.pop('file'))
    except CloudError as e:response={'ok':False,'reason':e.reason}
    except (OSError,ValueError,UnicodeError,RecursionError,TypeError):response={'ok':False,'reason':'io'}
    print(json.dumps(response,ensure_ascii=False));return 0 if response['ok'] else 1
if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
