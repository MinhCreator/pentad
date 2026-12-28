pragma ComponentBehavior: Bound
import QtQuick
import QtQml
import "../logic/desktop-share.mjs" as Rules
import "../logic/change-journal.mjs" as Journal

// A public setup is data, never a backup, an installer or a command. All writes still
// pass through Config with expected revisions and the ordinary change journal.
QtObject {
    id: root
    required property var services
    readonly property var config: services.config
    readonly property var catalog: services.plugins ? services.plugins.catalog : ({})
    readonly property bool locked: services.preview || services.safeMode
    readonly property bool ready: !locked && !!config && Rules.catalogReady(catalog)
        && ['theme', 'layout'].every(name => config.documentStates?.[name]?.kind === 'ready'
            && !config.writing?.[name] && Object.prototype.hasOwnProperty.call(config.revisions, name))
        && (!services.settings?.layoutEditSession || !services.settings.layoutEditSession.pendingId)
    readonly property bool busy: !!transaction || ioBusy
    property bool ioBusy: false
    property string ioStep: ''
    property var transaction: null
    property var receipt: null
    property var lastUndo: null
    property var chosen: null
    property var chosenSummary: null
    property var chosenRevisions: null
    property string error: ''
    property string savedPath: ''
    property string requestId: ''
    property int serial: 0

    function exportFile(name) {
        if (!ready || busy) return { ok: false, reason: locked ? 'denied' : 'unavailable' };
        return Rules.exportDesktop(config.documents, catalog, name === undefined ? 'My desktop' : name);
    }
    function plan(file) {
        if (!ready || busy) return { ok: false, reason: locked ? 'denied' : 'unavailable' };
        return Rules.planDesktop(config.documents, catalog, file, Qt.fontFamilies());
    }
    function previewFile(file) {
        const plan = root.plan(file);
        return plan.ok ? { ok: true, summary: plan.summary } : plan;
    }
    function applyFile(file, confirmed) {
        if (confirmed !== true) return { ok: false, reason: 'confirmation-required' };
        const planned = plan(file);
        if (!planned.ok) return planned;
        if (!planned.changed.length) return { ok: true, reason: 'unchanged' };
        const before = {}, revisions = {};
        for (const name of planned.changed) {
            before[name] = config.documents[name];
            revisions[name] = config.revisions[name];
        }
        return begin(planned.changed, before, planned.next, revisions, false);
    }
    function undo(confirmed) {
        if (confirmed !== true) return { ok: false, reason: 'confirmation-required' };
        if (!ready || busy) return { ok: false, reason: locked ? 'denied' : 'unavailable' };
        if (!lastUndo) return { ok: false, reason: 'nothing-to-undo' };
        for (const name of lastUndo.names)
            if (config.revisions[name] !== lastUndo.revisions[name]
                || !Journal.sameValue(config.documents[name], lastUndo.after[name]))
                return { ok: false, reason: 'conflict' };
        return begin(lastUndo.names.slice().reverse(), lastUndo.after, lastUndo.before, lastUndo.revisions, true);
    }
    function begin(names, before, after, revisions, undoing) {
        const token = 'desktop-' + Date.now().toString(36) + '-' + (++serial).toString(36);
        receipt = { ok: true, pending: true, ticket: token };
        transaction = { token, names, before, after, revisions, undoing,
            completed: [], written: {}, index: 0, compensating: false, failure: '' };
        next();
        return receipt;
    }
    function matches(name, before, revision) {
        return !locked && config.documentStates?.[name]?.kind === 'ready' && !config.writing?.[name]
            && config.revisions[name] === revision && Journal.sameValue(config.documents[name], before);
    }
    function next() {
        const tx = transaction;
        if (!tx) return;
        if (tx.index >= tx.names.length) {
            if (tx.undoing) lastUndo = null;
            else lastUndo = { names: tx.names, before: tx.before, after: tx.after, revisions: tx.written };
            finish(true, tx.undoing ? 'undone' : 'applied', []);
            return;
        }
        const name = tx.names[tx.index];
        if (!matches(name, tx.before[name], tx.revisions[name])) {
            fail('conflict');
            return;
        }
        // Already written documents must still be identical before the next write.
        if (tx.completed.some(key => !matches(key, tx.after[key], tx.written[key]))) {
            fail('conflict');
            return;
        }
        requestId = config.save(name, tx.after[name], tx.revisions[name], tx.undoing
            ? { source: 'undo', label: 'Undo desktop setup' }
            : { source: 'settings', session: tx.token, sessionOrdinal: tx.index + 1,
                sessionLabel: 'Desktop setup', label: 'Apply desktop setup' });
        if (!requestId) fail('unavailable');
    }
    function fail(reason) {
        const tx = transaction;
        if (!tx) return;
        // An earlier write can be compensated only against its exact returned revision.
        // If another writer has changed it, leave their edit alone and report a partial result.
        tx.failure = reason;
        tx.compensating = true;
        compensate();
    }
    function compensate() {
        const tx = transaction;
        if (!tx.completed.length) {
            finish(false, tx.failure, []);
            return;
        }
        const name = tx.completed[tx.completed.length - 1];
        if (!matches(name, tx.after[name], tx.written[name])) {
            finish(false, 'partial', tx.completed.slice());
            return;
        }
        requestId = config.save(name, tx.before[name], tx.written[name], {
            source: 'undo', label: 'Revert incomplete desktop setup'
        });
        if (!requestId) finish(false, 'partial', tx.completed.slice());
    }
    function finish(ok, reason, partial) {
        const tx = transaction;
        if (!tx) return;
        // Deliberately never includes local config documents, revisions or paths.
        receipt = { ok, pending: false, ticket: tx.token, reason, partial };
        requestId = '';
        transaction = null;
        if (!ok) error = reason;
        else error = '';
    }
    property Connections writes: Connections {
        target: root.config
        function onCommandFinished(id, result) {
            if (!root.transaction || !root.requestId || root.requestId !== id) return;
            root.requestId = '';
            const tx = root.transaction;
            if (tx.compensating) {
                if (!result?.ok) root.finish(false, 'partial', tx.completed.slice());
                else {
                    tx.completed.pop();
                    root.compensate();
                }
                return;
            }
            if (!result?.ok) {
                root.fail(result?.reason || 'io');
                return;
            }
            const name = tx.names[tx.index];
            tx.completed.push(name);
            tx.written[name] = result.revision;
            if (typeof result.revision !== 'string' || !root.matches(name, tx.after[name], result.revision)) {
                root.fail('conflict');
                return;
            }
            tx.index++;
            root.next();
        }
    }

    function request(data) {
        if (data.action === 'export') return exportFile(data.name);
        if (data.action === 'preview') return previewFile(data.file);
        if (data.action === 'apply') return applyFile(data.file, data.confirmed);
        if (data.action === 'undo') return undo(data.confirmed);
        if (data.action === 'status' && typeof data.ticket === 'string' && data.ticket === receipt?.ticket)
            return receipt;
        return { ok: false, reason: 'invalid-payload' };
    }

    // Settings file I/O uses the same bounded helper as the CLI. Only the public
    // payload is passed to the export helper. There is no upload or screenshot.
    function fileRequest(payload, done) {
        const helper = config.helperPath.replace(/pentad-files\.py$/, 'pentad_desktop.py');
        const component = Qt.createComponent('SystemRequest.qml');
        const worker = component.status === Component.Ready
            ? component.createObject(root, { helperPath: helper, payload, timeout: 10000 }) : null;
        if (!worker) { done({ ok: false, reason: 'unavailable' }); return; }
        worker.finished.connect(reply => {
            let result;
            try { result = JSON.parse(reply); } catch (error) { result = { ok: false, reason: 'io' }; }
            done(result);
        });
        worker.running = true;
    }
    function saveExport() {
        const exported = exportFile();
        if (!exported.ok) { error = exported.reason; return; }
        savedPath = '';
        error = '';
        ioStep = 'export';
        ioBusy = true;
        fileRequest({ operation: 'save-export', file: exported.file }, result => {
            ioStep = '';
            ioBusy = false;
            if (result.ok) savedPath = result.path;
            else error = result.reason || 'io';
        });
    }
    function chooseImport() {
        if (!ready || busy || !services.filePicker) return;
        chosen = null;
        chosenSummary = null;
        chosenRevisions = null;
        error = '';
        ioStep = 'choose';
        ioBusy = true;
        const started = services.filePicker.pick({ title: services.text('Choose a Pentad desktop setup'),
            multiple: false, filters: ['Pentad desktop (*.json)'], done: result => {
                if (!result.ok || !result.uris || result.uris.length !== 1) {
                    ioBusy = false;
                    if (!result.cancelled) error = 'io';
                    return;
                }
                const uri = String(result.uris[0]);
                if (!uri.startsWith('file:///')) { ioBusy = false; error = 'invalid-desktop'; return; }
                let path;
                try { path = decodeURIComponent(uri.slice(7)); } catch (failure) { ioBusy = false; error = 'invalid-desktop'; return; }
                ioStep = 'inspect';
                fileRequest({ operation: 'read-import', path }, read => {
                    ioStep = '';
                    ioBusy = false;
                    if (!read.ok) { error = read.reason || 'io'; return; }
                    const previewed = reviewFile(read.file);
                    if (!previewed.ok) error = previewed.reason;
                });
            } });
        if (!started) ioBusy = false;
    }
    // Cloud downloads and ordinary files enter the exact same read-only review and CAS apply UI.
    function reviewFile(file) {
        const result = previewFile(file);
        if (!result.ok) return result;
        chosen = file;
        chosenSummary = result.summary;
        chosenRevisions = { theme: config.revisions.theme, layout: config.revisions.layout };
        error = '';
        return result;
    }
    function cancelImport() {
        chosen = null;
        chosenSummary = null;
        chosenRevisions = null;
    }
    function applyChosen() {
        if (!chosen || !chosenRevisions) return;
        if (chosenRevisions.theme !== config.revisions.theme || chosenRevisions.layout !== config.revisions.layout) {
            error = 'conflict'; cancelImport(); return;
        }
        const result = applyFile(chosen, true);
        if (!result.ok) error = result.reason;
        else { cancelImport(); if (!result.pending) receipt = result; }
    }
}
