pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import "../logic/studio-card-contract.mjs" as Rules

// A single trusted renderer shared by the shell widget and Settings review.
// Every block is rendered as plain text or a bounded local shape. No Loader, URL or actions.
Item {
    id: root
    property var document: null
    property date clockDate: new Date(2000, 0, 1, 9, 41)
    readonly property var parsed: Rules.parseStudioCard(document)
    readonly property var design: parsed.ok ? parsed.file.design : null
    readonly property bool centered: design?.align === "center"
    readonly property int inset: design?.density === "compact" ? Metrics.space2 : Metrics.space3
    readonly property color accent: design ? design.accent : Theme.tokens.accent
    implicitWidth: 240
    implicitHeight: body.implicitHeight + 2 * inset
    clip: true
    Accessible.role: Accessible.StaticText
    Accessible.name: parsed.ok ? parsed.file.manifest.name : "Invalid Studio card"
    ContinuousSurface {
        anchors.fill: parent
        fill: Theme.tokens.surfaceRaised
        extent: Metrics.radiusCard
    }
    Column {
        id: body
        x: root.inset
        y: root.inset
        width: Math.max(0, root.width - 2 * root.inset)
        spacing: root.design?.density === "compact" ? Metrics.space1 : Metrics.space2
        PentadText {
            visible: !root.parsed.ok
            width: parent.width
            text: "Invalid Studio card"
            color: Theme.tokens.textMuted
        }
        Repeater {
            model: root.design?.blocks || []
            delegate: Column {
                id: block
                required property var modelData
                width: body.width
                spacing: Metrics.space1
                PentadText {
                    width: parent.width
                    text: block.modelData.type === "text" ? block.modelData.text : block.modelData.type === "clock" ? Qt.formatTime(root.clockDate, block.modelData.format === "24h" ? "HH:mm" : "h:mm AP") : block.modelData.type === "date" ? Qt.formatDate(root.clockDate, block.modelData.format === "short" ? "dd.MM.yyyy" : "dddd, d MMMM") : block.modelData.label + " · " + block.modelData.value + "%"
                    textFormat: Text.PlainText
                    role: block.modelData.type === "text" ? block.modelData.style : block.modelData.type === "date" ? "caption" : block.modelData.type === "clock" ? "display" : "body"
                    horizontalAlignment: root.centered ? Text.AlignHCenter : Text.AlignLeft
                    color: role === "caption" ? Theme.tokens.textMuted : Theme.tokens.textStrong
                    font.weight: role === "title" || role === "display" ? Font.Medium : Font.Normal
                    font.features: ({
                            tnum: 1
                        })
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Rectangle {
                    visible: block.modelData.type === "meter"
                    width: parent.width
                    height: visible ? 6 : 0
                    radius: height / 2
                    color: Theme.tokens.surfaceOverlay
                    Rectangle {
                        height: parent.height
                        width: parent.visible ? parent.width * block.modelData.value / 100 : 0
                        radius: parent.radius
                        color: root.accent
                    }
                }
            }
        }
    }
}
