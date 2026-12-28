import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { actionScope, backgroundScope, itemStatus, grantError } from '../../quickshell/logic/extension-permissions-ui.mjs';
import { pages } from '../../quickshell/logic/settings-catalog.mjs';
import { search } from '../../quickshell/logic/settings-search.mjs';
import { english } from '../../quickshell/logic/i18n.mjs';
const t = english.text;
const uk = JSON.parse(readFileSync(new URL('../../quickshell/catalogs/uk.json', import.meta.url))).messages;

test('an installed action discloses only its own requested target and data', () => {
    assert.equal(actionScope({ kinds: ['app'], fields: ['desktopId'] }, t).text, 'Apps · Shares the selected app ID when used.');
    assert.equal(actionScope({ kinds: ['file'], fields: ['path'] }, t).text, 'Files · Shares the selected file path when used.');
    assert.match(actionScope({ kinds: ['file', 'app'], fields: [] }, t).text, /Apps and files · Shares only the result type/);
});

test('unsupported scopes fail closed rather than promising no data for unknown fields', () => {
    for (const action of [null, {}, { kinds: [], fields: [] }, { kinds: ['audio'], fields: [] }, { kinds: ['app', 'file'], fields: ['path', 'desktopId'] },
        { kinds: ['file'], fields: ['clipboard'] }, { kinds: ['app'], fields: ['path'] }, { kinds: ['file'], fields: ['desktopId'] }])
        assert.equal(actionScope(action, t).known, false);
    assert.equal(backgroundScope({}, t).known, false);
    assert.equal(backgroundScope({ intervalSeconds: 0 }, t).known, false);
});

test('the separate background scope states its cadence and lack of selection', () => {
    for (const [seconds, interval] of [[75, '75 s'], [600, '10 min'], [3600, '1 h']])
        assert.equal(backgroundScope({ intervalSeconds: seconds }, t).text, 'Every ' + interval + '. No Spotlight selection is shared.');
});

test('changed, missing and invalid packages and unsuccessful grants have actionable localized states', () => {
    for (const reason of ['changed', 'invalid', 'missing'])
        assert.ok(uk[itemStatus({ available: false, reason }, t)]);
    assert.ok(uk[itemStatus({ available: true, ownerId: 'clock', revision: '' }, t)]);
    assert.equal(itemStatus({ available: true, ownerId: 'clock', revision: 'r' }, t), '');
    for (const reason of ['changed', 'missing', 'invalid', 'denied', 'unavailable', 'busy', 'io', 'cancelled', 'timeout', 'unrecognized'])
        assert.ok(uk[grantError(reason, t)]);
});

test('Settings › Store › Extensions is searchable independently of widget placement and the online store', () => {
    const store = pages.find(p => p.id === 'catalog');
    assert.equal(store.tabs[0].id, 'discover');
    assert.deepEqual(store.sections.filter(s => s.tab === 'extensions').flatMap(s => s.items.map(i => [i.key, i.panel])),
        [['installedExtensions', 'extensions']]);
    const target = search(pages, 'background permission').find(hit => hit.key === 'installedExtensions');
    assert.equal(target?.pageId, 'catalog');
    assert.equal(target?.tabId, 'extensions');
});
