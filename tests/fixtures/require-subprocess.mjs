import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';

export function requireSubprocess(t, program = process.execPath, args = ['--version']) {
  const result = spawnSync(program, args, { encoding: 'utf8', timeout: 5000 });
  if (['EACCES', 'EPERM'].includes(result.error?.code)) {
    t.skip(`The test environment denied starting ${program} (${result.error.code}).`);
    return false;
  }
  assert.ifError(result.error);
  assert.equal(result.status, 0, result.stderr);
  return true;
}
