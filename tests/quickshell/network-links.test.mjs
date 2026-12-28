import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../../quickshell/services/NetworkLinks.qml', import.meta.url), 'utf8');
const refresh = source.match(/^    function refresh\(.*?^    }/ms)[0];

function fixture() {
  const calls = [];
  const root = vm.createContext({
    busy: false, writable: true, failedService: '',
    request(helper, payload, done) { calls.push({ helper, payload, done }); },
  });
  root.root = root;
  vm.runInContext(refresh, root);
  return { root, calls };
}

test('link actions keep their target and ignore a second click while pending', () => {
  const { root, calls } = fixture();
  root.refresh('exit', '192.0.2.1');
  root.refresh('down');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].payload.target, '192.0.2.1');
  calls[0].done({ tail: { ok: true }, sync: { ok: false } });
  assert.equal(root.failedService, '');
  root.refresh('exit', '');
  assert.equal(calls[1].payload.target, '');
  calls[1].done({ tail: { ok: false } });
  assert.equal(root.failedService, 'tail');
});

test('a failed folder action stays on Syncthing until that service recovers', () => {
  const { root, calls } = fixture();
  root.refresh('pause', 'photos');
  calls[0].done({ sync: { ok: false }, tail: { ok: true } });
  assert.equal(root.failedService, 'sync');
  root.refresh();
  calls[1].done({ sync: { ok: false }, tail: { ok: true } });
  assert.equal(root.failedService, 'sync');
  root.refresh();
  calls[2].done({ sync: { ok: true }, tail: { ok: false } });
  assert.equal(root.failedService, '');
  assert.equal(root.busy, false);
});
