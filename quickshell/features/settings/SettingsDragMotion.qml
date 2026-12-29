pragma ComponentBehavior: Bound
import QtQuick
import qs.components
import qs.theme
import "../../logic/hypr-plugin.mjs" as Plugin

// Plugin status for the independent Ring and drag motion switches
// (services/DragMotion.qml). A ring while it builds and loads, a plain line once it runs, the reason
// and Try again when it failed or Hyprland stopped soon after loading it.
Item {
    id: root
    required property var services
    required property var plugin
    readonly property var status: plugin ? plugin.status : Plugin.idle()
    readonly property string line: Plugin.statusText(status)
    objectName: "settings-panel-drag-motion"
    implicitHeight: rows.implicitHeight
    visible: line !== ""

    function t(source, args) {
        return services.text(source, args);
    }

    ContinuousSurface {
        anchors.fill: parent
        fill: Theme.tokens.surfaceRaised
        extent: Metrics.radiusCard
    }

    Column {
        id: rows
        objectName: "settings-section-fields"
        width: parent.width
        SettingsRow {
            width: rows.width
            label: root.t("Status")
            helpText: root.line === "" ? "" : root.t(root.line)
            error: Plugin.isError(root.status)
            errorText: root.line === "" ? "" : root.t(root.line)
            PentadProgressRing {
                objectName: "settings-drag-motion-progress"
                accessibleName: root.t("In progress")
                visible: root.status.phase === "working"
                running: visible
            }
            PentadButton {
                objectName: "settings-drag-motion-retry"
                visible: Plugin.canRetry(root.status)
                controlHeight: Metrics.controlSmall
                restFill: Theme.tokens.surfaceOverlay
                text: root.t("Try again")
                requestedEnabled: !!root.plugin && !root.plugin.busy && !root.services.safeMode
                onClicked: root.plugin.retry()
            }
        }
    }
}
