#!/usr/bin/env node
// Developer-only, local metadata/byte inspection. Never loads or executes widget code.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';

if (Number(process.versions.node.split('.')[0]) < 20) { console.error('Pentad SDK requires Node.js 20+'); process.exit(1); }
const here=path.dirname(fileURLToPath(import.meta.url));
const root=fs.existsSync(path.join(here,'../logic/plugin-manifest.mjs'))?path.resolve(here,'..'):path.resolve(here,'../quickshell');
const packages=fs.existsSync(path.join(root,'packages/widget-api/v1'))?path.join(root,'packages'):path.resolve(root,'../packages');
const {validateManifest,validateSettings}=await import(pathToFileURL(path.join(root,'logic/plugin-manifest.mjs')));
const {parseStudioCard,starterCard,maxBytes:studioLimit}=await import(pathToFileURL(path.join(root,'logic/studio-card-contract.mjs')));
const MAX_FILE=5*1024*1024,MAX_TREE=20*1024*1024,MAX_FILES=2000,MAX_MANIFEST=256*1024;
const MAX_TAR=MAX_TREE+MAX_FILES*1024+1024;
const fail=message=>{throw new Error(message)};
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
const json=value=>JSON.stringify(value,null,2)+'\n';
const strictText=bytes=>new TextDecoder('utf-8',{fatal:true}).decode(bytes);
const namePattern=/^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$/;
const cleanName=v=>typeof v==='string'&&v.trim()===v&&v.length>0&&v.length<=64&&!/[<>\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(v);

// Parse strictly and reject duplicate object keys (including escaped equivalents). JSON.parse
// verifies syntax, the scanner only walks tokens; depth is bounded and no evaluation occurs.
export function strictJson(bytes,limit=MAX_MANIFEST) {
  if(bytes.length>limit)fail('JSON exceeds the allowed size');
  const text=strictText(bytes);const result=JSON.parse(text);let i=0;
  const ws=()=>{while(/[\x20\t\r\n]/.test(text[i]||''))i++;};
  function string(){const start=i++;while(i<text.length){const c=text[i++];if(c==='\\')i++;else if(c==='"')return JSON.parse(text.slice(start,i));}fail('Unterminated JSON string');}
  function value(depth){if(depth>64)fail('JSON nesting is too deep');ws();const c=text[i];
    if(c==='"'){string();return;}
    if(c==='{'){i++;ws();const keys=new Set();if(text[i]==='}'){i++;return;}while(true){ws();const key=string();if(keys.has(key))fail('Duplicate JSON key');keys.add(key);ws();i++;value(depth+1);ws();if(text[i++]==='}')return;}}
    if(c==='['){i++;ws();if(text[i]===']'){i++;return;}while(true){value(depth+1);ws();if(text[i++]===']')return;}}
    while(i<text.length&&!/[\x20\t\r\n,\]}]/.test(text[i]))i++;
  }
  value(0);return result;
}
function readRegular(file,limit){
  const before=fs.lstatSync(file);if(!before.isFile()||before.isSymbolicLink()||before.nlink!==1||before.size>limit)fail('Not a bounded regular file');
  const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try{const check=fs.fstatSync(fd);if(!check.isFile()||check.nlink!==1||check.ino!==before.ino||check.dev!==before.dev||check.size>limit)fail('File changed during scan');
    const buffer=Buffer.alloc(check.size+1);let offset=0;while(offset<buffer.length){const n=fs.readSync(fd,buffer,offset,buffer.length-offset,null);if(!n)break;offset+=n;}
    if(offset!==check.size||fs.fstatSync(fd).mtimeMs!==check.mtimeMs)fail('File changed during scan');return buffer.subarray(0,offset);
  }finally{fs.closeSync(fd);}
}
const safeRel=file=>typeof file==='string'&&Buffer.byteLength(file)<=100&&file.split('/').every(part=>/^[A-Za-z0-9._+-]+$/.test(part)&&!['.','..','.git'].includes(part)&&!part.startsWith('.'));
const privateName=file=>/(?:^|\/)(?:\.env(?:\.|$)|id_(?:rsa|ed25519|ecdsa)(?:\.|$)|credentials(?:\.|$)|secrets(?:\.|$))|\.(?:pem|key|p12|pfx)$/i.test(file);
function assertPath(file){if(!safeRel(file)||privateName(file))fail('Unsupported or sensitive package path');}
function scanDirectory(folder){
  const map=new Map();let total=0,dirs=0;const top=fs.lstatSync(folder);if(!top.isDirectory()||top.isSymbolicLink())fail('Choose a real widget directory');
  function visit(base,relative,depth){if(depth>12||++dirs>MAX_FILES)fail('Folder nesting or count exceeds limits');for(const name of fs.readdirSync(base).sort()){
    const rel=relative?relative+'/'+name:name;if(!relative&&name==='.git')continue;
    assertPath(rel);const file=path.join(base,name),st=fs.lstatSync(file);if(st.isSymbolicLink())fail('Symbolic links are not allowed');
    if(st.isDirectory()){visit(file,rel,depth+1);continue;}
    if(map.size>=MAX_FILES)fail('Too many files');const data=readRegular(file,rel==='manifest.json'?MAX_MANIFEST:MAX_FILE);total+=data.length;if(total>MAX_TREE)fail('Package exceeds 20 MiB');
    map.set(rel,{data,mode:st.mode&0o111?0o755:0o644});
  }}visit(folder,'',0);return map;
}
function widgetReport(files){
  const item=files.get('manifest.json');if(!item)fail('Missing manifest.json');const m=strictJson(item.data);
  const checked=validateManifest(m,{requirePentads:true});if(!checked.ok)fail(checked.errors.join('; '));
  if(m.id==='pentad'||m.id.startsWith('pentad.'))fail('Built-in widget ID is reserved');
  const settings=validateSettings(m,{});if(!settings.ok)fail(settings.errors.join('; '));
  for(const entry of [m.entry,m.controller].filter(Boolean)){assertPath(entry);if(!files.has(entry))fail('Declared QML entry is missing');}
  const requiredLocal=[];
  if(m.contributes){
    const worker=m.contributes.worker;assertPath(worker);
    if(!files.get(worker)?.data.length)fail('Declared extension worker is missing or empty');
  }
  for(const item of m.spotlight?.sources||[]){const command=item.list[0];if(command.startsWith('./'))requiredLocal.push(command.slice(2));if(item.icon?.startsWith('./'))requiredLocal.push(item.icon.slice(2));}
  for(const file of requiredLocal){assertPath(file);if(!files.has(file))fail('Declared Spotlight helper or icon is missing');}
  return {ok:true,kind:m.kind==='extension'?'extension':'widget',apiVersion:m.apiVersion,id:m.id,name:m.name,version:m.version,
    entry:m.entry,controller:m.controller||null,allowedSlots:m.allowedSlots,pentads:m.pentads,cardSizes:m.cardSizes||[],
    settingsKeys:(m.settingsFields||[]).map(field=>field.key),capabilities:m.capabilities||[],credentials:Object.keys(m.credentials||{}),
    requires:m.requires||[],toolExecution:m.tool?.execution||null,spotlightSources:(m.spotlight?.sources||[]).map(s=>s.id),
    contributions:m.contributes?{worker:m.contributes.worker,actions:m.contributes.hooks?.['spotlight.result']||[],background:m.contributes.background||null}:null,
    files:[...files.entries()].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([name,item])=>({name,bytes:item.data.length,sha256:digest(item.data)})),
    review:m.kind==='extension'?'Metadata and file tree only. Worker was NOT executed. Actions and background require separate grants; trusted user code, not a sandbox.':'Metadata and file tree only. QML and helpers were NOT executed. Widgets are unsandboxed; install only trusted reviewed code.'};
}
function studioReport(bytes){const file=strictJson(bytes,studioLimit),result=parseStudioCard(file);if(!result.ok)fail(result.reason);return {ok:true,kind:'studio',apiVersion:file.manifest.apiVersion,id:file.manifest.id,name:file.manifest.name,version:file.manifest.version,formatVersion:file.version,design:file.design,permissions:[],sha256:digest(bytes),review:'Data only; no code or network. Install by explicit Studio card placement.'};}
const round512=n=>Math.ceil(n/512)*512;
const oct=(number,length)=>number.toString(8).padStart(length-1,'0')+'\0';
function tarWrite(files){const chunks=[];for(const [name,item] of [...files.entries()].sort(([a],[b])=>a<b?-1:a>b?1:0)){
  const h=Buffer.alloc(512);h.write(name,0,100,'ascii');h.write(oct(item.mode,8),100,'ascii');h.write(oct(0,8),108,'ascii');h.write(oct(0,8),116,'ascii');h.write(oct(item.data.length,12),124,'ascii');h.write(oct(0,12),136,'ascii');h.fill(32,148,156);h[156]=48;h.write('ustar\0',257,'ascii');h.write('00',263,'ascii');
  const sum=h.reduce((a,b)=>a+b,0);h.write(sum.toString(8).padStart(6,'0')+'\0 ',148,'ascii');chunks.push(h,item.data,Buffer.alloc(round512(item.data.length)-item.data.length));
}chunks.push(Buffer.alloc(1024));return Buffer.concat(chunks);}
function readOct(buffer){const s=buffer.toString('ascii').replace(/[\0 ]+$/,'');if(!/^[0-7]+$/.test(s))fail('Invalid archive number');return parseInt(s,8);}
function tarRead(bytes){
  if(bytes.length>MAX_TAR||bytes.length%512!==0)fail('Invalid bounded SDK tar');
  const files=new Map();let total=0,offset=0;
  while(offset+512<=bytes.length){const h=bytes.subarray(offset,offset+512);offset+=512;if(h.every(b=>b===0)){if(bytes.length-offset<512||!bytes.subarray(offset).every(b=>b===0))fail('Invalid tar ending');return files;}
    if(h[156]!==48||h.subarray(257,263).toString('ascii')!=='ustar\0'||!h.subarray(345,500).every(b=>b===0))fail('Only regular SDK tar entries are accepted');
    const sum=readOct(h.subarray(148,156));const actual=h.reduce((a,b,i)=>a+(i>=148&&i<156?32:b),0);if(sum!==actual)fail('Archive checksum mismatch');
    const nameBytes=h.subarray(0,100);if(nameBytes.some(b=>b>127))fail('Archive names must be ASCII');const name=nameBytes.toString('ascii').replace(/\0+$/,'');assertPath(name);if(files.has(name)||[...files.keys()].some(old=>old.startsWith(name+'/')||name.startsWith(old+'/'))||files.size>=MAX_FILES)fail('Duplicate or too many archive entries');
    const size=readOct(h.subarray(124,136)),mode=readOct(h.subarray(100,108));if(![0o644,0o755].includes(mode)||size>(name==='manifest.json'?MAX_MANIFEST:MAX_FILE)||offset+round512(size)>bytes.length)fail('Invalid archive entry');
    total+=size;if(total>MAX_TREE||!bytes.subarray(offset+size,offset+round512(size)).every(b=>b===0))fail('Archive exceeds limits or has invalid padding');
    files.set(name,{data:bytes.subarray(offset,offset+size),mode});offset+=round512(size);
  }fail('Incomplete archive');
}
function inspect(input){const st=fs.lstatSync(input);if(st.isDirectory()&&!st.isSymbolicLink()){const files=scanDirectory(input);return {report:widgetReport(files),files};}
  if(input.endsWith('.tar')){const bytes=readRegular(input,MAX_TAR),files=tarRead(bytes);return {report:{...widgetReport(files),archiveSha256:digest(bytes)},files};}
  if(input.endsWith('.json')){const bytes=readRegular(input,studioLimit);return {report:studioReport(bytes),bytes};}fail('Choose a widget directory, SDK .tar, or Studio .json');}
