import QtQuick
import Quickshell

QtObject {
    id: root
    required property var config
    required property bool preview
    required property bool safeMode
    property var routes: null
    property bool saving: false
    property bool saveFailed: false
    property var status: null
    property bool busy: false
    property string failedService: ""
    property int viewers: 0
    property string requestedOutput: ""
    property var backendOverride: null
    readonly property bool writable: !preview && !safeMode
    readonly property bool tray: !!routes && routes.tray === true

    function request(helper, payload, done) {
        if (backendOverride) { backendOverride(helper, payload, done); return; }
        if (preview || safeMode) { done({ok: false}); return; }
        const component = Qt.createComponent("SystemRequest.qml");
        const worker = component.status === Component.Ready ? component.createObject(root, {
            helperPath: config.helperPath.replace(/pentad-files\.py$/, helper),
            payload: payload, timeout: 20000
        }) : null;
        if (!worker) { done({ok: false}); return; }
        worker.finished.connect(function(reply) {
            let result;
            try { result = JSON.parse(reply); } catch (error) { result = null; }
            done(result || {ok: false});
        });
        worker.running = true;
    }

    function load() {
        if (saving || (!writable && !backendOverride)) return;
        saving = true;
        request("pentad_routes.py", {operation: "read", root: config.configRoot}, function(result) {
            root.routes = result;
            root.saving = false;
        });
    }
    function save(change) {
        if (saving || !routes?.ok || !writable) return;
        saving = true;
        request("pentad_routes.py", Object.assign({operation: "save", root: config.configRoot,
            revision: routes.revision}, change), function(result) {
            root.saving = false;
            root.saveFailed = !result.ok;
            if (result.ok) root.routes = result;
            else root.load();
        });
    }
    function browserSupported(id) {
        const info = routes?.browserSupport?.[id];
        const entry = DesktopEntries.applications.values.find(item => item.id + ".desktop" === id);
        if (!info || !entry || entry.runInTerminal) return false;
        const argv = Array.from(entry.command);
        return (argv.length === 1 || (argv.length === 2 && (argv[1] === "%u" || argv[1] === "%U")))
            && Array.from(info.commands || []).includes(argv[0]);
    }
    function launch(id, done, profileId, profileRevision, separateBrowser) {
        if (!writable) { done({ok: false}); return; }
        const entry = DesktopEntries.applications.values.find(item => item.id + ".desktop" === id);
        const payload = {operation: "launch", root: config.configRoot, app: id,
            argv: entry ? Array.from(entry.command) : [], terminal: !!entry && entry.runInTerminal,
            cwd: entry ? entry.workingDirectory : ""};
        if (profileId !== undefined) {
            payload.profileId = profileId;
            payload.profileRevision = profileRevision === undefined ? routes?.revision : profileRevision;
            if (separateBrowser === true) {
                if (!browserSupported(id)) { done({ok: false, reason: "browser-unavailable"}); return; }
                payload.separateBrowser = true;
            }
        } else if (separateBrowser === true) { done({ok: false, reason: "unsupported"}); return; }
        request("pentad_routes.py", payload, done);
    }
    function launchVm(profileId, done, profileRevision) {
        if (!writable) { done({ok: false}); return; }
        request("pentad_routes.py", {operation: "launch-vm", root: config.configRoot,
            profileId: profileId, profileRevision: profileRevision === undefined ? routes?.revision : profileRevision}, done);
    }
    function refresh(action, target) {
        if (busy || (!writable && !backendOverride)) return;
        busy = true;
        request("pentad_links.py", {action: action || "", target: target || ""}, function(result) {
            root.status = result;
            const service = action === "pause" || action === "resume" ? "sync" : "tail";
            if (action && !result[service]?.ok) root.failedService = service;
            else if (root.failedService && result[root.failedService]?.ok) root.failedService = "";
            root.busy = false;
        });
    }
    onViewersChanged: if (viewers > 0) refresh()
    property Timer poll: Timer {
        interval: 10000
        running: root.viewers > 0 && !root.busy && root.writable
        onTriggered: root.refresh()
    }
    Component.onCompleted: load()
}
