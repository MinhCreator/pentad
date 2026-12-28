// Bundled, reviewed settings recipes. The public Git catalog remains v1 and cannot
// introduce a new automation or executable action. Consumers may display this list.
import { parseDocument } from './config.mjs';
import { sameValue } from './change-journal.mjs';

export const templates = Object.freeze([
  Object.freeze({ id: 'pentad.private-presentation', kind: 'automation', name: 'Private presentation',
    summary: 'Hold ordinary notification popups while presenting or sharing your screen.',
    author: 'Pentad', version: '1.0.0', schemaVersion: 1, minPentad: '0.5.0', document: 'interface',
    settings: Object.freeze({ focusScreenShare: true, focusFullscreen: true, focusSummary: true }) }),
  Object.freeze({ id: 'pentad.low-motion', kind: 'automation', name: 'Low motion',
    summary: 'Reduce motion, use smooth transitions and turn off background blur.',
    author: 'Pentad', version: '1.0.0', schemaVersion: 1, minPentad: '0.5.0', document: 'theme',
    settings: Object.freeze({ reducedMotion: true, motionStyle: 'smooth', blur: false }) }),
]);

export const settingLabels = Object.freeze({
  focusScreenShare: 'Do not disturb while sharing your screen', focusFullscreen: 'Do not disturb while fullscreen',
  focusSummary: 'Summarize held notifications', reducedMotion: 'Reduced motion', motionStyle: 'Panel motion', blur: 'Background blur',
});
export const templateFor = id => typeof id === 'string' ? templates.find(item => item.id === id) || null : null;

// Only a known ID may select a bundled recipe. No caller-supplied settings or actions.
export function planTemplate(id, documents) {
  const item = templateFor(id);
  if (!item || !documents || !documents[item.document]) return { ok: false, reason: 'unavailable' };
  const before = documents[item.document];
  const next = Object.assign({}, before, item.settings);
  const parsed = parseDocument(item.document, JSON.stringify(next));
  if (!parsed.ok || Object.keys(parsed.value).some(key => !(key in item.settings) && !sameValue(parsed.value[key], before[key]))
      || Object.keys(before).some(key => !(key in parsed.value))) return { ok: false, reason: 'invalid' };
  const changes = Object.keys(item.settings).map(key => ({ key, label: settingLabels[key], before: before[key], after: parsed.value[key] }));
  return { ok: true, document: item.document, before, after: parsed.value, changes, changed: changes.some(row => row.before !== row.after) };
}
