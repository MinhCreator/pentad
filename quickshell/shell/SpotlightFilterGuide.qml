pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import qs.theme
import qs.components

// This occupies the existing results sheet; there is no second window or nested popover.
Item {
    id: root
    required property var services
    required property var choices
    required property string title
    property int selected: 0
    property bool custom: false
    property string validation: ''
    signal chosen(int index)
    signal submitted(string folder)
    signal canceled()
    function focusInput() { if (custom) folder.forceActiveFocus(); }
    function move(delta) {
        selected = Math.max(0, Math.min(choices.length - 1, selected + delta));
        rows.positionViewAtIndex(selected, ListView.Contain);
    }
    function reset() { selected = 0; rows.positionViewAtBeginning(); folder.text = ''; }
    objectName: 'spotlight-filter-guide'
    PentadText {
        id: heading
        x: 12; y: 8; width: root.width - 24; height: 24
        text: root.title; role: 'caption'; font.weight: Font.Medium
        color: Theme.tokens.textMuted; verticalAlignment: Text.AlignVCenter
    }
    ListView {
        id: rows
        objectName: 'spotlight-filter-guide-rows'
        visible: !root.custom
        x: 4; y: heading.y + heading.height; width: root.width - 8
        height: Math.max(0, Math.floor((footer.y - y) / Metrics.controlLarge) * Metrics.controlLarge)
        model: root.choices; clip: true
        boundsBehavior: Flickable.StopAtBounds
        currentIndex: root.selected
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: ItemDelegate {
            id: row
            required property int index
            required property var modelData
            objectName: 'spotlight-guide-choice-' + index
            width: rows.width; height: Metrics.controlLarge; padding: Metrics.space2
            focusPolicy: Qt.NoFocus
            hoverEnabled: true
            Accessible.name: modelData.title
            onClicked: root.chosen(index)
            background: ContinuousSurface {
                x: 2; y: 4; width: row.width - 4; height: row.height - 8
                extent: Metrics.radiusRow; clipContent: false
                fill: row.index === root.selected ? Theme.tokens.layerSelected : row.hovered ? Theme.tokens.layerHover : 'transparent'
            }
            contentItem: Item {
                PentadIcon {
                    id: glyph
                    anchors.verticalCenter: parent.verticalCenter
                    x: 5; width: 18; height: 18; pixelSize: Metrics.exposedIcon
                    source: Qt.resolvedUrl('../assets/icons/' + row.modelData.icon)
                    color: row.index === root.selected ? Theme.tokens.text : Theme.tokens.textMuted
                }
                PentadText {
                    x: 40; anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(0,parent.width - 44 - detail.width - 8)
                    text: row.modelData.title; role: 'body'; wrapMode: Text.NoWrap; elide: Text.ElideRight
                    font.weight: row.index === root.selected ? Font.Medium : Font.Normal
                }
                PentadText {
                    id: detail
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.detail || ''; role: 'caption'; color: Theme.tokens.textMuted
                    width: Math.min(implicitWidth, parent.width * 0.48)
                    horizontalAlignment: Text.AlignRight; wrapMode: Text.NoWrap; elide: Text.ElideRight
                }
            }
        }
        // Values are deliberately kept in this one list, not a series of nested menus.
    }
    Column {
        visible: root.custom
        x: 12; y: heading.y + heading.height + 8
        width: Math.min(root.width - 24, 480)
        spacing: Metrics.space2
        PentadText {
            width: parent.width; text: root.services.text('Enter a folder inside your home directory.')
            role: 'body'; wrapMode: Text.WordWrap
        }
        PentadTextField {
            id: folder
            objectName: 'spotlight-custom-folder'
            width: parent.width; height: 44
            placeholderText: root.services.text('e.g. Documents/Projects')
            maximumLength: 192
            onAccepted: root.submitted(text)
            Keys.priority: Keys.BeforeItem
            Keys.onEscapePressed: event => { root.canceled(); event.accepted = true; }
        }
        PentadText {
            visible: !!root.validation; width: parent.width; text: root.validation
            role: 'caption'; color: Theme.tokens.error; wrapMode: Text.WordWrap
        }
        PentadButton {
            text: root.services.text('Apply filter'); variant: 'primary'
            onClicked: root.submitted(folder.text)
        }
    }
    PentadText {
        id: footer
        anchors.bottom: parent.bottom; anchors.bottomMargin: Metrics.space2
        x: 12; width: root.width - 24
        text: (!root.custom && root.validation) || root.services.text(root.custom ? 'Enter to apply · Esc to close' : '↑↓ Choose · Enter Select · Esc Close')
        role: 'caption'; color: !root.custom && root.validation ? Theme.tokens.error : Theme.tokens.textMuted; elide: Text.ElideRight
    }
}
