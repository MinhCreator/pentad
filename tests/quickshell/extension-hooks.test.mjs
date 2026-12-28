import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {validateManifest} from '../../quickshell/logic/plugin-manifest.mjs';
import {actionsFor, projectContext} from '../../quickshell/logic/extension-hooks.mjs';
import {candidatesFrom} from '../../quickshell/logic/widget-sources.mjs';
const Ajv=createRequire(import.meta.url)('ajv');
const data=async path=>JSON.parse(await readFile(new URL('../../packages/widget-api/v1/'+path,import.meta.url)));
const base=await data('examples/extension/manifest.json'),widget=await data('examples/greeting/manifest.json');
const schema=await data('manifest.schema.json');
const v=new Ajv({allErrors:true,strict:false});v.addSchema(schema);
const headless=v.compile(await data('extension.schema.json')), ordinary=v.getSchema(schema.$id);

test('one contribution contract works for a headless extension, or a normally validated v1 widget',()=>{
  assert.equal(validateManifest(base).ok,true);assert.equal(headless(base),true);
  assert.equal(validateManifest(base,{slot:'center'}).ok,false);
  assert.equal(validateManifest(widget).ok,true);assert.equal(ordinary(widget),true);
  // Legacy v1 allowed extra metadata; reserving the headless discriminator must not invalidate unrelated values.
  assert.equal(ordinary({...widget,kind:'my-legacy-metadata'}),true);
  assert.equal(validateManifest({...widget,kind:'my-legacy-metadata'}).ok,true);
  const extended={...widget,contributes:base.contributes};
  assert.equal(validateManifest(extended).ok,true);assert.equal(ordinary(extended),true);
  assert.equal(validateManifest({...extended,entry:'../View.qml'}).ok,false);
  assert.equal(validateManifest({...base,entry:'View.qml'}).ok,false);assert.equal(headless({...base,entry:'View.qml'}),false);
  assert.equal(candidatesFrom({ok:true,widgets:[{path:'',manifest:base}]},{})[0].problem,'');
});
test('unknown hooks cannot declare themselves, script paths cannot name arbitrary executables, grants cannot broaden fields',()=>{
  const mutated=[
    c=>{c.hooks={'other.point':[]}},c=>{c.worker='../wrong.py'},c=>{c.worker='/bin/true'},
    c=>{c.apiVersion=2},c=>{c.worker='worker.sh'},c=>{c.background.intervalSeconds=5},c=>{c.background.intervalSeconds=86401},
    c=>{c.hooks['spotlight.result'][0].fields=['path']},c=>{c.hooks['spotlight.result'][0].title='<b>Hi</b>'},
    c=>{c.hooks['spotlight.result'][0].id='constructor'},c=>{c.hooks['spotlight.result'][0].fields=['query']},
    c=>{c.hooks['spotlight.result'][0].icon='https://invalid.example/icon'},c=>{c.background.command=['other']},
    c=>{c.hooks={};delete c.background}
  ];
  for (const edit of mutated) {const m=structuredClone(base);edit(m.contributes);
    assert.equal(validateManifest(m).ok,false,edit.toString());assert.equal(headless(m),false,edit.toString());}
  const duplicate=structuredClone(base);duplicate.contributes.hooks['spotlight.result'].push(duplicate.contributes.hooks['spotlight.result'][0]);
  assert.equal(validateManifest(duplicate).ok,false);
});
test('read-only action projection never returns unapproved entries, commands, full rows or queries',()=>{
  const a={id:'details',title:'Details',icon:'info',kinds:['app'],fields:['desktopId'],enabled:true};
  const items=[{ownerId:'example.one',title:'One',revision:'a'.repeat(64),available:true,actions:[a,{...a,id:'off',enabled:false}]},
    {ownerId:'example.off',available:false,actions:[a]}];
  for(const [point,kind] of [['spotlight.result','file'],['other.point','app'],['spotlight.result','chat']])
    assert.deepEqual(actionsFor(items,point,kind),[]);
  assert.deepEqual(actionsFor(items,'spotlight.result','app'),[{ownerId:'example.one',ownerName:'One',actionId:'details',title:'Details',icon:'info',revision:'a'.repeat(64),fields:['desktopId']}]);
  assert.deepEqual(projectContext(a,{kind:'app',desktopId:'org.example.Demo.desktop',query:'sensitive',command:['exec']}),{kind:'app',desktopId:'org.example.Demo.desktop'});
  assert.equal(projectContext(a,{kind:'app',desktopId:'../Demo.desktop'}),null);
  assert.equal(projectContext(a,{kind:'file',path:'/home/test'}),null);
  const noFields={...a,fields:[]};
  assert.deepEqual(projectContext(noFields,{kind:'app',desktopId:'example.desktop',path:'x'}),{kind:'app'});
});
