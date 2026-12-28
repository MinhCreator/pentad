// Data-only Studio card contract. No imports, executable fields, URLs or capabilities.
export const maxBytes = 16 * 1024;
const exact = (v, keys) => v !== null && typeof v === 'object' && !Array.isArray(v)
  && Object.keys(v).length === keys.length && keys.every(k => Object.prototype.hasOwnProperty.call(v, k));
const clean = (v, max) => typeof v === 'string' && v.length >= 1 && v.length <= max && v.trim() === v
  && !/[<>\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(v) && utf8(v);
function utf8(v) { try { encodeURIComponent(v); return true; } catch (_) { return false; } }
const versionPattern = /^(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,2})$/;
const idPattern = /^studio\.[a-z][a-z0-9-]{0,47}$/;
const invalid = reason => ({ok:false,reason});
function validBlock(b) {
  if (!b || typeof b !== 'object' || Array.isArray(b)) return false;
  if (b.type === 'text') return exact(b,['type','text','style']) && clean(b.text,96) && ['title','body','caption'].includes(b.style);
  if (b.type === 'clock') return exact(b,['type','format']) && ['24h','12h'].includes(b.format);
  if (b.type === 'date') return exact(b,['type','format']) && ['short','long'].includes(b.format);
  if (b.type === 'meter') return exact(b,['type','label','value']) && clean(b.label,48) && Number.isInteger(b.value) && b.value >= 0 && b.value <= 100;
  return false;
}
export function parseStudioCard(value) {
  let raw;
  try { raw=typeof value==='string'?value:JSON.stringify(value); if (typeof raw!=='string'||unescape(encodeURIComponent(raw)).length>maxBytes) return invalid('too-large'); value=JSON.parse(raw); }
  catch (_) { return invalid('invalid-card'); }
  if (!exact(value,['format','version','manifest','design']) || value.format!=='pentad-studio-card'||value.version!==1) return invalid('unsupported-card');
  const m=value.manifest,d=value.design;
  if (!exact(m,['id','name','version','apiVersion']) || typeof m.id!=='string'||!idPattern.test(m.id)||!clean(m.name,64)||typeof m.version!=='string'||!versionPattern.test(m.version)||m.apiVersion!==1) return invalid('invalid-manifest');
  if (!exact(d,['accent','align','density','blocks'])||typeof d.accent!=='string'||!/^#[0-9a-fA-F]{6}$/.test(d.accent)||!['start','center'].includes(d.align)||!['compact','comfortable'].includes(d.density)||!Array.isArray(d.blocks)||d.blocks.length<1||d.blocks.length>6||!d.blocks.every(validBlock)) return invalid('invalid-design');
  return {ok:true,file:value};
}
export const starterCard = Object.freeze({format:'pentad-studio-card',version:1,manifest:Object.freeze({id:'studio.first-card',name:'First card',version:'1.0.0',apiVersion:1}),design:Object.freeze({accent:'#869677',align:'start',density:'comfortable',blocks:Object.freeze([Object.freeze({type:'text',text:'Good morning',style:'title'}),Object.freeze({type:'clock',format:'24h'}),Object.freeze({type:'date',format:'long'})])})});