function createFile(output,data){let fd;try{fd=fs.openSync(output,'wx',0o600);fs.writeFileSync(fd,data);fs.fsyncSync(fd);}catch(error){if(fd!==undefined){fs.closeSync(fd);fs.unlinkSync(output);fd=undefined;}throw error;}finally{if(fd!==undefined)fs.closeSync(fd);}}
function init(kind,output,id,name){if(!cleanName(name))fail('Name must be 1–64 plain characters');
  if(kind==='studio'){const f=JSON.parse(JSON.stringify(starterCard));f.manifest.id=id;f.manifest.name=name;const checked=parseStudioCard(f);if(!checked.ok)fail(checked.reason);createFile(output,json(f));return {ok:true,kind,id,name,path:output};}
  if(!['widget','extension'].includes(kind)||typeof id!=='string'||id.length>100||!namePattern.test(id)||id==='pentad'||id.startsWith('pentad.'))fail('Use a non-reserved widget or extension ID');
  const entry=kind==='extension'?'worker.py':'View.qml';
  const source=path.join(packages,'widget-api/v1/examples',kind==='extension'?'extension':'greeting');const manifest=strictJson(readRegular(path.join(source,'manifest.json'),MAX_MANIFEST));manifest.id=id;manifest.name=name;
  if(!validateManifest(manifest,{requirePentads:true}).ok)fail('Bundled scaffold invalid');
  fs.mkdirSync(output,{mode:0o700});const created=[];try{for(const [file,data] of [['manifest.json',json(manifest)],[entry,readRegular(path.join(source,entry),MAX_FILE)]]){const destination=path.join(output,file);createFile(destination,data);created.push(destination);}}catch(error){for(const file of created)fs.unlinkSync(file);try{fs.rmdirSync(output);}catch(_){}throw error;}return {ok:true,kind,id,name,path:output};
}
const HELP=`Pentad SDK v1 — developer tools (no running shell required)\n\n  pentad sdk init widget DIR --id example.greeting --name Greeting\n  pentad sdk init extension DIR --id example.hello --name 'Hello extension'\n  pentad sdk init studio FILE --id studio.first-card --name 'First card'\n  pentad sdk validate PATH\n  pentad sdk pack PATH OUTPUT\n  pentad sdk inspect PATH\n\nPATH is a widget/extension folder, SDK .tar or Studio .json. The SDK is local only.\nValidation never executes QML or scripts, installs, extracts, or downloads anything.\nWidget tar is a review artifact, not an installer. Studio pack is canonical JSON.`;
function main(args){const [op,first,second,...rest]=args;if(!op||['help','--help','-h'].includes(op)){console.log(HELP);return;}
  if(op==='init'){if(!first||!second||rest.length!==4||rest[0]!=='--id'||rest[2]!=='--name')fail('Use sdk init KIND PATH --id ID --name NAME');console.log(json(init(first,second,rest[1],rest[3])).trimEnd());return;}
  if(!first||!['validate','inspect','pack'].includes(op)||rest.length||(op==='pack'?!second:second!==undefined))fail('Use pentad sdk help');
  const found=inspect(first);if(op==='pack'){if(fs.lstatSync(first).isDirectory()){const relative=path.relative(path.resolve(first),path.resolve(second));if(!relative||(!relative.startsWith('..'+path.sep)&&relative!=='..'&&!path.isAbsolute(relative)))fail('Pack output must be outside the input directory');}if(found.files&&!second.endsWith('.tar')||found.bytes&&!second.endsWith('.json'))fail('Use .tar for widget packages or .json for Studio cards');
    const output=found.files?tarWrite(found.files):Buffer.from(json(strictJson(found.bytes,studioLimit)));if(found.bytes&&output.length>studioLimit)fail('Canonical Studio card too large');createFile(second,output);console.log(json({ok:true,kind:found.report.kind,path:second,bytes:output.length,sha256:digest(output)}).trimEnd());return;}
  console.log(json(found.report).trimEnd());
}
try{main(process.argv.slice(2));}catch(error){console.error(JSON.stringify({ok:false,reason:error.message}));process.exitCode=1;}
