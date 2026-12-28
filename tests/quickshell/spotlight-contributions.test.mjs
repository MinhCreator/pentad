import test from 'node:test';
import assert from 'node:assert/strict';
import { rowsFor, sameOffer, contextFor, confirmGamepadChoice } from '../../quickshell/logic/spotlight-contributions.mjs';
import { searchFileEntries, searchIndexedApps } from '../../quickshell/logic/spotlight-providers.mjs';

const revision = 'a'.repeat(64);
const app = searchIndexedApps('notes', [{ id: 'org.example.Notes.desktop', name: 'Notes', exec: 'must-not-leak', comment: 'private' }])[0];
const file = searchFileEntries('plan', [{ path: '/home/example/plan.txt', name: 'plan.txt', folder: '/home/example' }])[0];
const action = (ownerId = 'example.helper', props = {}) => ({ ownerId, actionId: 'describe', title: 'Inspect',
  icon: 'info', revision, fields: [], ...props });
function fixture(list, over = {}) {
  const calls = [];
  const registry = { actionsFor(...args) { calls.push(args); return list; }, invokeAction() { assert.fail('listing must not invoke'); } };
  return { calls, opts: { active: true, profileEnabled: true, profileRevision: 'route-1', token: { session: 2, revision: 7 },
    text: s => s, registry, ...over } };
}

test('the route picker is one native contribution; owner order and shortcuts cannot be hijacked', () => {
  const { calls, opts } = fixture([action('widget.z'), action('example.a', { shortcut: 'Enter', priority: -100, glyph: 'file:///bad' })]);
  const rows = rowsFor(app, opts);
  assert.deepEqual(calls, [['spotlight.result', 'app']]);
  assert.deepEqual(rows.map(x => x.id), ['launch-profiles','extension:example.a/describe','extension:widget.z/describe']);
  assert.deepEqual(rows.map(x => x.shortcut), ['Ctrl+Shift+Enter','','']);
  assert.equal(rows[1].glyph, 'extension-symbolic.svg');
  assert.equal(rowsFor(app, { ...opts, registry: null }).length, 1);
  assert.deepEqual(rowsFor(app, { ...opts, profileEnabled: false }).map(x => x.id), rows.slice(1).map(x => x.id));
  assert.deepEqual(rowsFor(app, { ...opts, active: false }), []);
  assert.equal(calls.length, 2);
});

test('one invocation may export only the declared selected value or the kind, never the full result', () => {
  for (const [result, kind, key, value] of [[app,'app','desktopId',app.actions[0].data.desktopId],[file,'file','path',file.preview.path]]) {
    const { opts, calls } = fixture([action('widget.empty'), action('example.details', { fields: [key] })]);
    const rows = rowsFor(result, opts).filter(x => x.ownerId);
    assert.deepEqual(calls, [['spotlight.result', kind]]);
    assert.deepEqual(contextFor(rows[0], result), { kind, [key]: value });
    assert.deepEqual(contextFor(rows[1], result), { kind });
    assert.equal(contextFor(rows[0], kind === 'file' ? app : file), null);
  }
  assert.equal(contextFor({ fields: [], id:'launch-profiles' }, app), null);
});

test('unsupported categories, forged paths and desktop targets cannot discover or invoke extensions', () => {
  const { opts, calls } = fixture([action()]);
  for (const result of [null, { ...file, category:'clipboard' }, { ...app, category:'source' },
    { ...app, id:'app-other.desktop' }, { ...app, actions:[{id:'exec',data:{desktopId:'org.example.Notes.desktop'}}] },
    { ...file, preview:{...file.preview, path:'/etc/other'} }, { ...file, preview:{...file.preview, kind:'folder'} },
    { ...file, actions:[{id:'open-file',data:{path:'//remote'}}] }]) {
    assert.deepEqual(rowsFor(result, opts), []);
    assert.equal(contextFor({ ownerId:'example.helper',fields:[] }, result), null);
  }
  assert.deepEqual(calls, []);
});

test('bad metadata or ambiguous owner actions cannot be rendered or silently picked', () => {
  const { opts } = fixture([action('duplicate'), action('duplicate'), action('bad name'), action('example.bad', { title:'fake\u202elabel' }),
    action('example.bad', { fields:['path'] }), action('example.bad', { fields:['desktopId','exec'] }),
    action('example.bad', { revision:'wrong' }), action('example.good', { icon:'https://remote/x' })]);
  const rows = rowsFor(app, opts);
  assert.deepEqual(rows.map(x => x.id), ['launch-profiles','extension:example.good/describe']);
  assert.equal(rows[1].glyph, 'extension-symbolic.svg');
});

test('offers are bound to owner, manifest, surface result, permitted fields and session revision', () => {
  const { opts } = fixture([action()]);
  const old = rowsFor(app, opts)[1];
  assert.ok(sameOffer(old, rowsFor(app, opts)[1]));
  for (const change of [{ revision:'b'.repeat(64) }, { stamp:'different row' }, { ownerId:'another' },
    { fields:['desktopId'] }, { id:'launch-profiles' }, { glyph:'tools/tag-symbolic.svg' }, { label:'new' }])
    assert.equal(sameOffer(old, { ...old, ...change }), false);
  assert.equal(sameOffer(old, rowsFor(app, { ...opts, token:{session:3,revision:7} })[1]), false);
  assert.equal(sameOffer(old, rowsFor(app, { ...opts, token:{session:2,revision:8} })[1]), false);
  assert.equal(sameOffer(rowsFor(app, opts)[0], rowsFor(app, { ...opts, profileRevision:'new' })[0]), false);
});

test('controller confirm honours the active action/picker and does not launch a fallback app', () => {
  const calls = [];
  const host = { visible:true, page:'actions', actionIndex:0, actions:[{id:'extension:example/note'}], launchRows:[{id:'vpn'}],
    chooseMenuAction: row=>calls.push(row.id), chooseLaunchProfile: id=>calls.push(id), launchProfileSettings: ()=>calls.push('settings'),
    activate: ()=>calls.push('ordinary') };
  confirmGamepadChoice(host);
  host.page='launch-profiles';host.launchProfilesLoading=true;confirmGamepadChoice(host);
  host.launchProfilesLoading=false;confirmGamepadChoice(host);
  host.actionIndex=1;confirmGamepadChoice(host);
  host.page='results';confirmGamepadChoice(host);
  host.pending=true;confirmGamepadChoice(host);
  assert.deepEqual(calls,['extension:example/note','vpn','settings','ordinary']);
});
