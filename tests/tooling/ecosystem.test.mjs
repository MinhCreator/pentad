import test from 'node:test';
import assert from 'node:assert/strict';
import { commands, discover, installedShell } from '../../scripts/ecosystem.mjs';

test('discovery covers subsequent pages, filters owner and visibility, and deduplicates results', async () => {
  const repo = { name: 'pentad-calendar', owner: { login: 'maxxxbond' }, private: false };
  const names = await discover(async url => ({
    ok: true,
    json: async () => url.endsWith('page=1') ? Array(100).fill(repo) : [
      { ...repo, name: 'pentad' },
      { ...repo, name: 'pentad-private', private: true },
      { ...repo, name: 'pentad-elsewhere', owner: { login: 'other' } },
      { ...repo, name: 'pentad-../escape' },
      { ...repo, name: 'pentad-new' },
    ],
  }));
  assert.deepEqual(names, ['pentad-calendar', 'pentad-new']);
  assert.throws(() => commands('pentad-new'), /No check configured/);
  assert.equal(commands('pentad-calendar').length, 2);
});

test('only an unambiguous installed shell is eligible for switching', () => {
  const shell = { config_path: '/prefix/share/pentad/quickshell/shell.qml' };
  const others = [
    { config_path: '/prefix/share/pentad/quickshell/lock.qml' },
    { config_path: '/test/dist/quickshell/shell.qml' },
    { config_path: '/test/other/shell.qml' },
  ];
  assert.equal(installedShell(others), undefined);
  assert.equal(installedShell([shell, ...others]), shell);
  assert.throws(() => installedShell([shell, shell]), /Multiple installed/);
});
