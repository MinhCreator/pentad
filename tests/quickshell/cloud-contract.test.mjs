import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { defaults, parseDocument } from '../../quickshell/logic/config.mjs';
import { exportDesktop, parseDesktop } from '../../quickshell/logic/desktop-share.mjs';
import { requireSubprocess } from '../fixtures/require-subprocess.mjs';

const widgets = new URL('../../quickshell/widgets/', import.meta.url);
const tools = fileURLToPath(new URL('../../tools', import.meta.url));
const catalog = {};
for (const name of readdirSync(widgets)) {
  const manifest = JSON.parse(readFileSync(new URL(name + '/manifest.json', widgets), 'utf8'));
  catalog[manifest.id] = { manifest, builtin: true };
}

function portableInPython(file) {
  const code = [
    'import sys, json',
    'sys.path.append(sys.argv[1])',
    'import pentad_cloud as cloud',
    'try: print(json.dumps(cloud.portable(json.load(sys.stdin))))',
    'except cloud.CloudError: sys.exit(1)',
  ].join('\n');
  const result = spawnSync('python3', ['-I', '-c', code, tools], {
    input: JSON.stringify(file), encoding: 'utf8', timeout: 5000,
  });
  assert.ifError(result.error);
  assert.equal(result.signal, null, result.stderr);
  assert.equal(result.stderr, '');
  if (result.status === 1) return null;
  assert.equal(result.status, 0);
  return JSON.parse(result.stdout);
}

test('Cloud independent Python allowlist matches actual JS Desktop exports and rejects private fields', t => {
  if (!requireSubprocess(t, 'python3')) return;
  const doc = { theme: defaults.theme, layout: parseDocument('layout', JSON.stringify(defaults.layout)).value };
  const result = exportDesktop(doc, catalog, 'My private path');
  assert.ok(result.ok);
  const normalized = portableInPython(result.file);
  assert.deepEqual(normalized, { ...result.file, name: 'Synced desktop' });
  assert.ok(parseDesktop(normalized).ok);

  for (const edit of [
    file => { file.theme.fontFamily = '/home/user/private'; },
    file => { file.layout.zones.left[0].settings = { token: 'secret' }; },
    file => { file.layout.zones.left.push({ moduleId: 'unknown.widget' }); },
    file => { file.layout.barHeight = true; },
    file => { file.layout.zones.left[0].frame.margin = 3; },
    file => { file.privateData = 'x'; },
  ]) {
    const file = structuredClone(result.file);
    edit(file);
    assert.equal(parseDesktop(file).ok, false);
    assert.equal(portableInPython(file), null);
  }
});
