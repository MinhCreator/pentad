import {parseStudioCard} from './studio-card-contract.mjs';
import {buildPlacement} from './settings-widget-flow.mjs';
import {sectionEntries,sectionLimit} from './layout-edit.mjs';
import {parseDocument} from './config.mjs';
import {validateSettings} from './plugin-manifest.mjs';
import {sameValue} from './change-journal.mjs';
export const moduleId='pentad.studio-card';
export const zone='right-menu';
// Import is append-only. Multiple cards use separate local placement instance IDs; no package install.
export function planStudioCard(layout,catalog,file) {
  const parsed=parseStudioCard(file); if(!parsed.ok)return parsed;
  const entry=catalog?.[moduleId];
  if(!entry?.builtin || entry.manifest?.id!==moduleId || !layout || !Array.isArray(layout.widgets)) return {ok:false,reason:'unavailable'};
  if(sectionEntries(layout.widgets,catalog,zone).length>=sectionLimit) return {ok:false,reason:'section-full'};
  // Append after existing entries without rewriting their order keys.
  const settings={designJson:JSON.stringify(parsed.file),'_order_right-menu':sectionLimit};
  if (!validateSettings(entry.manifest,settings).ok) return {ok:false,reason:'unavailable'};
  const placement=buildPlacement({moduleId,slot:'sidebar-right',settings,existing:layout.widgets.map(w=>w.instanceId)});
  const checked=parseDocument('layout',JSON.stringify(Object.assign({},layout,{widgets:layout.widgets.concat([placement])})));
  if(!checked.ok || !sameValue(checked.value.widgets.slice(0,-1),layout.widgets) || !sameValue(checked.value.widgets[checked.value.widgets.length-1],placement)) return {ok:false,reason:'layout-mismatch'};
  if(!sectionEntries(checked.value.widgets,catalog,zone).some(w=>w.instanceId===placement.instanceId)) return {ok:false,reason:'layout-mismatch'};
  return {ok:true,file:parsed.file,next:checked.value,instanceId:placement.instanceId};
}
