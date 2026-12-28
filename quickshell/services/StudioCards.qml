pragma ComponentBehavior: Bound
import QtQuick
import QtQml
import "../logic/studio-card.mjs" as Rules
import "../logic/change-journal.mjs" as Journal

QtObject {
    id: root
    required property var services
    readonly property var config: services.config
    readonly property var catalog: services.plugins?.catalog || ({})
    readonly property bool locked: services.preview || services.safeMode
    readonly property bool ready: !locked && !!config && config.documentStates?.layout?.kind === "ready" && !config.writing?.layout && Object.prototype.hasOwnProperty.call(config.revisions, "layout") && catalog[Rules.moduleId]?.builtin === true && (!services.settings?.layoutEditSession || !services.settings.layoutEditSession.pendingId)
    property bool ioBusy: false
    readonly property bool busy: ioBusy || !!transaction
    property string error: ""
    property var chosen: null
    property var chosenRevision: null
    property var transaction: null
    property var receipt: null
    property var lastUndo: null
    property string requestId: ""
    property int serial: 0

    function plan(file) {
        return ready && !busy ? Rules.planStudioCard(config.documents.layout, catalog, file) : {
            ok: false,
            reason: locked ? "denied" : "unavailable"
        };
    }
    function previewFile(file) {
        const p = plan(file);
        return p.ok ? {
            ok: true,
            summary: {
                file: p.file,
                zone: Rules.zone,
                operation: "add",
                permissions: []
            }
        } : p;
    }
    function applyFile(file, confirmed) {
        if (confirmed !== true)
            return {
                ok: false,
                reason: "confirmation-required"
            };
        const p = plan(file);
        if (!p.ok)
            return p;
        return begin(config.documents.layout, p.next, config.revisions.layout, p.instanceId, false);
    }
    function undo(confirmed) {
        if (confirmed !== true)
            return {
                ok: false,
                reason: "confirmation-required"
            };
        if (!ready || busy || !lastUndo)
            return {
                ok: false,
                reason: "unavailable"
            };
        if (config.revisions.layout !== lastUndo.revision || !Journal.sameValue(config.documents.layout, lastUndo.after))
            return {
                ok: false,
                reason: "conflict"
            };
        return begin(lastUndo.after, lastUndo.before, lastUndo.revision, lastUndo.instanceId, true);
    }
    function begin(before, after, revision, instanceId, undoing) {
        const ticket = "studio-" + Date.now().toString(36) + "-" + (++serial).toString(36);
        receipt = {
            ok: true,
            pending: true,
            ticket
        };
        transaction = {
            before,
            after,
            revision,
            instanceId,
            undoing,
            ticket
        };
        requestId = config.save("layout", after, revision, {
            source: undoing ? "undo" : "settings",
            label: undoing ? "Undo Studio card" : "Add Studio card"
        });
        if (!requestId) {
            transaction = null;
            receipt = {
                ok: false,
                reason: "unavailable",
                ticket
            };
        }
        return receipt;
    }
    property Connections writes: Connections {
        target: root.config
        function onCommandFinished(id, result) {
            if (!root.transaction || id !== root.requestId)
                return;
            const tx = root.transaction;
            root.transaction = null;
            root.requestId = "";
            if (!result?.ok) {
                root.receipt = {
                    ok: false,
                    reason: result?.reason || "io",
                    ticket: tx.ticket
                };
                root.error = root.receipt.reason;
                return;
            }
            if (tx.undoing)
                root.lastUndo = null;
            else if (typeof result.revision === "string" && root.config.revisions.layout === result.revision && Journal.sameValue(root.config.documents.layout, tx.after))
                root.lastUndo = {
                    before: tx.before,
                    after: tx.after,
                    revision: result.revision,
                    instanceId: tx.instanceId
                };
            else
                root.lastUndo = null;
            root.receipt = {
                ok: true,
                pending: false,
                ticket: tx.ticket,
                reason: tx.undoing ? "undone" : "added",
                instanceId: tx.instanceId
            };
            root.error = "";
        }
    }
    function request(data) {
        if (data.action === "preview")
            return previewFile(data.file);
        if (data.action === "apply")
            return applyFile(data.file, data.confirmed);
        if (data.action === "undo")
            return undo(data.confirmed);
        if (data.action === "status" && typeof data.ticket === "string" && data.ticket === receipt?.ticket)
            return receipt;
        return {
            ok: false,
            reason: "invalid-payload"
        };
    }
    function chooseImport() {
        if (!ready || busy || !services.filePicker)
            return;
        chosen = null;
        chosenRevision = null;
        error = "";
        ioBusy = true;
        const started = services.filePicker.pick({
            title: services.text("Choose a Studio card"),
            multiple: false,
            filters: ["Pentad Studio (*.json)"],
            done: result => {
                if (!result.ok || result.uris?.length !== 1) {
                    ioBusy = false;
                    if (!result.cancelled)
                        error = "io";
                    return;
                }
                const uri = String(result.uris[0]);
                let path;
                if (!uri.startsWith("file:///")) {
                    ioBusy = false;
                    error = "invalid-card";
                    return;
                }
                try {
                    path = decodeURIComponent(uri.slice(7));
                } catch (_) {
                    ioBusy = false;
                    error = "invalid-card";
                    return;
                }
                const component = Qt.createComponent("SystemRequest.qml");
                const worker = component.status === Component.Ready ? component.createObject(root, {
                    helperPath: config.helperPath.replace(/pentad-files\.py$/, "pentad_studio.py"),
                    payload: {
                        operation: "read-import",
                        path
                    },
                    timeout: 10000
                }) : null;
                if (!worker) {
                    ioBusy = false;
                    error = "unavailable";
                    return;
                }
                worker.finished.connect(text => {
                    ioBusy = false;
                    let r;
                    try {
                        r = JSON.parse(text);
                    } catch (_) {
                        r = {
                            ok: false,
                            reason: "io"
                        };
                    }
                    if (!r.ok) {
                        error = r.reason || "io";
                        return;
                    }
                    const p = previewFile(r.file);
                    if (!p.ok) {
                        error = p.reason;
                        return;
                    }
                    chosen = p.summary.file;
                    chosenRevision = config.revisions.layout;
                });
                worker.running = true;
            }
        });
        if (!started)
            ioBusy = false;
    }
    function cancelImport() {
        chosen = null;
        chosenRevision = null;
    }
    function applyChosen() {
        if (!chosen)
            return;
        if (chosenRevision !== config.revisions.layout) {
            error = "conflict";
            cancelImport();
            return;
        }
        const r = applyFile(chosen, true);
        if (r.ok)
            cancelImport();
        else
            error = r.reason;
    }
    function undoChosen() {
        const r = undo(true);
        if (!r.ok)
            error = r.reason;
    }
}
