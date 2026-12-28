pragma ComponentBehavior: Bound
import QtQuick
import QtQml
import "../logic/store-templates.mjs" as Rules
import "../logic/change-journal.mjs" as Journal

// One reversible settings document per recipe; no job runner, imported code or network.
QtObject {
    id: root
    required property var services
    readonly property var config: services.config
    readonly property bool locked: services.preview || services.safeMode
    property var preview: null
    property var lastUndo: null
    property var pending: null
    property string requestId: ""
    property string notice: ""
    readonly property bool busy: !!pending

    function ready(name) {
        return !locked && !!config && config.documentStates?.[name]?.kind === "ready" && !config.writing?.[name] && Object.prototype.hasOwnProperty.call(config.revisions, name);
    }
    function matches(name, before, revision) {
        return ready(name) && config.revisions[name] === revision && Journal.sameValue(config.documents[name], before);
    }
    function review(id) {
        preview = null;
        notice = "";
        if (busy)
            return;
        const plan = Rules.planTemplate(id, config?.documents);
        if (!plan.ok || !ready(plan.document)) {
            notice = "unavailable";
            return;
        }
        preview = Object.assign({}, plan, {
            id,
            revision: config.revisions[plan.document]
        });
    }
    function apply(id, confirmed) {
        if (confirmed !== true || !preview || preview.id !== id || busy)
            return;
        const plan = preview;
        if (!matches(plan.document, plan.before, plan.revision)) {
            notice = "conflict";
            preview = null;
            return;
        }
        if (!plan.changed) {
            notice = "unchanged";
            return;
        }
        begin(plan.document, plan.before, plan.after, plan.revision, false);
    }
    function undo(confirmed) {
        if (confirmed !== true || !lastUndo || busy)
            return;
        const old = lastUndo;
        if (!matches(old.document, old.after, old.revision)) {
            notice = "conflict";
            return;
        }
        begin(old.document, old.after, old.before, old.revision, true);
    }
    function begin(name, before, after, revision, undoing) {
        pending = {
            document: name,
            before,
            after,
            undoing
        };
        notice = "";
        requestId = config.save(name, after, revision, {
            source: undoing ? "undo" : "settings",
            label: undoing ? "Undo automation template" : "Apply automation template"
        });
        if (!requestId) {
            pending = null;
            notice = "unavailable";
        }
    }
    property Connections writes: Connections {
        target: root.config
        function onCommandFinished(id, result) {
            if (!root.pending || id !== root.requestId)
                return;
            const tx = root.pending;
            root.pending = null;
            root.requestId = "";
            root.preview = null;
            if (!result?.ok) {
                root.notice = result?.reason || "io";
                return;
            }
            // A successful save has a receipt, but only offer undo for the exact written revision.
            if (tx.undoing)
                root.lastUndo = null;
            else if (typeof result.revision === "string" && root.matches(tx.document, tx.after, result.revision))
                root.lastUndo = {
                    document: tx.document,
                    before: tx.before,
                    after: tx.after,
                    revision: result.revision
                };
            else
                root.lastUndo = null;
            root.notice = tx.undoing ? "undone" : "applied";
        }
    }
}
