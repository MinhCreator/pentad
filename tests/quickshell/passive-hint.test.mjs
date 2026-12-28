import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const read = path => readFileSync(new URL(`../../quickshell/${path}`, import.meta.url), 'utf8');
const hint = read('components/PentadHint.qml');
// Exercise the actual timer/visibility commands of the QML component; the real Qt
// pointer routing is separately covered by tests/qt/passive_hint.py.
const commands = ['restart','dismiss'].map(name => hint.match(new RegExp(`^    function ${name}\\(\\) \\{[\\s\\S]*?^    \\}`, 'm'))[0]).join('\n');
function state(delay = 700) {
  const s = { shown: true, dismissed: false, text: 'Hint', visualHost: {}, ready: false, delay,
    wait: { running: false, starts: 0, stop() { this.running = false; }, restart() { this.running = true; this.starts++; } } };
  vm.createContext(s); vm.runInContext(commands, s); return s;
}
test('new passive hints independently wait, never inherit a warm neighbor', () => {
  const first = state(), second = state();
  first.restart(); first.ready = true; second.restart();
  assert.equal(first.ready, true); assert.equal(second.ready, false);
  assert.equal(second.wait.running, true); assert.equal(second.wait.starts, 1);
  first.dismiss(); assert.equal(first.ready, false); assert.equal(first.wait.running, false);
  assert.equal(second.wait.running, true);
});
test('leaving, dismissing, or removing an anchor cancels the hint; explicit zero-delay remains immediate', () => {
  const s = state(); s.restart(); s.shown = false; s.restart();
  assert.equal(s.wait.running, false); assert.equal(s.ready, false);
  s.shown = true; s.dismiss(); s.restart(); assert.equal(s.wait.running, false);
  s.dismissed = false; s.visualHost = null; s.restart(); assert.equal(s.wait.running, false);
  const immediate = state(0); immediate.restart(); assert.equal(immediate.ready, true); assert.equal(immediate.wait.running, false);
});
test('passive hints are paint-only, whereas tray status uses a suppressed input-empty bar tooltip', () => {
  assert.match(hint, /^Item \{/m);
  assert.doesNotMatch(hint, /\b(?:Popup|MouseArea|HoverHandler|TapHandler)\s*\{/);
  const tray = read('features/bar/TrayWidget.qml');
  assert.match(tray, /PentadToolTip \{\s*objectName: "network-links-tray-tooltip"/);
  assert.match(tray, /ownerSuppressed:[\s\S]*?isOpen\("right", root\.outputId\)[\s\S]*?visibleHosts.*JSON\.stringify\(\[root\.outputId, "right"\]\)/);
  const bar = read('components/PentadToolTip.qml');
  assert.match(bar, /mask: Region \{\}/);
  assert.match(bar, /running: root\.visible && !root\.sharedRenderer && !root\.suppressed/);
  assert.doesNotMatch(bar, /else if \(sharedTooltip && sharedTooltip\.exposure > 0\)/);
});
