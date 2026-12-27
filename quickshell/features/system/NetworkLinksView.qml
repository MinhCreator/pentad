pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import qs.components
import qs.theme

Column {
    id: root
    required property var services
    readonly property var links: services.networkSettings.links
    readonly property var tail: links.status?.tail || ({})
    readonly property var sync: links.status?.sync || ({})
    readonly property bool connected: tail.state === "Running"
    readonly property bool writable: links.writable && !links.busy
    spacing: Metrics.space2
    function t(source, args) { return services.text(source, args); }
    property var held: null
    Component.onCompleted: { held = links; held.viewers++; }
    Component.onDestruction: if (held) held.viewers--

    component Note: PentadText {
        width: root.width
        role: "caption"
        color: Theme.tokens.textMuted
    }
    component Line: Row {
        id: line
        property string label
        property string action
        property bool available: true
        signal pressed()
        width: root.width
        spacing: Metrics.space2
        PentadText {
            width: line.width - (button.visible ? button.width + line.spacing : 0)
            anchors.verticalCenter: parent.verticalCenter
            text: line.label
        }
        PentadButton {
            id: button
            visible: !!line.action
            width: Math.min(implicitWidth, line.width * 0.48)
            controlHeight: Metrics.controlSmall
            text: line.action
            accessibleName: line.action + " · " + line.label
            requestedEnabled: root.writable && line.available
            onClicked: line.pressed()
        }
    }
    Note {
        visible: root.links.failed
        text: root.t("Could not apply the change. Check service permissions and try again.")
        color: Theme.tokens.error
    }
    Line {
        label: "Tailscale" + (root.connected ? " · " + root.tail.ip : "")
        action: root.connected ? root.t("Disconnect") : root.tail.state === "Stopped" ? root.t("Connect") : ""
        onPressed: root.links.refresh(root.connected ? "down" : "up")
    }
    Note {
        visible: !root.connected
        text: !root.links.status ? root.t("Loading…") : !root.tail.ok ? root.t("Tailscale unavailable")
            : root.tail.state === "NeedsLogin" ? root.t("Sign in to Tailscale")
            : root.tail.state === "Starting" ? root.t("Loading…") : root.t("Disconnected")
    }
    Note {
        visible: root.connected && !root.tail.peers?.length
        text: root.t("No devices")
    }
    Note {
        visible: root.connected && (root.tail.peers || []).some(p => p.exit || p.selected)
        text: root.t("Exit node for the whole system")
    }
    PentadButton {
        visible: root.connected && (root.tail.peers || []).some(p => p.selected)
        width: root.width
        text: root.t("No exit node")
        requestedEnabled: root.writable
        onClicked: root.links.refresh("exit", "")
    }
    Repeater {
        model: ScriptModel { values: root.connected ? (root.tail.peers || []).map(p => p.ip) : [] }
        delegate: Line {
            required property string modelData
            readonly property var peer: (root.tail.peers || []).find(p => p.ip === modelData) || ({})
            label: (peer.name || "") + " · " + (peer.online ? root.t("Online") : root.t("Offline"))
            action: peer.selected ? root.t("In use") : peer.exit ? root.t("Use exit node") : ""
            available: peer.online === true && !peer.selected
            onPressed: root.links.refresh("exit", modelData)
        }
    }
    PentadText { text: "Syncthing"; role: "section" }
    Note {
        visible: !root.sync.ok || !root.sync.folders?.length
        text: !root.links.status ? root.t("Loading…") : root.sync.ok ? root.t("No shared folders")
            : root.t("Syncthing unavailable. Check the local API.")
    }
    Repeater {
        model: ScriptModel { values: (root.sync.folders || []).map(f => f.id) }
        delegate: Line {
            required property string modelData
            readonly property var folder: (root.sync.folders || []).find(f => f.id === modelData) || ({})
            label: (folder.name || "") + " · " + (folder.paused ? root.t("Paused")
                : folder.error ? root.t("Sync error") : folder.percent + "%")
            action: folder.paused ? root.t("Resume") : root.t("Pause")
            onPressed: root.links.refresh(folder.paused ? "resume" : "pause", modelData)
        }
    }
    Repeater {
        model: root.sync.devices || []
        delegate: Note {
            required property var modelData
            text: modelData.name + " · " + (modelData.online ? root.t("Online") : root.t("Offline"))
        }
    }
    PentadButton {
        width: root.width
        text: root.t("Refresh")
        pending: root.links.busy
        onClicked: root.links.refresh()
    }
}
