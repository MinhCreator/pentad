import QtQuick
import Quickshell.Io

QtObject {
    id: root
    required property bool preview
    required property bool safeMode
    property var result: null
    property var review: null
    property bool failed: false
    property bool completed: false
    property string mode: ""
    readonly property bool busy: reader.running
    readonly property bool enabled: !preview && !safeMode
    readonly property string helper: decodeURIComponent(Qt.resolvedUrl("../helpers/pentad_storage.py").toString().replace(/^file:\/\//, ""))

    function run(operation, args) {
        if (busy || !enabled) return;
        failed = false;
        completed = false;
        review = null;
        mode = operation;
        process.launched = false;
        reader.command = ["python3", "-I", helper, JSON.stringify(Object.assign({mode: operation}, args || {}))];
        reader.running = true;
    }
    function cancel() {
        if (busy && mode !== "apply") {
            mode = "";
            reader.signal(15);
        }
    }
    Component.onCompleted: run("refresh")
    Component.onDestruction: cancel()
    onEnabledChanged: if (!enabled) cancel()

    property Timer deadline: Timer {
        interval: root.mode === "apply" ? 3600000 : root.mode === "refresh" ? 10000 : 180000
        running: root.reader.running
        onTriggered: root.reader.signal(15)
    }
    property Process reader: Process {
        id: process
        property bool launched: false
        stdout: StdioCollector { id: output }
        stderr: StdioCollector {}
        onStarted: launched = true
        onRunningChanged: if (!running && !launched && root.mode) root.failed = true
        onExited: function(code, status) {
            if (!root.mode) return;
            try {
                const data = JSON.parse(output.text);
                if (code !== 0 || !data || data.error) throw new Error();
                if (root.mode === "plan" && data.review) root.review = data.review;
                else if (Array.isArray(data.volumes) && data.swap) {
                    root.result = data;
                    root.completed = root.mode === "apply";
                } else throw new Error();
            } catch (error) {
                root.failed = true;
            }
        }
    }
}
