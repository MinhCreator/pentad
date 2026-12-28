import test from 'node:test';import assert from 'node:assert/strict';import {readdirSync,readFileSync} from 'node:fs';import {spawnSync} from 'node:child_process';
import {defaults,parseDocument} from '../../quickshell/logic/config.mjs';import {exportDesktop,parseDesktop} from '../../quickshell/logic/desktop-share.mjs';
const catalog={};for(const n of readdirSync(new URL('../../quickshell/widgets',import.meta.url))){const m=JSON.parse(readFileSync(new URL('../../quickshell/widgets/'+n+'/manifest.json',import.meta.url)));catalog[m.id]={manifest:m,builtin:true};}
const root=new URL('../..',import.meta.url).pathname;
function py(file){const r=spawnSync('python3',['-I','-c',`import sys,json;sys.path.append(${JSON.stringify(root+'/tools')});import pentad_cloud as c;\ntry: print(json.dumps(c.portable(json.load(sys.stdin))))\nexcept c.CloudError: sys.exit(1)`],{input:JSON.stringify(file),encoding:'utf8'});return r.status===0?JSON.parse(r.stdout):null;}
test('Cloud independent Python allowlist matches actual JS Desktop exports and rejects private fields',()=>{
 const doc={theme:defaults.theme,layout:parseDocument('layout',JSON.stringify(defaults.layout)).value};const result=exportDesktop(doc,catalog,'My private path');assert.ok(result.ok);
 const normalized=py(result.file);assert.deepEqual(normalized,{...result.file,name:'Synced desktop'});assert.ok(parseDesktop(normalized).ok);
 for(const edit of [f=>f.theme.fontFamily='/home/user/private',f=>f.layout.zones.left[0].settings={token:'secret'},f=>f.layout.zones.left.push({moduleId:'unknown.widget'}),f=>f.layout.barHeight=true,f=>f.layout.zones.left[0].frame.margin=3,f=>f.privateData='x']){const f=structuredClone(result.file);edit(f);assert.equal(parseDesktop(f).ok,false);assert.equal(py(f),null);}
});
