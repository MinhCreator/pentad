import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import {spawnSync} from 'node:child_process';
const repo=path.resolve(import.meta.dirname,'../..');
function fixture(t){const temp=fs.mkdtempSync(path.join(os.tmpdir(),'pentad-sdk-'));t.after(()=>fs.rmSync(temp,{recursive:true,force:true}));const env={...process.env,HOME:temp,XDG_CONFIG_HOME:temp,XDG_STATE_HOME:temp,XDG_CACHE_HOME:temp};const call=(...args)=>{const r=spawnSync(path.join(repo,'scripts/pentad'),['sdk',...args],{env,encoding:'utf8'});return r.status===0?{ok:true,result:JSON.parse(r.stdout)}:{ok:false,error:r.stderr};};return{temp,call};}
test('real launcher scaffolds, validates, packages deterministically and inspects a reviewed widget',t=>{
 const{temp,call}=fixture(t),widget=path.join(temp,'widget'),a=path.join(temp,'a.tar'),b=path.join(temp,'b.tar');
 assert.ok(call('init','widget',widget,'--id','example.sdk','--name','SDK greeting').ok);
 assert.equal(call('init','widget',widget,'--id','example.sdk','--name','SDK greeting').ok,false);
 const validated=call('validate',widget);assert.ok(validated.ok);assert.equal(validated.result.apiVersion,1);assert.equal(validated.result.id,'example.sdk');assert.deepEqual(validated.result.pentads,['right-menu']);assert.ok(validated.result.review.includes('NOT executed'));
 assert.ok(call('pack',widget,a).ok);assert.ok(call('pack',widget,b).ok);assert.deepEqual(fs.readFileSync(a),fs.readFileSync(b));
 assert.equal(call('pack',widget,a).ok,false);assert.equal(call('pack',widget,path.join(widget,'bad.tar')).ok,false);
 const inspected=call('inspect',a);assert.ok(inspected.ok);assert.deepEqual(inspected.result.files,validated.result.files);assert.equal(inspected.result.id,validated.result.id);
 // No QML execution or parser call is performed by validation, even when source is invalid QML.
 fs.writeFileSync(path.join(widget,'View.qml'),'NOT QML');assert.ok(call('validate',widget).ok);
});
test('real launcher rejects duplicate JSON, incompatible widget API and malicious paths without executing source',t=>{
 const{temp,call}=fixture(t),widget=path.join(temp,'widget'),m=path.join(widget,'manifest.json');assert.ok(call('init','widget',widget,'--id','example.sdk','--name','SDK greeting').ok);
 const original=fs.readFileSync(m,'utf8'),manifest=JSON.parse(original);fs.writeFileSync(m,original.replace('"apiVersion": 1','"apiVersion": 1,"apiVersion": 1'));assert.equal(call('validate',widget).ok,false);
 fs.writeFileSync(m,JSON.stringify({...manifest,apiVersion:2}));assert.equal(call('validate',widget).ok,false);
 fs.writeFileSync(m,JSON.stringify({...manifest,entry:'../View.qml'}));assert.equal(call('validate',widget).ok,false);
 fs.writeFileSync(m,JSON.stringify({...manifest,id:'pentad.clock'}));assert.equal(call('validate',widget).ok,false);
 fs.writeFileSync(m,original);fs.symlinkSync(path.join(widget,'View.qml'),path.join(widget,'link.qml'));assert.equal(call('pack',widget,path.join(temp,'link.tar')).ok,false);fs.unlinkSync(path.join(widget,'link.qml'));
 fs.writeFileSync(path.join(widget,'.env'),'TOKEN=dummy');assert.equal(call('pack',widget,path.join(temp,'private.tar')).ok,false);fs.unlinkSync(path.join(widget,'.env'));
 fs.linkSync(path.join(widget,'View.qml'),path.join(widget,'hard.qml'));assert.equal(call('validate',widget).ok,false);
});
test('Studio scaffold validate/pack/inspect produces exact native parser data, hostile fields fail',t=>{
 const{temp,call}=fixture(t),file=path.join(temp,'studio.json'),output=path.join(temp,'packed.json');assert.ok(call('init','studio',file,'--id','studio.sdk','--name','SDK Studio').ok);
 const before=JSON.parse(fs.readFileSync(file,'utf8'));const result=call('validate',file);assert.ok(result.ok);assert.deepEqual(result.result.permissions,[]);
 assert.ok(call('pack',file,output).ok);assert.deepEqual(JSON.parse(fs.readFileSync(output,'utf8')),before);assert.ok(call('inspect',output).ok);
 before.design.blocks[0].command='untrusted';fs.writeFileSync(file,JSON.stringify(before));assert.equal(call('validate',file).ok,false);
});
function checksum(header){header.fill(32,148,156);const sum=header.reduce((a,b)=>a+b,0);header.write(sum.toString(8).padStart(6,'0')+'\0 ',148,'ascii');}
test('SDK tar inspector never extracts and rejects symlinks, traversal, duplicate entries and corrupt checksum',t=>{
 const{temp,call}=fixture(t),widget=path.join(temp,'widget'),tar=path.join(temp,'original.tar');assert.ok(call('init','widget',widget,'--id','example.sdk','--name','Greeting').ok);assert.ok(call('pack',widget,tar).ok);const original=fs.readFileSync(tar);
 const mutations=[b=>{b[156]=50;checksum(b.subarray(0,512));return b;},b=>{b.fill(0,0,100);b.write('../escape.qml',0);checksum(b.subarray(0,512));return b;},b=>{b[0]^=1;return b;},b=>{const size=parseInt(b.subarray(124,136).toString('ascii'),8);const end=512+Math.ceil(size/512)*512;return Buffer.concat([b.subarray(0,end),b]);}];
 for(const [i,edit] of mutations.entries()){const candidate=path.join(temp,`bad${i}.tar`);fs.writeFileSync(candidate,edit(Buffer.from(original)));assert.equal(call('inspect',candidate).ok,false);}
 assert.equal(fs.existsSync(path.join(temp,'escape.qml')),false);
});
