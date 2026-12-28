import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import Ajv from 'ajv';
import { defaults, parseDocument } from '../../quickshell/logic/config.mjs';
import { exportDesktop, planDesktop, parseDesktop } from '../../quickshell/logic/desktop-share.mjs';
import { modules, sizeOptions } from '../../quickshell/logic/desktop-share-contract.mjs';

const catalog = {};
for (const name of readdirSync(new URL('../../quickshell/widgets/', import.meta.url))) {
  const manifest = JSON.parse(readFileSync(new URL('../../quickshell/widgets/' + name + '/manifest.json', import.meta.url)));
  catalog[manifest.id] = { manifest, builtin: true };
}
const fresh = () => ({
  theme: JSON.parse(JSON.stringify(defaults.theme)),
  layout: parseDocument('layout', JSON.stringify(defaults.layout)).value,
});
const exported = (documents = fresh()) => {
  const result = exportDesktop(documents, catalog);
  assert.equal(result.ok, true, result.reason);
  return result.file;
};

test('exports only portable fields from real built-ins; no credentials, locations, private paths or external widget IDs', () => {
  const local = fresh();
  local.theme.savedAccents = ['#ABCDEF'];
  local.theme.fontFamily = 'Private Corp Custom Font';
  local.theme.notificationColors = { 'private-app': '#123456' };
  const chat = local.layout.widgets.find(widget => widget.moduleId === 'pentad.chat');
  chat.settings = { baseUrl: 'https://secret-host.test', credentialRef: 'secret://api', model: 'private-model' };
  const weather = local.layout.widgets.find(widget => widget.moduleId === 'pentad.weather');
  weather.settings = { city: 'Private Address', timezone: 'private-zone', latitude: 13.45, longitude: 34.56 };
  local.layout.barTiles = ['private.desktop'];
  local.layout.trayHidden = ['private-tray'];
  local.layout.widgets.push({ instanceId: 'private-widget-1', moduleId: 'private.widget', enabled: true, slot: 'system', settings: { path: '/home/private/file' } });
  const result = exported(local);
  const json = JSON.stringify(result);
  for (const secret of ['Private Corp', '#ABCDEF', 'private-app', 'secret-host', 'secret://', 'private-model',
    'Private Address', 'private-zone', '13.45', 'private.desktop', 'private-tray', 'private.widget', '/home/private'])
    assert.ok(!json.includes(secret), secret);
  assert.equal(result.theme.fontFamily, undefined);
  assert.equal(result.layout.zones.right.some(item => item.moduleId === 'pentad.clock'), true);
});
test('rejects unknown fields, wrong version, scripts, missing zones, duplicate and unsupported widget values', () => {
  const edits = [
    file => file.version = 2,
    file => file.command = 'sh',
    file => file.theme.fontFamily = '/home/secret/font',
    file => file.theme.accent = 'file:///home/a',
    file => file.layout.barHeight = Infinity,
    file => delete file.layout.zones.center,
    file => file.layout.zones.left.push({ moduleId: 'evil.script' }),
    file => file.layout.zones.left.push({ moduleId: ['pentad.clock'] }),
    file => file.layout.zones.left.push({ moduleId: 'pentad.telemetry' }),
    file => file.layout.zones.center.push({ moduleId: 'pentad.weather' }),
    file => file.layout.zones.left[0].settings = { token: 'secret' },
    file => file.layout.zones.left[0].size = 'full',
    file => file.layout.zones.left[0].frame.margin = 3,
    file => file.name = '<b>\nhi</b>',
  ];
  for (const edit of edits) {
    const file = exported(); edit(file);
    assert.equal(parseDesktop(file).ok, false);
  }
  assert.equal(sizeOptions('pentad.weather', 'left').includes('label'), true);
});
test('preview plans exact real layout, preserves recipient widget settings and accessibility preferences', () => {
  const file = exported();
  file.theme.accent = '#C57AB1';
  file.theme.appearance = 'light';
  file.theme.fontFamily = 'Noto Sans';
  file.layout.barEdge = 'bottom';
  file.layout.zones['right-menu'] = [{ moduleId: 'pentad.weather', frame: { margin: 4 } }];
  file.layout.zones.right = [{ moduleId: 'pentad.clock' }];
  const recipient = fresh();
  recipient.theme.reducedMotion = true;
  recipient.theme.appThemes = false;
  recipient.theme.fontFamily = 'Recipient Font';
  recipient.theme.savedAccents = ['#123456'];
  const weather = recipient.layout.widgets.find(widget => widget.moduleId === 'pentad.weather');
  weather.settings.city = 'Recipient City';
  recipient.layout.barTiles = ['network'];
  const before = JSON.stringify(recipient);
  const plan = planDesktop(recipient, catalog, file, ['Geist']);
  assert.ok(plan.ok, plan.reason);
  assert.equal(JSON.stringify(recipient), before);
  assert.deepEqual(plan.changed, ['layout', 'theme']);
  assert.equal(plan.summary.skippedFont, 'Noto Sans');
  assert.equal(plan.next.theme.fontFamily, 'Recipient Font');
  assert.equal(plan.next.theme.reducedMotion, true);
  assert.equal(plan.next.theme.appThemes, false);
  assert.equal(plan.next.theme.palette, 'own');
  assert.equal(plan.next.theme.ownAccent, '#C57AB1');
  assert.deepEqual(plan.next.theme.savedAccents, recipient.theme.savedAccents);
  assert.deepEqual(plan.next.layout.barTiles, recipient.layout.barTiles);
  assert.equal(plan.next.layout.widgets.find(widget => widget.moduleId === 'pentad.weather').settings.city, 'Recipient City');
  assert.equal(plan.next.layout.barEdge, 'bottom');
  assert.ok(!JSON.stringify(plan.summary).includes('Recipient'));
});
test('keeps installed third-party placements byte-for-byte, never accepts a third-party manifest as a built-in', () => {
  const recipient = fresh();
  const external = { instanceId: 'external-1', moduleId: 'external.test', slot: 'system', enabled: true,
    settings: { _order_right: 4, username: 'local-user' } };
  recipient.layout.widgets.push(external);
  const localCatalog = { ...catalog, 'external.test': { builtin: false, manifest: {
    id: 'external.test', allowedSlots: ['system'], pentads: ['right'], defaults: {},
  } } };
  const file = exported();
  const plan = planDesktop(recipient, localCatalog, file, ['Geist']);
  assert.ok(plan.ok, plan.reason);
  assert.deepEqual(plan.next.layout.widgets.find(w => w.instanceId === external.instanceId), external);
  const spoofed = { ...catalog, 'pentad.clock': { ...catalog['pentad.clock'], builtin: false } };
  assert.equal(planDesktop(recipient, spoofed, file, []).reason, 'unavailable');
});
test('supports valid font and actual display sizes, preserves empty zones and refuses impossible arrangements', () => {
  const file = exported();
  file.theme.fontFamily = 'Geist';
  file.layout.zones.left = [{ moduleId: 'pentad.weather', size: 'full', frame: { background: 'solid' } }];
  file.layout.zones.center = [{ moduleId: 'pentad.player', size: 'XXL' }];
  file.layout.zones.right = [];
  file.layout.zones['right-menu'] = [{ moduleId: 'pentad.telemetry', size: 'tile' }];
  const plan = planDesktop(fresh(), catalog, file, ['Geist']);
  assert.ok(plan.ok, plan.reason);
  const next = exported(plan.next);
  assert.equal(next.layout.zones.left[0].size, 'full');
  assert.equal(next.layout.zones['right-menu'][0].size, 'tile');
  assert.deepEqual(next.layout.zones.right, []);
  const impossible = exported();
  impossible.layout.zones.right = [{ moduleId: 'pentad.clock' }, { moduleId: 'pentad.tools' }];
  assert.equal(planDesktop(fresh(), catalog, impossible, ['Geist']).reason, 'layout-mismatch');
  assert.equal(Object.keys(modules).length, 14);
});

test('public schema and shared runtime both accept an export, reject unexpected and non-string fields', () => {
  const schema = JSON.parse(readFileSync(new URL('../../packages/desktop/v1/desktop.schema.json', import.meta.url)));
  const validate = new Ajv().compile(schema);
  const original = exported();
  assert.ok(validate(original), JSON.stringify(validate.errors));
  for (const edit of [
    file => file.layout.zones.left[0].moduleId = ['pentad.clock'],
    file => file.layout.zones.left[0].size = 'full',
    file => file.layout.zones.left[0].settings = { token: 'secret' },
    file => file.theme.fontFamily = '/home/private/font',
    file => file.theme.accent = 'not-a-color',
    file => file.layout.extra = true,
  ]) {
    const file = structuredClone(original);
    edit(file);
    assert.equal(validate(file), false);
    assert.equal(parseDesktop(file).ok, false);
  }
});
