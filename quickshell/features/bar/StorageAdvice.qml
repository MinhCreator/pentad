pragma ComponentBehavior: Bound
import QtQuick
import qs.components
import qs.theme
import "../../logic/storage.mjs" as DiskLogic

Column {
    id: root
    required property var services
    required property var options
    required property var report
    required property var choices
    signal selected(var item)
    spacing: Metrics.space2
    readonly property var api: services.capabilities
    readonly property var availability: api && options ? api.available("llm.chat", options) : null
    readonly property bool local: availability && availability.disclosure?.execution === "local" || false
    property string request: ""
    property string response: ""
    property var answer: null
    property bool failed: false

    function stop() {
        const previous = request;
        request = "";
        if (previous && api) api.cancel(previous);
    }
    function ask() {
        if (!api || !availability?.available || request || !report) return;
        // A separate request keeps the report out of persisted drafts and chat history.
        const messages = DiskLogic.prompt(report, choices, local, (local && question.text) || services.text("How can I free disk space?"));
        response = "";
        answer = null;
        failed = false;
        request = api.call("llm.chat", {messages}, options);
    }
    onReportChanged: { stop(); answer = null; failed = false; }
    onVisibleChanged: if (!visible) stop()
    Component.onDestruction: stop()
    Connections {
        target: root.api || null
        function onPartial(requestId, chunk) {
            if (requestId === root.request && chunk.text) root.response += chunk.text;
        }
        function onCommandFinished(requestId, result) {
            if (!root.request || requestId !== root.request) return;
            root.request = "";
            root.answer = result.ok ? DiskLogic.suggestion(root.response, root.choices) : null;
            root.failed = !root.answer;
        }
    }
    PentadText {
        width: parent.width
        role: "caption"
        color: Theme.tokens.textMuted
        text: !root.availability?.available ? root.services.text("Connect a chat model for suggestions.")
            : root.local ? root.services.text("Local model · Your question, folder names and sizes")
            : root.services.text("Cloud model · Only anonymous disk and memory statistics are shared.")
    }
    PentadTextField {
        id: question
        fill: Theme.tokens.surfaceOverlay
        visible: root.local && !!root.availability?.available
        width: parent.width
        maximumLength: 500
        placeholderText: root.services.text("How can I free disk space?")
        onAccepted: root.ask()
    }
    PentadButton {
        restFill: Theme.tokens.surfaceOverlay
        objectName: "storage-ask"
        visible: !!root.availability?.available
        text: root.request ? root.services.text("Stop") : root.services.text("Ask AI")
        onClicked: root.request ? root.stop() : root.ask()
    }
    PentadText {
        width: parent.width
        visible: root.failed || !!root.answer
        text: root.failed ? root.services.text("No valid suggestion. Try again.") : root.answer?.advice || ""
    }
    Repeater {
        model: root.answer?.rows || []
        delegate: PentadButton {
            restFill: Theme.tokens.surfaceOverlay
            required property var modelData
            objectName: "storage-suggestion"
            width: parent.width
            text: root.services.text("Review {name}", { name: modelData.source })
            onClicked: root.selected(modelData)
        }
    }
}
