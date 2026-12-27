import QtQuick
import Quickshell.Io
import "../logic/voice-typing.mjs" as Voice

// A single microphone session belongs to the chat that requested it.
QtObject {
    id: root
    required property var system
    readonly property bool enabled: !system.preview && !system.safeMode
    property var status: null
    property string preferred: ""
    readonly property var apps: Voice.choices(status, preferred)
    readonly property string provider: apps[0].installed ? apps[0].id : ""
    readonly property bool checking: !!system.reading["voice-apps"]
    property string phase: "idle"
    property var owner: null
    property string activeApp: ""
    signal completed(var target, string text, bool failed)

    function refresh() {
        if (enabled)
            system.read("voice-apps", function(reply) { root.status = reply; });
    }
    function start(target) {
        if (!enabled || phase !== "idle" || !provider || !target)
            return;
        owner = target;
        activeApp = provider;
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
        phase = "idle";
        if (target)
            completed(target, text, failed);
        if (failed)
            refresh();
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
