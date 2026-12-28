pragma ComponentBehavior: Bound
import QtQml
import '../logic/extension-hooks.mjs' as Hooks

// Reuses Plugins' external-manifest discovery. Only the installed native helper sees worker
// bytes; the shell owns presentation, explicit grants and a single wake-up for all due jobs.
QtObject {
    id: root
    property bool blocked: true
    property string helperPath: ''
    property var owners: []
    property var items: []
    property int revision: 0
    property string error: ''
    readonly property bool available: !blocked && helperPath !== ''
    readonly property bool busy: scan !== null
    signal grantFinished(string ownerId, string id, bool ok, string reason)
    signal actionFinished(string ownerId, string actionId, bool ok, string reason)

    property var scan: null
    property bool again: false
    property var mutation: null
    property var active: ({})
    property var due: ({})
    property Component transport: Component { SystemRequest {} }
    property Timer settle: Timer { interval: 70; onTriggered: root.scanNow() }
    property Timer wake: Timer { onTriggered: root.tick() }

    function request(payload, done, timeout) {
        const handle = transport.createObject(root, {helperPath: helperPath, payload: payload, timeout: timeout});
        if (!handle) return null;
        handle.finished.connect(function(line) {
            let r = null;
            try { r = JSON.parse(line); } catch (_) {}
            done(r && typeof r.ok === 'boolean' ? r : {ok: false, reason: 'io'});
        });
        return handle;
    }
    function stop(handle) {
        if (handle && handle.running) handle.signal(15);
    }
    function packageFor(owner) { return items.find(p => p.ownerId === owner); }
    function actionsFor(point, kind) {
        return available ? Hooks.actionsFor(items, point, kind) : [];
    }
    function updateItems(next) {
        // A no-op refresh must not dismiss a chooser or invalidate a held pointer. Items have
        // a bounded, native-normalized JSON shape; only the observable snapshot advances.
        if (JSON.stringify(items) !== JSON.stringify(next)) {
            items = next;
            revision++;
        }
        for (const owner of Object.keys(active)) {
            const run = active[owner], p = packageFor(owner);
            const feature = p && (run.id === Hooks.backgroundId ? p.background : p.actions.find(a => a.id === run.id));
            if (!p || !p.available || p.revision !== run.revision || !feature || !feature.enabled) stop(run.handle);
        }
        schedule();
    }
    function refresh() {
        if (!available) { updateItems([]); return; }
        if (scan) { again = true; return; }
        settle.restart();
    }
    function scanNow() {
        if (!available || !owners.length) { error = ''; updateItems([]); return; }
        if (scan) { again = true; return; }
        const ids = owners.slice(0, 32);
        const handle = request({operation:'list', ids:ids}, function(r) {
            if (scan !== handle) return;
            scan = null;
            if (available && !again) {
                error = r.ok && Array.isArray(r.items) ? '' : (r.reason || 'io');
                updateItems(error ? [] : r.items);
            }
            if (again) { again = false; refresh(); }
        }, 12000);
        if (!handle) { error = 'unavailable'; updateItems([]); return; }
        scan = handle;
        handle.running = true;
    }
    function setGrant(owner, id, enabled, expected) {
        const p = packageFor(owner);
        if (!available || !p || !p.available || p.revision !== expected || mutation || typeof enabled !== 'boolean') return false;
        const feature = id === Hooks.backgroundId ? p.background : p.actions.find(a => a.id === id);
        if (!feature || feature.enabled === enabled) return false;
        const run = active[owner];
        if (!enabled && run && run.id === id) stop(run.handle);
        const handle = request({operation:'grant', ownerId:owner, id:id, enabled:enabled, revision:expected}, function(r) {
            if (!mutation || mutation.handle !== handle) return;
            mutation = null;
            const ok = available && r.ok;
            const current = packageFor(owner);
            if (ok && current && current.revision === expected) {
                const copy = items.map(function(item) {
                    if (item.ownerId !== owner) return item;
                    // The first grant for changed code starts a *fresh* grant set.
                    const old = item.reason === 'changed';
                    const actions = item.actions.map(a => Object.assign({}, a, {enabled:a.id === id ? enabled : !old && a.enabled}));
                    const job = item.background && Object.assign({}, item.background, {enabled:id === Hooks.backgroundId ? enabled : !old && item.background.enabled});
                    return Object.assign({}, item, {actions:actions, background:job, reason:''});
                });
                updateItems(copy);
            }
            grantFinished(owner, id, ok, ok ? '' : (r.reason || 'cancelled'));
            refresh();
        }, 10000);
        if (!handle) return false;
        mutation = {owner:owner, id:id, handle:handle};
        handle.running = true;
        return true;
    }
    function run(owner, id, context, expected) {
        if (!available || Object.prototype.hasOwnProperty.call(active, owner) || Object.keys(active).length >= 2
            || (mutation && mutation.owner === owner)) return false;
        const handle = request({operation:'run', ownerId:owner, id:id, context:context, revision:expected}, function(r) {
            const current = active[owner];
            if (!current || current.handle !== handle) return;
            const remaining = Object.assign({}, active);
            delete remaining[owner];
            active = remaining;
            if (id !== Hooks.backgroundId) actionFinished(owner, id, r.ok && available, r.ok && available ? '' : (r.reason || 'cancelled'));
            if (!r.ok && ['changed','missing','denied','invalid','io'].includes(r.reason)) refresh();
        }, 12000);
        if (!handle) return false;
        active = Object.assign({}, active, { [owner]: {id:id, revision:expected, handle:handle} });
        handle.running = true;
        return true;
    }
    function invokeAction(owner, id, context, expected) {
        const p = packageFor(owner);
        if (!p || !p.available || p.revision !== expected) return false;
        const a = p.actions.find(action => action.id === id && action.enabled);
        const projected = Hooks.projectContext(a, context);
        return projected !== null && run(owner, id, projected, expected);
    }
    function schedule() {
        wake.stop();
        if (!available) { due = ({}); return; }
        const next = {}, now = Date.now();
        let first = Infinity;
        for (const p of items) {
            if (!p.available || !p.background || !p.background.enabled) continue;
            const key = p.ownerId + ':' + p.revision;
            next[key] = due[key] || now + p.background.intervalSeconds * 1000;
            first = Math.min(first, next[key]);
        }
        due = next;
        if (Number.isFinite(first)) { wake.interval = Math.max(100, Math.min(86400000, first - now)); wake.start(); }
    }
    function tick() {
        const now = Date.now(), next = Object.assign({}, due);
        for (const p of items) {
            const key = p.ownerId + ':' + p.revision;
            if (!p.background || !p.background.enabled || !next[key] || next[key] > now) continue;
            const started = run(p.ownerId, Hooks.backgroundId, {}, p.revision);
            next[key] = now + (started ? p.background.intervalSeconds * 1000 : 5000);
        }
        due = next;
        schedule();
    }
    function suspend() {
        settle.stop(); wake.stop(); again = false;
        const s = scan;
        scan = null;
        stop(s);
        if (mutation) stop(mutation.handle);
        for (const owner of Object.keys(active)) stop(active[owner].handle);
        error = '';
        updateItems([]);
    }
    onOwnersChanged: {
        // Withdraw deleted declarations immediately, even while a scan of an older set is pending.
        updateItems(items.filter(p => owners.includes(p.ownerId)));
        refresh();
    }
    onAvailableChanged: if (available) refresh(); else suspend()
    Component.onDestruction: suspend()
}
