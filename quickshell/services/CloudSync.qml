pragma ComponentBehavior: Bound
import QtQuick
import QtQml

// Explicit user-driven operations only. The Python helper keeps the local bearer token
// and AES key; QML sees only status and a portable decrypted setup for review.
QtObject {
    id: root
    required property var services
    readonly property bool locked: services.preview || services.safeMode
    property bool busy: false
    property bool loaded: false
    property bool cryptoAvailable: false
    property bool paired: false
    property bool requiresPull: false
    property var revision: null
    property string error: ""
    property string notice: ""
    property string recoveryPath: ""
    // Injectable transport for offscreen fixture only; real Services never supplies it.
    property var transport: null

    function updateStatus(reply) {
        loaded = true;
        cryptoAvailable = reply.cryptoAvailable === true;
        paired = reply.paired === true;
        requiresPull = reply.requiresPull === true;
        revision = reply.revision;
    }
    function request(payload, done) {
        if (locked || busy)
            return;
        error = "";
        notice = "";
        busy = true;
        const finished = text => {
            busy = false;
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
            updateStatus(r);
            if (done)
                done(r);
        };
        if (transport) {
            transport(payload, finished);
            return;
        }
        const helper = String(services.config.helperPath || "").replace(/pentad-files\.py$/, "pentad_cloud.py");
        if (!helper.endsWith("pentad_cloud.py")) {
            busy = false;
            error = "unavailable";
            return;
        }
        const component = Qt.createComponent("SystemRequest.qml");
        const worker = component.status === Component.Ready ? component.createObject(root, {
            helperPath: helper,
            payload,
            timeout: 18000
        }) : null;
        if (!worker) {
            busy = false;
            error = "unavailable";
            return;
        }
        worker.finished.connect(finished);
        worker.running = true;
    }
    function refresh() {
        request({
            operation: "status"
        });
    } // local-only, no network
    function init(confirmed) {
        if (confirmed === true)
            request({
                operation: "init",
                confirmed: true
            }, () => notice = "created");
    }
    function push(confirmed) {
        if (confirmed !== true || !paired || requiresPull || !services.desktopSetup)
            return;
        const file = services.desktopSetup.exportFile("Synced desktop");
        if (!file.ok) {
            error = file.reason;
            return;
        }
        request({
            operation: "push",
            confirmed: true,
            file: file.file
        }, () => notice = "uploaded");
    }
    function pull() {
        if (!paired || !services.desktopSetup?.ready || services.desktopSetup.busy)
            return;
        request({
            operation: "pull"
        }, r => {
            // No config writes here. Share desktop shows the actual review, with explicit apply.
            const result = services.desktopSetup.reviewFile(r.file);
            if (result.ok)
                notice = "review";
            else
                error = result.reason || "invalid-desktop";
        });
    }
    function saveRecovery(confirmed) {
        if (confirmed === true) {
            recoveryPath = "";
            request({
                operation: "export-recovery",
                confirmed: true
            }, r => {
                recoveryPath = r.path;
                notice = "recovery";
            });
        }
    }
    function chooseRecovery() {
        if (locked || busy || paired || !services.filePicker)
            return;
        busy = true;
        error = "";
        notice = "";
        const started = services.filePicker.pick({
            title: services.text("Choose recovery file"),
            multiple: false,
            filters: ["Pentad recovery (*.json)"],
            done: r => {
                busy = false;
                if (!r.ok || r.uris?.length !== 1) {
                    if (!r.cancelled)
                        error = "io";
                    return;
                }
                const uri = String(r.uris[0]);
                if (!uri.startsWith("file:///")) {
                    error = "invalid-recovery";
                    return;
                }
                let path;
                try {
                    path = decodeURIComponent(uri.slice(7));
                } catch (_) {
                    error = "invalid-recovery";
                    return;
                }
                request({
                    operation: "pair",
                    confirmed: true,
                    path
                }, () => notice = "paired");
            }
        });
        if (!started)
            busy = false;
    }
    function clearCloud(confirmed) {
        if (confirmed === true)
            request({
                operation: "delete",
                confirmed: true
            }, () => {
                notice = "deleted";
                recoveryPath = "";
            });
    }
    function forget(confirmed) {
        if (confirmed === true)
            request({
                operation: "forget",
                confirmed: true
            }, () => {
                notice = "forgotten";
                recoveryPath = "";
            });
    }
}
