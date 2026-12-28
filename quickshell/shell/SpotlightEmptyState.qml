pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import qs.components
import "../logic/theme.mjs" as ThemeLogic

// Empty results and recoverable clipboard conditions use the same fixed sheet.
Column {
    id: root
    required property var services
    property string recovery: ""
    property string action: ""
    property bool searching: false
    property bool pending: false
    property bool localFiles: false
    property bool failed: false
    signal triggered()
    readonly property var message: ({
        missing: ['Clipboard needs setup', 'Install the missing clipboard tools.'],
        start: ['Clipboard history is off', 'Save copied items locally for this session.'],
        empty: ['Clipboard history is empty', 'Copy something, then refresh.'],
        timeout: ['Clipboard history is busy', 'Try again in a moment.'],
        permission: ['Cannot read clipboard history', 'Check the permissions of your clipboard database.'],
        failed: ['Cannot read clipboard history', 'Retry without deleting your saved history.'],
        'watch-failed': ['Could not start clipboard history', 'This session may not support clipboard monitoring.'],
        denied: ['Clipboard history is unavailable in this mode', 'Open Pentad normally to use history.']
    })[recovery] || []
    objectName: 'spotlight-empty'
    spacing: 0

    // Keep an ordinary no-match state quiet; only actual recovery gets a primary action.
    Column {
        width: root.width
        visible: root.message.length === 0
        spacing: Metrics.space2
        ContinuousSurface {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 48; height: 48; extent: height / 2; clipContent: false
            fill: Theme.tokens.layerHover
            PentadIcon {
                anchors.centerIn: parent; pixelSize: Metrics.menuActionIcon
                source: Qt.resolvedUrl('../assets/icons/material/media/search-symbolic.svg')
                color: Theme.tokens.textMuted
            }
        }
        PentadText {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.services.text(root.searching ? 'Searching…' : root.failed && root.localFiles ? 'Local search failed'
                : root.localFiles ? 'No matching local files' : 'No results')
            color: Theme.tokens.textMuted
            wrapMode: Text.WordWrap
        }
        PentadText {
            width: parent.width
            visible: root.localFiles && !root.searching && !root.failed
            horizontalAlignment: Text.AlignHCenter
            text: root.services.text('Try another filter or widen the folder.')
            role: 'caption'; color: Theme.tokens.textMuted
            wrapMode: Text.WordWrap
        }
    }

    // One centered axis: the unboxed glyph sits 12 px above the headline. Headline and
    // explanation stay tightly grouped (4 px); the action has its own 24 px rhythm.
    // All lengths except the measure use the existing Pentad scale, not a second visual system.
    Column {
        id: recoveryBlock
        objectName: 'spotlight-recovery-block'
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(root.width, 320)
        visible: root.message.length > 0
        spacing: 0
        Column {
            id: messageGroup
            objectName: 'spotlight-recovery-message'
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width
            spacing: 0
            PentadIcon {
                id: glyph
                objectName: 'spotlight-recovery-icon'
                anchors.horizontalCenter: parent.horizontalCenter
                pixelSize: Metrics.menuActionIcon
                source: Qt.resolvedUrl('../assets/icons/spotlight/clipboard.svg')
                color: Theme.tokens.textMuted
            }
            Item { width: 1; height: Metrics.space3 }
            Column {
                id: typeGroup
                width: parent.width
                spacing: Metrics.space1
                PentadText {
                    id: headline
                    objectName: 'spotlight-recovery-title'
                    width: parent.width
                    role: 'title'
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    text: root.message.length ? root.services.text(root.message[0]) : ''
                    color: Theme.tokens.text
                    wrapMode: Text.WordWrap
                }
                PentadText {
                    id: detail
                    objectName: 'spotlight-recovery-detail'
                    width: parent.width
                    visible: root.message.length > 1
                    horizontalAlignment: Text.AlignHCenter
                    text: visible ? root.services.text(root.message[1]) : ''
                    color: Theme.tokens.textMuted
                    role: 'body'
                    wrapMode: Text.WordWrap
                }
            }
        }
        Item { width: 1; height: Metrics.space5; visible: !!root.action }
        PentadButton {
            objectName: 'spotlight-clipboard-recovery'
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !!root.action
            requestedEnabled: !root.pending
            focusPolicy: Qt.NoFocus
            controlHeight: Metrics.controlLarge
            width: Math.min(parent.width, Math.max(128, implicitWidth))
            variant: 'primary'
            // Use the existing high-contrast accent ink for the principal call to action.
            ink: enabled ? ThemeLogic.farTokens(Theme.tokens).onAccent : variantInk
            text: root.services.text(root.action === 'setup' ? 'Set up' : root.action === 'start' ? 'Activate' : 'Retry')
            accessibleName: root.services.text(root.action === 'setup' ? 'Set up clipboard history'
                : root.action === 'start' ? 'Activate clipboard history' : 'Retry')
            onClicked: root.triggered()
        }
    }
}
