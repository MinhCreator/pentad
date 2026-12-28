pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.theme

// Only the active/hovered row evaluates the registry. Never create an extension-supplied component.
Row {
    id: strip
    required property var controller
    required property var result
    required property int resultIndex
    property int capacity: 1
    property bool revealed: false
    readonly property var offers: revealed ? controller?.rowsFor(result) || [] : []
    signal triggering(Item button)
    spacing: Metrics.space1
    visible: revealed && offers.length > 0
    Repeater {
        model: 2
        delegate: ToolButton {
            id: button
            required property int index
            readonly property var offer: index < strip.capacity ? strip.offers[index] : null
            readonly property string name: offer ? offer.label + (offer.ownerId ? ' · ' + offer.ownerName
                : offer.shortcut ? ' · ' + offer.shortcut : '') : ''
            property var receipt: null
            objectName: offer ? 'spotlight-contribution-' + offer.id + '-' + strip.resultIndex : ''
            visible: !!offer
            width: 28; height: 28
            focusPolicy: Qt.NoFocus
            Accessible.name: name
            Accessible.onPressAction: {
                const exact = strip.controller.arm(offer, strip.resultIndex, true);
                if (exact) { strip.triggering(button); strip.controller.invoke(exact); }
            }
            onPressed: receipt = strip.controller.arm(offer, strip.resultIndex, true)
            onCanceled: receipt = null
            onClicked: {
                const exact = receipt;
                receipt = null;
                if (exact) { strip.triggering(button); strip.controller.invoke(exact); }
            }
            HoverHandler { cursorShape: button.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
            PentadHint { text: button.name; shown: button.hovered }
            background: ContinuousSurface {
                extent: height / 2; clipContent: false
                fill: button.down ? Theme.tokens.layerPressed : button.hovered ? Theme.tokens.layerSelected : 'transparent'
            }
            // ToolButton's native symbolic tint also works without a shader pipeline.
            display: AbstractButton.IconOnly
            padding: 0
            icon.width: Metrics.panelIcon + 2; icon.height: Metrics.panelIcon + 2
            icon.source: offer ? Qt.resolvedUrl('../assets/icons/material/' + offer.glyph) : ''
            icon.color: hovered ? Theme.tokens.text : Theme.tokens.textMuted
        }
    }
}
