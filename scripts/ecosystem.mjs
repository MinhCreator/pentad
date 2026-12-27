import { execFileSync, spawn } from 'node:child_process';
import { existsSync, watch } from 'node:fs';
import { tmpdir } from 'node:os';
import { mkdir, mkdtemp, readFile, readdir, readlink, rename, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const script = fileURLToPath(import.meta.url);
const repo = path.dirname(path.dirname(script));
const cache = path.join(repo, '.pentad-dev');
const index = path.join(cache, 'repos.json');
const owner = 'maxxxbond';
const valid = name => /^pentad-[a-z0-9][a-z0-9._-]*$/i.test(name);
const known = ['calendar', 'capture', 'core', 'downloader', 'greeter', 'ring', 'site', 'tools'];

export async function discover(request = fetch) {
  const names = new Set();
  for (let page = 1; ; page++) {
    const response = await request(`https://api.github.com/users/${owner}/repos?per_page=100&page=${page}`,
      { signal: AbortSignal.timeout(15000), headers: { 'User-Agent': 'pentad-dev' } });
    if (!response.ok) throw new Error(`GitHub returned ${response.status}`);
    const rows = await response.json();
    for (const row of rows) {
      if (row.private === false && row.owner.login === owner && valid(row.name)) names.add(row.name);
    }
    if (rows.length < 100) return [...names].sort();
  }
}

function git(cwd, ...args) {
  return execFileSync('git', args, { cwd, timeout: 10000, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim();
}

function locate(name) {
  for (const folder of [path.resolve(repo, '..', name), path.join(cache, name)]) {
    if (!existsSync(path.join(folder, '.git'))) continue;
    try {
      const remote = git(folder, 'remote', 'get-url', 'origin').replace(/\.git$/, '');
      if ([`git@github.com:${owner}/${name}`, `https://github.com/${owner}/${name}`,
        `ssh://git@github.com/${owner}/${name}`].includes(remote)) return folder;
    } catch { /* An unrelated checkout is never used for checks. */ }
  }
  return null;
}

async function repositories(action) {
  if (action === 'fetch') {
    const names = await discover();
    await mkdir(cache, { recursive: true });
    const temp = index + '.' + process.pid;
    await writeFile(temp, JSON.stringify(names));
    await rename(temp, index);
    return names;
  }
  try {
    return JSON.parse(await readFile(index, 'utf8')).filter(valid);
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    return known.map(short => 'pentad-' + short);
  }
}

async function clone(name) {
  const destination = path.join(cache, name);
  if (existsSync(destination)) throw new Error(`Check the existing directory ${destination}`);
  const stage = await mkdtemp(path.join(cache, '.fetch-'));
  try {
    execFileSync('git', ['clone', '--depth=1', '--single-branch', `https://github.com/${owner}/${name}.git`, stage],
      { timeout: 90000, stdio: 'inherit', env: { ...process.env, GIT_TERMINAL_PROMPT: '0' } });
    await rename(stage, destination);
  } finally {
    await rm(stage, { recursive: true, force: true });
  }
}

export function commands(name) {
  const short = name.slice(7);
  if (!known.includes(short)) throw new Error('No check configured for this package');
  if (short === 'site') return [['node_modules/.bin/astro', 'build', '--silent']];
  const result = [];
  if (['calendar', 'core', 'downloader', 'ring'].includes(short))
    result.push([process.execPath, '--test', '--test-reporter=dot', 'tests/*.test.mjs']);
  if (short === 'capture') {
    result.push(['python3', '-m', 'unittest', '-q', 'test_capture', 'test_portal_mock', 'test_upstream_screenshot']);
  } else if (short !== 'ring') {
    const pattern = short === 'tools' ? 'test_standalone.py' : 'test_*.py';
    result.push(['python3', '-m', 'unittest', 'discover', '-s', 'tests', '-p', pattern, '-q']);
  }
  return result;
}

async function check(name, folder) {
  const steps = commands(name);
  const site = name === 'pentad-site';
  if (site && !existsSync(path.join(folder, 'node_modules/.bin/astro')))
    throw new Error('Install site dependencies with pnpm install in ' + folder);
  // Astro moves its generated assets with rename(), so staging must share its filesystem.
  const home = await mkdtemp(path.join(site ? path.join(folder, 'node_modules') : tmpdir(), 'pentad-check-'));
  const env = {
    PATH: process.env.PATH, HOME: home, LANG: 'C.UTF-8', ASTRO_TELEMETRY_DISABLED: '1',
    PYTHONDONTWRITEBYTECODE: '1', PYTHONPATH: ['src', 'python', 'tests', '.'].map(dir => path.join(folder, dir)).join(':'),
  };
  try {
    console.log('Checking', name);
    if (site) steps[0].push('--outDir', path.join(home, 'site'));
    for (const [command, ...args] of steps) {
      await new Promise((resolve, reject) => {
        const child = spawn('timeout', ['-k', '3', '120', command, ...args],
          { cwd: folder, env, stdio: ['ignore', 'inherit', 'inherit'] });
        child.once('error', reject);
        child.once('close', (code, signal) => {
          if (code === 0) resolve();
          else reject(new Error(command + ' failed (' + (signal || code) + ')'));
        });
      });
    }
    console.log('Passed', name);
  } finally {
    await rm(home, { recursive: true, force: true });
  }
}

async function watcherPid() {
  try {
    const pid = Number(await readFile(path.join(repo, 'dist/.pentad-dev.lock'), 'utf8'));
    if (!Number.isSafeInteger(pid) || pid <= 1) return null;
    const args = (await readFile('/proc/' + pid + '/cmdline', 'utf8')).split('\0');
    const cwd = await readlink('/proc/' + pid + '/cwd');
    if (args[1] && path.resolve(cwd, args[1]) === path.join(repo, 'scripts/dev-quickshell.mjs')
      && args.includes('--ecosystem')) return pid;
  } catch (error) {
    if (error.code !== 'ENOENT' && error.code !== 'ESRCH') throw error;
  }
  return null;
}

async function stopWatcher() {
  const pid = await watcherPid();
  if (!pid) return console.log('Ecosystem watcher is already off.');
  process.kill(pid, 'SIGTERM');
  for (let attempt = 0; attempt < 300; attempt++) {
    await delay(100);
    if (await watcherPid() !== pid) return console.log('Ecosystem watcher stopped.');
  }
  throw new Error('Timed out waiting for the watcher to stop.');
}

async function main([action, target, ...extra]) {
  if (extra.length || !['fetch', 'status', 'check', 'off'].includes(action))
    throw new Error('Usage: node scripts/ecosystem.mjs fetch|status|check [package] or off');
  if (action === 'off') return stopWatcher();
  if (action === 'check') console.log('Fast checks only. Desktop and GUI scenarios are skipped.');
  const names = (await repositories(action)).filter(name => !target || target === name || target === name.slice(7));
  if (!names.length) throw new Error('No matching public Pentad repository');
  if (action === 'status') console.log('Shell watcher:', (await watcherPid()) || 'off');
  for (const name of names) {
    try {
      const folder = locate(name);
      if (action === 'fetch' && !folder) {
        console.log('Fetching', name);
        await clone(name);
      } else if (action === 'check') {
        if (!folder) throw new Error('Missing checkout. Run pnpm dev:fetch ' + name);
        await check(name, folder);
      } else {
        console.log(name, folder ? git(folder, 'rev-parse', '--short', 'HEAD') + ' ' + folder : 'missing');
      }
    } catch (error) {
      process.exitCode = 1;
      console.error(name, error.message);
    }
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === script)
  main(process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });

export function isInstalledPath(config) {
  return typeof config === 'string' && path.isAbsolute(config) && config.endsWith('/share/pentad/quickshell/shell.qml');
}

export function installedShell(instances) {
  const shells = instances.filter(item => isInstalledPath(item.config_path));
  if (shells.length > 1) throw new Error('Multiple installed Pentad instances. Select one before starting development.');
  return shells[0];
}

// Keep package rebuilds separate from the shell. A save during a check queues one more run.
export async function watchPackages() {
  const handles = [];
  let closed = false;
  const running = new Set();
  try {
    for (const name of await repositories('status')) {
      const folder = locate(name);
      if (!folder || !known.includes(name.slice(7))) continue;
      let timer;
      let pending = false;
      let busy = false;
      async function run() {
        if (closed) return;
        if (busy) { pending = true; return; }
        busy = true;
        const task = check(name, folder).catch(error => console.error(name, error.message));
        running.add(task);
        await task;
        running.delete(task);
        busy = false;
        if (pending) { pending = false; schedule(); }
      }
      function schedule() {
        clearTimeout(timer);
        if (!closed) timer = setTimeout(run, 300);
      }
      const dirs = ['src', 'tests', 'shell', 'helper', 'logic', 'python', 'pentad_greeter', 'public', 'assets', 'bin', 'icons'];
      const roots = (await readdir(folder)).filter(entry => dirs.includes(entry));
      for (const sub of ['', ...roots]) {
        const handle = watch(path.join(folder, sub), { recursive: !!sub }, (_, file) => {
          if (!file || /__pycache__|\.pyc$|~$|\.sw[op]$/.test(file)) return;
          if (!sub && !/\.(qml|py|js|mjs|json|toml|ts|sh)$/.test(file)) return;
          schedule();
        });
        handle.on('error', error => console.error(name, error.message));
        handles.push(() => { handle.close(); clearTimeout(timer); });
      }
      console.log('Watching', name);
    }
  } catch (error) {
    for (const close of handles) close();
    throw error;
  }
  return async () => {
    closed = true;
    for (const close of handles) close();
    await Promise.all(running);
  };
}
