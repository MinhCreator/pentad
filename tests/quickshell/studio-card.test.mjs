import test from 'node:test';import assert from 'node:assert/strict';import {readdirSync,readFileSync} from 'node:fs';
import {parseStudioCard,starterCard} from '../../quickshell/logic/studio-card-contract.mjs';import {planStudioCard} from '../../quickshell/logic/studio-card.mjs';import {defaults,parseDocument} from '../../quickshell/logic/config.mjs';import {sectionEntries} from '../../quickshell/logic/layout-edit.mjs';import {exportLayout} from '../../quickshell/logic/layout-share.mjs';import {exportDesktop,planDesktop} from '../../quickshell/logic/desktop-share.mjs';
import Ajv from 'ajv';
const catalog={};for(const n of readdirSync(new URL('../../quickshell/widgets/',import.meta.url))){const m=JSON.parse(readFileSync(new URL(`../../quickshell/widgets/${n}/manifest.json`,import.meta.url)));catalog[m.id]={manifest:m,builtin:true};}
const layout=()=>parseDocument('layout',JSON.stringify(defaults.layout)).value;
test('frozen Studio schema rejects scripts, URLs as properties, invalid blocks and oversized inputs',()=>{
 assert.ok(parseStudioCard(starterCard).ok);const cases=[f=>f.manifest.entry='View.qml', f=>f.manifest.id='pentad.clock',f=>f.manifest.version='01.0.0',f=>f.design.blocks.push({type:'url',href:'https://example.org'}),f=>f.design.blocks[0].text='<img>',f=>f.design.blocks[0].text='\u202eabc',f=>f.design.blocks[0].text='\ud800',f=>f.design.blocks[0].text='x'.repeat(97),f=>f.design.blocks[0].command='sh',f=>f.design.blocks.push({type:'meter',label:'Manual',value:101}),f=>f.design.accent='url(https://example.org)', f=>f.design.blocks=Array(7).fill({type:'clock',format:'24h'}),f=>f.design.blocks[0].text='x'.repeat(20*1024)];
 for(const edit of cases){const f=structuredClone(starterCard);edit(f);assert.equal(parseStudioCard(f).ok,false,JSON.stringify(f).slice(0,200));}
 assert.equal(parseStudioCard('{"format":"pentad-studio-card",').ok,false);
});
test('real catalog append creates unique bounded right-menu placements and preserves every other record',()=>{
 const initial=layout(),before=JSON.stringify(initial);const first=planStudioCard(initial,catalog,starterCard);assert.equal(first.ok,true,first.reason);assert.equal(JSON.stringify(initial),before);
 const second=planStudioCard(first.next,catalog,starterCard);assert.equal(second.ok,true,second.reason);assert.notEqual(first.instanceId,second.instanceId);assert.deepEqual(second.next.widgets.slice(0,-1),first.next.widgets);
 assert.equal(sectionEntries(second.next.widgets,catalog,'right-menu').filter(w=>w.moduleId==='pentad.studio-card').length,2);
 const spoof={...catalog,'pentad.studio-card':{...catalog['pentad.studio-card'],builtin:false}};assert.equal(planStudioCard(initial,spoof,starterCard).ok,false);
 let result=second;while(result.ok)result=planStudioCard(result.next,catalog,starterCard);assert.equal(result.reason,'section-full');
 const design=structuredClone(starterCard);design.design.blocks[0].text='Private local text';const placed=planStudioCard(initial,catalog,design);assert.ok(placed.ok);
 assert.ok(!JSON.stringify(exportLayout(placed.next,catalog,[],{withSettings:true})).includes('Private local text'));
 const publicFile=exportDesktop({layout:placed.next,theme:defaults.theme},catalog).file;
 assert.ok(!JSON.stringify(publicFile).includes('Private local text'));
 const resultPlan=planDesktop({layout:placed.next,theme:defaults.theme},catalog,publicFile,['Geist']);assert.ok(resultPlan.ok,resultPlan.reason);
 assert.deepEqual(resultPlan.next.layout.widgets.find(w=>w.instanceId===placed.instanceId),placed.next.widgets.find(w=>w.instanceId===placed.instanceId));
});

test('public schema and native runtime accept the same starter and all four supported block kinds',()=>{
 const schema=JSON.parse(readFileSync(new URL('../../packages/studio/v1/card.schema.json',import.meta.url)));const valid=new Ajv().compile(schema);const f=structuredClone(starterCard);f.design.blocks.push({type:'meter',label:'Manual',value:42});assert.ok(valid(f),JSON.stringify(valid.errors));assert.ok(parseStudioCard(f).ok);f.design.blocks[0].url='https://invalid.test';assert.equal(valid(f),false);assert.equal(parseStudioCard(f).ok,false);
});
