import { test } from 'node:test';
import assert from 'node:assert/strict';
import { choices, activeProvider } from '../../quickshell/logic/voice-typing.mjs';
import { pages } from '../../quickshell/logic/settings-catalog.mjs';
import { search } from '../../quickshell/logic/settings-search.mjs';

test('voice typing recommends by desktop only when known', () => {
  for (const desktop of ['Hyprland', 'sway', 'niri', 'river']) {
    assert.equal(choices({ desktop })[0].id, 'voxtype');
  }
  assert.equal(choices({ desktop: 'KDE:Plasma' })[0].id, 'handy');
  for (const status of [null, { ok: false }, { desktop: 'unknown' }])
    assert.ok(choices(status).every(app => !app.recommended && !app.installed));
});

test('installed apps and the explicit chat choice take precedence and recover after removal', () => {
  const status = { desktop: 'niri', installed: ['handy'] };
  assert.equal(choices(status)[0].id, 'handy');
  status.installed.push('voxtype');
  assert.equal(choices(status)[0].id, 'voxtype');
  assert.equal(choices(status, 'handy')[0].id, 'handy');
  status.installed.shift();
  assert.equal(choices(status, 'handy')[0].id, 'voxtype');
});

test('voice app names and dictation search open the voice tab', () => {
  for (const query of ['Handy', 'Voxtype', 'dictation', 'speech to text']) {
    const hit = search(pages, query).find(item => item.key === 'inputVoice');
    assert.equal(hit.pageId, 'input');
    assert.equal(hit.tabId, 'voice');
  }
});

test('automatic provider chooses only available apps; explicit unavailable and off never fallback', () => {
  const status = { ok: true, desktop: 'niri', installed: ['handy','voxtype'],
    providers: { handy: { state: 'available' }, voxtype: { state: 'daemon-stopped' } } };
  assert.equal(activeProvider(status, 'auto'), 'handy');
  assert.equal(activeProvider(status, 'voxtype'), '');
  assert.equal(activeProvider(status, 'off'), '');
  assert.equal(activeProvider(status, 'handy'), 'handy');
  status.providers.voxtype.state = 'available';
  assert.equal(activeProvider(status, 'auto'), 'voxtype');
  status.ok = false;
  assert.equal(activeProvider(status, 'auto'), '');
});
