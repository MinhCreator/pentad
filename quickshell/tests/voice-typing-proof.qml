import QtQuick
import qs.features.settings
import qs.theme
import "../logic/voice-typing.mjs" as Voice

Rectangle {
    id: root
    color: Theme.tokens.surface
    property int actions: 0
    property int refreshes: 0
    property string lastAction: ""
    property bool configured: false
    readonly property var installed: configured ? ["voxtype", "handy"] : []
    property string voxtypeState: "daemon-stopped"
    QtObject {
        id: voice
        readonly property bool enabled: true
        readonly property bool canChoose: phase === "idle"
        property bool checking: false
        property bool actionPending: false
        property string preferred: "auto"
        property string phase: "idle"
        property string notice: ""
        property string failure: ""
        property var owner: null
        readonly property var status: ({ ok: true, desktop: "hyprland", installed: root.installed,
            canTerminal: true, canInstall: true,
            providers: { voxtype: { state: root.voxtypeState, service: true, configure: true,
                                   bindingSource: "compositor" },
                         handy: { state: "available", binding:"Ctrl+Alt+Space" } } })
        readonly property var apps: Voice.choices(status, preferred)
        readonly property string provider: Voice.activeProvider(status, preferred)
        signal completed(var target, string text, bool failed)
        function refresh() { ++root.refreshes; }
        function choose(value) { preferred = value; }
        function setup(app, action) { ++root.actions; root.lastAction = app + ":" + action; notice = "opened"; }
        function start(target, testProvider) { if (testProvider === "voxtype") { owner = target; phase = "recording"; } }
        function stop(target) { if (target === owner) { owner = null; phase = "idle"; completed(target, "An example draft.", false); } }
        function cancel(target) { if (target === owner) { owner = null; phase = "idle"; } }
    }
    Flickable {
        anchors.fill: parent
        contentHeight: panel.implicitHeight + 48
        clip: true
        SettingsVoiceTyping {
            id: panel
            x: 24
            y: 24
            width: parent.width - 48
            services: ({ systemSettings: { voice: voice }, text: function(text, args) {
                for (const key in (args || {})) text = text.replace("{" + key + "}", args[key]);
                return text;
            } })
        }
    }
}
