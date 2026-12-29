import QtQuick
import QtQml
import Quickshell.Io
import "../logic/voice-typing.mjs" as Voice

// A single microphone session belongs to the chat that requested it.
QtObject {
    id: root
    required property var system
    readonly property bool enabled: !system.preview && !system.safeMode
    property var status: null
    readonly property string preferred: system.config.documents.interface?.voiceTypingProvider || "auto"
    readonly property var apps: Voice.choices(status, preferred)
    readonly property string provider: Voice.activeProvider(status, preferred)
    property string preferenceRequest: ""
    property bool actionPending: false
    property string installingApp: ""
    property string failure: ""
    property string notice: ""
    readonly property bool canChoose: enabled && phase === "idle" && !preferenceRequest
        && !system.config.writing?.interface && !actionPending
    property Connections settingsReceipt: Connections {
        target: root.system.config
        function onCommandFinished(requestId, reply) {
            if (requestId !== root.preferenceRequest) return;
            root.preferenceRequest = "";
            root.failure = reply.ok === true ? "" : "save-failed";
        }
    }

    function choose(value) {
        if (!canChoose || !["auto", "off", "voxtype", "handy"].includes(value) || value === preferred) return;
        failure = "";
        preferenceRequest = system.config.save("interface", Object.assign({}, system.config.documents.interface,
            { voiceTypingProvider: value }), undefined, { source: "settings", label: "Voice typing provider" });
    }
    function setup(app, action) {
        if (!canChoose || !["voxtype", "handy"].includes(app)
                || !["install", "configure", "start-service"].includes(action)) return;
        if (action === "install" && (checking || !apps.some(option => option.id === app && option.canInstall))) return;
        failure = "";
        notice = "";
        installingApp = action === "install" ? app : "";
        actionPending = true;
        system.request({ operation: "voice-action", provider: app, action: action }, function(reply) {
            root.actionPending = false;
            root.installingApp = "";
            if (action === "install") {
                root.failure = reply.ok === true && reply.installed === true ? "" : (reply.reason || "install-failed");
                root.notice = reply.ok === true && reply.installed === true ? "installed" : "";
            } else {
                root.failure = reply.ok ? "" : "setup-failed";
                root.notice = reply.ok && reply.launched ? "opened" : "";
            }
            root.refresh(true);
        }, action === "install" ? 950000 : undefined);
    }
    readonly property bool checking: !!system.reading["voice-apps"]
    property string phase: "idle"
    property var owner: null
    property string activeApp: ""
    signal completed(var target, string text, bool failed)

    function refresh(fresh) {
        if (enabled)
            system.read("voice-apps", function(reply) { root.status = reply; }, fresh === true);
    }
    function start(target, testProvider) {
        const requested = testProvider === "voxtype"
            ? (apps.some(app => app.id === "voxtype" && app.available) ? "voxtype" : "") : provider;
        if (!enabled || phase !== "idle" || !requested || !target || checking || actionPending)
            return;
        owner = target;
        activeApp = requested;
        phase = "starting";
        session.running = true;
    }
    function stop(target) {
        if (target === owner && phase === "recording") {
            phase = "transcribing";
            session.write("stop\n");
        }
    }
    function cancel(target) {
        if (!target || target !== owner)
            return;
        owner = null;
        if (phase !== "starting")
            session.write("cancel\n");
    }
    onEnabledChanged: if (!enabled) cancel(owner)

    function finish(text, failed) {
        const target = owner;
        owner = null;
        activeApp = "";
        phase = "idle";
        if (target)
            completed(target, text, failed);
        refresh(true);
    }
    property Process session: Process {
        id: recorder
        command: ["python3", root.system.config.helperPath.replace(/pentad-files\.py$/, "pentad_voice.py"), root.activeApp]
        stdinEnabled: true
        property bool startedOnce: false
        property var result: null
        onStarted: {
            startedOnce = true;
            result = null;
        }
        onRunningChanged: {
            if (!running && !startedOnce && root.phase === "starting")
                root.finish("", true);
        }
        stdout: SplitParser {
            onRead: function(line) {
                const event = JSON.parse(line);
                if (event.state === "recording") {
                    root.phase = "recording";
                    if (!root.owner)
                        root.session.write("cancel\n");
                } else if (event.state === "done") {
                    recorder.result = event;
                }
            }
        }
        onExited: function(code) {
            startedOnce = false;
            root.finish(result?.text || "", code !== 0 || !result);
        }
    }
}
