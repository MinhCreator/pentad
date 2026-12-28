// The public desktop format is not a backup. Only these portable appearance values
// leave the machine; widget settings, private paths, installed sources and state never do.
import { parseDocument } from './config.mjs';
import { applyLayout } from './layout-share.mjs';
import { sectionEntries } from './layout-edit.mjs';
import { openZoneIds, sizesForWidget, placeableZones, resolvePlacement } from './pentads.mjs';
import { sameValue } from './change-journal.mjs';

import { format, version, fonts, modules, layoutKeys, parseDesktop, sizeOptions } from './desktop-share-contract.mjs';
export { parseDesktop } from './desktop-share-contract.mjs';
const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
const fail = reason => ({ ok: false, reason });
const fromEntries = entries => {
  const result = {};
  for (const [key, value] of entries) result[key] = value;
  return result;
};
const builtinCatalog = catalog => fromEntries(Object.keys(modules)
  .filter(id => catalog?.[id]?.builtin === true && catalog[id].manifest?.id === id && !catalog[id].manifest.tool)
  .map(id => [id, catalog[id]]));
export const catalogReady = catalog => Object.keys(builtinCatalog(catalog)).length === Object.keys(modules).length;

function publicZone(widgets, catalog, zone) {
  return sectionEntries(widgets || [], catalog, zone).filter(item => own(modules, item.moduleId)
      && catalog[item.moduleId]?.builtin === true).map(entry => {
    const placement = widgets.find(item => item.instanceId === entry.instanceId);
    const resolved = resolvePlacement(catalog[entry.moduleId].manifest, placement.settings, placement.slot);
    const item = { moduleId: entry.moduleId };
    if (sizeOptions(entry.moduleId, zone).includes(entry.size)) item.size = entry.size;
    item.frame = { margin: resolved.margin, padding: resolved.padding, background: resolved.bg };
    return item;
  });
}

export function exportDesktop(documents, catalog, name = 'My desktop') {
  if (!catalogReady(catalog) || !documents?.theme || !documents?.layout) return fail('unavailable');
  const source = documents.theme, layout = documents.layout;
  const theme = { appearance: source.appearance, accent: source.accent, motionStyle: source.motionStyle };
  if (fonts.includes(source.fontFamily)) theme.fontFamily = source.fontFamily;
  const shape = fromEntries(layoutKeys.map(key => [key, layout[key]]));
  shape.zones = fromEntries(openZoneIds.map(zone => [zone, publicZone(layout.widgets, catalog, zone)]));
  return parseDesktop({ format, version, name, theme, layout: shape });
}

// The plan contains private local snapshots, for the service only. Its public summary
// describes only the portable appearance fields and built-in widget positions.
export function planDesktop(documents, catalog, file, installedFonts = []) {
  const parsed = parseDesktop(file);
  if (!parsed.ok) return parsed;
  if (!catalogReady(catalog) || !documents?.theme || !documents?.layout) return fail('unavailable');
  file = parsed.file;
  const localCatalog = builtinCatalog(catalog);
  for (const zone of openZoneIds)
    for (const item of file.layout.zones[zone]) {
      const manifest = localCatalog[item.moduleId]?.manifest;
      if (!manifest || !placeableZones(manifest).includes(zone)) return fail('unavailable-widget');
      if (own(item, 'size') && !sizesForWidget(manifest, zone).includes(item.size)) return fail('invalid-size');
    }
  const theme = Object.assign({}, documents.theme, { appearance: file.theme.appearance,
    accent: file.theme.accent, ownAccent: file.theme.accent, palette: 'own', motionStyle: file.theme.motionStyle });
  const skippedFont = file.theme.fontFamily && !installedFonts.includes(file.theme.fontFamily) ? file.theme.fontFamily : '';
  if (file.theme.fontFamily && !skippedFont) theme.fontFamily = file.theme.fontFamily;
  const proposedLayout = Object.assign({}, documents.layout, fromEntries(layoutKeys.map(key => [key, file.layout[key]])));
  // Never apply external widget sources. Keep external placement records byte-for-byte, even when
  // the existing placement editor adjusts position keys while laying out the built-ins.
  const original = documents.layout.widgets;
  const applied = applyLayout(original, localCatalog, { name: file.name, zones: file.layout.zones, sources: {} });
  proposedLayout.widgets = applied.widgets.map(item => !own(localCatalog, item.moduleId)
    ? original.find(placement => placement.instanceId === item.instanceId) || item : item);
  // Set only the built-in order keys in each slot to the desired order. The
  // general editor may order external placements along with built-ins; retaining
  // their untouched records must not shuffle the imported built-ins among themselves.
  for (const zone of openZoneIds) {
    const entries = sectionEntries(proposedLayout.widgets, catalog, zone);
    const order = new Map(), slotCounts = new Map();
    for (const item of file.layout.zones[zone]) {
      const entry = entries.find(candidate => candidate.moduleId === item.moduleId);
      if (!entry) continue;
      const count = (slotCounts.get(entry.slot) || 0) + 1;
      slotCounts.set(entry.slot, count);
      order.set(entry.instanceId, count);
    }
    proposedLayout.widgets = proposedLayout.widgets.map(item => {
      if (!order.has(item.instanceId)) return item;
      const key = '_order_' + zone;
      return item.settings[key] === order.get(item.instanceId) ? item
        : Object.assign({}, item, { settings: Object.assign({}, item.settings, { [key]: order.get(item.instanceId) }) });
    });
  }
  const next = {};
  for (const [name, candidate] of Object.entries({ theme, layout: proposedLayout })) {
    const checked = parseDocument(name, JSON.stringify(candidate));
    if (!checked.ok) return fail('invalid-' + name);
    next[name] = checked.value;
  }
  // A read-normalized Config document should survive a save without unrelated
  // keys changing. If not, stop rather than broadening the import silently.
  const allowedTheme = ['appearance', 'accent', 'ownAccent', 'palette', 'motionStyle', 'fontFamily'];
  if (Object.keys(documents.theme).some(key => !allowedTheme.includes(key) && !sameValue(documents.theme[key], next.theme[key]))
      || Object.keys(documents.layout).some(key => key !== 'widgets' && !layoutKeys.includes(key)
          && !sameValue(documents.layout[key], next.layout[key]))) return fail('layout-mismatch');
  // Existing slots define the drawing order; do not silently skip a full/unsupported
  // section or conflicting duplicate placement. Preview is a promise about what is applied.
  for (const zone of openZoneIds) {
    const desired = file.layout.zones[zone], actual = publicZone(next.layout.widgets, catalog, zone);
    if (desired.length !== actual.length || desired.some((item, index) => {
      const found = actual[index];
      return item.moduleId !== found.moduleId || (own(item, 'size') && found.size !== item.size)
        || (item.frame && Object.keys(item.frame).some(key => found.frame[key] !== item.frame[key]));
    })) return fail('layout-mismatch');
  }
  if (original.filter(item => !own(localCatalog, item.moduleId)).some(item =>
    !next.layout.widgets.some(after => sameValue(after, item)))) return fail('layout-mismatch');
  const changed = ['layout', 'theme'].filter(name => !sameValue(next[name], documents[name]));
  return { ok: true, next, changed, summary: { name: file.name, theme: file.theme, zones: file.layout.zones,
    barEdge: file.layout.barEdge, barHeight: file.layout.barHeight, layout: file.layout, skippedFont, changed } };
}
