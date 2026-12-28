import test from 'node:test';
import assert from 'node:assert/strict';
import { defaults, parseDocument } from '../../quickshell/logic/config.mjs';
import { planTemplate, templateFor, templates } from '../../quickshell/logic/store-templates.mjs';

const normalized = () => Object.fromEntries(['interface','theme'].map(name => [name, parseDocument(name, JSON.stringify(defaults[name])).value]));
test('templates act only on their declared settings and preserve unrelated user config', () => {
  const docs = normalized();
  docs.interface.notificationRules = {example:"quiet"};
  docs.interface.focusScreenShare = false;
  docs.interface.focusFullscreen = false;
  docs.interface.focusSummary = false;
  docs.theme.reducedMotion = false;
  docs.theme.blur = true;
  for (const template of templates) {
    const plan = planTemplate(template.id, docs);
    assert.equal(plan.ok, true, template.id);
    assert.equal(plan.changed, true);
    assert.equal(plan.before, docs[template.document]);
    const changedKeys = Object.keys(plan.after).filter(k=>JSON.stringify(plan.before[k])!==JSON.stringify(plan.after[k]));
    assert.ok(changedKeys.every(k=>Object.hasOwn(template.settings,k)));
    for (const [k,v] of Object.entries(template.settings)) assert.equal(plan.after[k],v);
    assert.equal(planTemplate(template.id, {...docs,[template.document]:plan.after}).changed,false);
  }
});
test('only frozen in-tree IDs select templates; remote payloads cannot choose action or override settings', () => {
  assert.equal(templates.length, 2);
  for (const id of [null, {}, ['pentad.low-motion'], 'constructor', 'evil.workflow', {id:'pentad.low-motion', settings:{command:'bad'}}]) {
    assert.equal(templateFor(id), null);
    assert.equal(planTemplate(id, normalized()).ok, false);
  }
  assert.throws(()=>templates[0].settings.focusFullscreen=false);
  assert.equal(planTemplate('pentad.low-motion', {theme:{...defaults.theme, unknown:'must not be lost'}}).after.unknown,'must not be lost');
});
