pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import qs.components
import qs.theme

Column {
    id: root
    required property var services
    required property bool syncPage
    required property real viewportHeight
    signal revealRequested(Item item)
    readonly property var links: services.networkSettings.links
    readonly property var tail: links.status?.tail || ({})
    readonly property var sync: links.status?.sync || ({})
    readonly property bool connected: tail.state === "Running"
    readonly property bool writable: links.writable && !links.busy
    readonly property var peers: !syncPage && connected ? tail.peers || [] : []
    readonly property var exits: peers.filter(p => p.exit || p.selected)
    readonly property var devices: syncPage ? sync.devices || [] : peers.filter(p => !p.exit && !p.selected)
    readonly property var folders: syncPage ? sync.folders || [] : []
    readonly property bool empty: syncPage ? !sync.ok || (!folders.length && !devices.length) : !tail.ok
    readonly property string waiting: links.writable || links.busy ? t("Loading…") : t("Unavailable")
    spacing: Metrics.space1

    function t(source, args) { return services.text(source, args); }
    property var held: null
    Component.onCompleted: { held = links; held.viewers++; }
    Component.onDestruction: if (held) held.viewers--

    component Note: PentadText {
        width: root.width
        leftPadding: Metrics.space3
        rightPadding: Metrics.space3
        topPadding: Metrics.space2
        bottomPadding: Metrics.space1
        role: "caption"
        color: Theme.tokens.textMuted
    }

    component Entry: Item {
        id: entry
        required property string title
        required property string detail
        property string action
        property bool available: true
        property bool highlighted: false
        property bool fault: false
        property color actionFill: Theme.tokens.surfaceOverlay
        signal invoked()
        width: root.width
        height: Metrics.controlLarge
        Column {
            x: Metrics.space3
            width: Math.max(0, (button.visible ? button.x - Metrics.space2 : entry.width - Metrics.space3) - x)
            anchors.verticalCenter: parent.verticalCenter
            PentadText {
                width: parent.width
                text: entry.title
                solid: true
                font.weight: Font.Medium
                elide: Text.ElideMiddle
                wrapMode: Text.NoWrap
            }
            PentadText {
                width: parent.width
                text: entry.detail
                solid: true
                role: "caption"
                color: entry.fault ? Theme.tokens.error : entry.highlighted ? Theme.tokens.accent : Theme.tokens.textMuted
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }
        PentadButton {
            id: button
            visible: !!entry.action
            x: entry.width - width - Metrics.space3
            width: Math.min(implicitWidth, entry.width * 0.48)
            anchors.verticalCenter: parent.verticalCenter
            controlHeight: Metrics.controlSmall
            restFill: entry.actionFill
            onVisualFocusChanged: if (visualFocus) root.revealRequested(entry)
            text: entry.action
            accessibleName: entry.action + " · " + entry.title
            requestedEnabled: root.writable && entry.available
            onClicked: entry.invoked()
        }
    }

    Note {
        id: failure
        visible: root.links.failedService === (root.syncPage ? "sync" : "tail")
        text: root.t("Could not apply the change. Check service permissions and try again.")
        color: Theme.tokens.error
    }
    PentadEmptyState {
        visible: root.empty
        width: root.width
        height: Math.max(implicitHeight, root.viewportHeight - (failure.visible ? failure.height + root.spacing : 0))
        iconSource: root.syncPage ? Qt.resolvedUrl("../../assets/icons/material/tools/folder-open-symbolic.svg")
            : Qt.resolvedUrl("../../assets/icons/material/network/vpn-lock-symbolic.svg")
        text: !root.links.status ? root.waiting : !root.syncPage ? root.t("Tailscale unavailable")
            : root.sync.ok ? root.t("No shared folders") : root.t("Syncthing unavailable. Check the local API.")
    }
    Rectangle {
        visible: !root.syncPage && !root.empty
        width: root.width
        height: connection.height + 2 * Metrics.space1
        radius: Metrics.radiusMedium
        color: Theme.tokens.surfaceOverlay
        Entry {
            id: connection
            actionFill: Theme.tokens.surfaceRaised
            y: Metrics.space1
            title: root.connected ? root.t("This computer") : "Tailscale"
            detail: root.connected ? [root.t("Connected"), root.tail.ip].filter(Boolean).join(" · ")
                : root.tail.state === "NeedsLogin" ? root.t("Sign in to Tailscale")
                : root.tail.state === "Starting" ? root.t("Loading…") : root.t("Disconnected")
            highlighted: root.connected
            action: root.connected ? root.t("Disconnect") : root.tail.state === "Stopped" ? root.t("Connect") : ""
            onInvoked: root.links.refresh(root.connected ? "down" : "up")
        }
    }
    Note {
        visible: !root.syncPage && root.connected && !root.peers.length
        text: root.t("No devices")
    }
    Note {
        visible: root.exits.length > 0
        text: root.t("Exit node for the whole system")
    }
    Repeater {
        model: ScriptModel { values: root.exits.map(p => p.ip) }
        delegate: Entry {
            required property string modelData
            readonly property var peer: root.exits.find(p => p.ip === modelData) || ({})
            title: peer.name || modelData
            detail: peer.selected ? root.t("In use") + (peer.online ? "" : " · " + root.t("Offline"))
                : peer.online ? root.t("Online") : root.t("Offline")
            highlighted: !!peer.selected
            fault: !!peer.selected && !peer.online
            action: peer.selected ? root.t("No exit node") : root.t("Use exit node")
            available: !!peer.selected || !!peer.online
            onInvoked: root.links.refresh("exit", peer.selected ? "" : modelData)
        }
    }
    Note {
        visible: root.syncPage && !root.empty
        text: root.folders.length ? root.t("Shared folders") : root.t("No shared folders")
    }
    Repeater {
        model: ScriptModel { values: root.folders.map(f => f.id) }
        delegate: Entry {
            required property string modelData
            readonly property var folder: root.folders.find(f => f.id === modelData) || ({})
            title: folder.name || modelData
            detail: folder.paused ? root.t("Paused") : folder.error ? root.t("Sync error")
                : folder.percent === 100 ? root.t("In sync") : folder.percent + "%"
            highlighted: !folder.paused && !folder.error
            fault: !!folder.error
            action: folder.paused ? root.t("Resume") : root.t("Pause")
            onInvoked: root.links.refresh(folder.paused ? "resume" : "pause", modelData)
        }
    }
    Note {
        visible: root.devices.length > 0
        text: root.t("Devices")
    }
    Repeater {
        model: root.devices
        delegate: Item {
            id: device
            required property var modelData
            width: root.width
            height: Metrics.controlSmall
            PentadText {
                x: Metrics.space3
                width: Math.max(0, stateLabel.x - x - Metrics.space2)
                anchors.verticalCenter: parent.verticalCenter
                text: device.modelData.name
                elide: Text.ElideMiddle
                wrapMode: Text.NoWrap
            }
            PentadText {
                id: stateLabel
                x: parent.width - width - Metrics.space3
                anchors.verticalCenter: parent.verticalCenter
                role: "caption"
                text: device.modelData.online ? root.t("Online") : root.t("Offline")
                color: device.modelData.online ? Theme.tokens.accent : Theme.tokens.textMuted
            }
        }
    }
}
