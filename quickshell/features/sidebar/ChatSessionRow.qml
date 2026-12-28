pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.theme
import '../../logic/activity-feed.mjs' as Feed

Item {
    id: root
    required property var feed
    required property var group
    readonly property bool opened: feed.disclosed(group.key, false)
    readonly property bool reviewing: !!feed.review && feed.review.sessionId === group.sessionId
    readonly property bool waiting: feed.pendingSession === group.sessionId
    readonly property string notice: feed.noticeSession === group.sessionId ? feed.sessionNotice : ''
    readonly property var entries: reviewing ? (feed.review.entries || []) : (group.members || []).map(m => m.entry)
    readonly property var facts: entries.reduce((all, entry) => all.concat(Feed.changeFacts(entry, feed.t)
        .map(f => Object.assign({}, f, { undone: !!entry.undone }))), [])
    readonly property bool reverted: facts.length > 0 && facts.every(f => f.undone)
    readonly property string countText: feed.plural(facts.length, '{count} change', '{count} changes')
    readonly property bool canReview: opened && !waiting && !reverted && !!feed.journal && feed.journal.active !== false
    readonly property bool compactHeader: width < 304
    readonly property int inset: width < 282 ? Metrics.space6 : Metrics.space6 + Metrics.space4
    property bool detailsOpen: false
    onReviewingChanged: detailsOpen = false
    implicitHeight: layout.implicitHeight
    height: implicitHeight

    function valueText(fact, before) {
        const friendly = before ? fact.before : fact.after;
        const raw = before ? fact.rawBefore : fact.rawAfter;
        // The shared friendly formatter bounds strings to 80 characters without adding an ellipsis.
        if (root.reviewing && (friendly === '—' || (String(friendly).length >= 80 && String(raw).length > String(friendly).length)))
            return raw === undefined ? friendly : raw;
        return friendly;
    }
    readonly property string sourceHeading: feed.t(reviewing ? 'Recorded' : 'Before')
    readonly property string targetHeading: feed.t(reviewing ? 'Restore to' : 'After')

    // The focused session is one surface. Confirmation controls belong to its header,
    // not to a floating footer that shifts every subsequent conversation down.
    Rectangle {
        anchors.fill: parent
        visible: root.reviewing
        color: Theme.tokens.layerWell
        radius: Metrics.radiusMedium
    }
    Column {
        id: layout
        width: parent.width
        ChatGroupRow {
            id: header
            width: parent.width
            objectName: 'chat-session-' + root.group.sessionId
            title: root.feed.t(root.group.title)
            subtitle: root.reverted ? root.feed.t('Undone') : root.reviewing ? root.feed.t('Review changes') : root.countText
            stamp: root.feed.ago(root.group.at)
            glyph: root.feed.icon('tools/tune')
            expanded: root.opened
            hint: root.feed.t(expanded ? 'Collapse changes' : 'Expand changes')
            trailingControl: root.reviewing ? (root.compactHeader ? null : reviewControls) : root.canReview ? undoControl : null
            background: Rectangle {
                radius: Metrics.radiusMedium
                color: header.down || header.visualFocus ? Theme.tokens.layerPressed
                    : header.hovered ? Theme.tokens.layerHover
                    : header.expanded && !root.reviewing ? Qt.alpha(Theme.tokens.accent, 0.075) : 'transparent'
            }
            onClicked: {
                if (root.opened && root.reviewing) root.feed.dismissReview();
                root.feed.disclose(root.group.key, false);
            }
        }
        Loader {
            // Only small panels need an additional action line. It stays inside the same card,
            // before the changes, and never competes with the session's title.
            width: parent.width
            active: root.reviewing && root.compactHeader
            visible: active
            height: active ? Metrics.controlSmall : 0
            sourceComponent: Item {
                Row {
                    anchors.right: parent.right
                    anchors.rightMargin: Metrics.space2
                    spacing: Metrics.space1
                    ReviewActions {}
                }
            }
        }
        Loader {
            width: parent.width
            active: root.opened
            visible: active
            height: active && item ? item.implicitHeight : 0
            sourceComponent: Column {
                width: parent.width
                Repeater {
                    model: root.facts
                    delegate: Item {
                        id: fact
                        required property var modelData
                        required property int index
                        width: parent.width
                        height: words.implicitHeight + Metrics.space2
                        ChatConnector {
                            x: Metrics.space3
                            width: root.inset - x - Metrics.space1
                            height: parent.height
                            last: fact.index === root.facts.length - 1
                            joinY: words.y + label.height / 2
                        }
                        Column {
                            id: words
                            x: root.inset
                            y: Metrics.space1
                            width: Math.max(0, parent.width - x - Metrics.space2)
                            spacing: Metrics.space1
                            Item {
                                width: parent.width
                                readonly property bool inline: label.implicitWidth + summary.naturalWidth + Metrics.space2 <= width
                                height: inline ? Math.max(label.implicitHeight, summary.implicitHeight)
                                    : label.implicitHeight + Metrics.space1 + summary.implicitHeight
                                PentadText {
                                    id: label
                                    objectName: 'chat-session-fact-label'
                                    width: parent.inline ? Math.max(0, parent.width - summary.width - Metrics.space2) : parent.width
                                    y: parent.inline ? (parent.height - height) / 2 : 0
                                    text: fact.modelData.label
                                    color: fact.modelData.undone ? Theme.tokens.textMuted : Theme.tokens.text
                                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                                }
                                Flow {
                                    id: summary
                                    readonly property real naturalWidth: sourceValue.implicitWidth + targetLozenge.implicitWidth + Metrics.space2
                                    width: Math.min(parent.width, naturalWidth)
                                    x: parent.inline ? parent.width - width : 0
                                    y: parent.inline ? (parent.height - implicitHeight) / 2 : label.height + Metrics.space1
                                    spacing: Metrics.space2
                                    PentadText {
                                        id: sourceValue
                                        objectName: 'chat-session-source-value'
                                        width: Math.min(summary.width, implicitWidth)
                                        role: 'caption'
                                        topPadding: Metrics.space1
                                        bottomPadding: Metrics.space1
                                        color: Theme.tokens.textMuted
                                        font.strikeout: !fact.modelData.undone
                                        text: root.valueText(fact.modelData, !root.reviewing)
                                        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                                    }
                                    Rectangle {
                                        id: targetLozenge
                                        width: Math.min(summary.width, implicitWidth)
                                        implicitWidth: targetValue.implicitWidth + 2 * Metrics.space2
                                        height: targetValue.implicitHeight + 2 * Metrics.space1
                                        radius: Math.min(height / 2, Metrics.radiusMedium)
                                        color: Theme.tokens.layerSelected
                                        PentadText {
                                            id: targetValue
                                            objectName: 'chat-session-target-value'
                                            x: Metrics.space2
                                            y: Metrics.space1
                                            width: Math.max(0, parent.width - 2 * Metrics.space2)
                                            role: 'caption'
                                            font.weight: Font.Medium
                                            text: fact.modelData.undone ? root.feed.t('Undone') : root.valueText(fact.modelData, root.reviewing)
                                            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                                        }
                                    }
                                }
                            }
                            Column {
                                visible: root.reviewing && root.detailsOpen
                                width: parent.width
                                spacing: Metrics.space1
                                PentadText {
                                    objectName: 'chat-session-raw-path'
                                    width: parent.width
                                    role: 'caption'
                                    color: Theme.tokens.textMuted
                                    text: fact.modelData.path
                                    wrapMode: Text.WrapAnywhere
                                }
                                PentadText {
                                    width: parent.width
                                    role: 'caption'
                                    color: Theme.tokens.textMuted
                                    text: root.feed.t('Recorded value: {value}', {value:fact.modelData.rawAfter})
                                    wrapMode: Text.WrapAnywhere
                                }
                                PentadText {
                                    width: parent.width
                                    role: 'caption'
                                    text: root.feed.t('Restore to: {value}', {value:fact.modelData.rawBefore})
                                    wrapMode: Text.WrapAnywhere
                                }
                            }
                        }
                        Accessible.role: Accessible.StaticText
                        Accessible.name: [fact.modelData.label,root.sourceHeading,root.valueText(fact.modelData,!root.reviewing),root.targetHeading,root.valueText(fact.modelData,root.reviewing)].join(', ')
                    }
                }
                PentadText {
                    x: root.inset
                    visible: !!text
                    width: Math.max(0, parent.width - x - Metrics.space2)
                    text: root.notice || (root.waiting ? root.feed.t('Restoring…') : '')
                    role: 'caption'
                    color: Theme.tokens.textMuted
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                }
                Item { width: parent.width; height: Metrics.space1 }
            }
        }
    }
    Component {
        id: undoControl
        SessionButton {
            objectName: 'chat-session-preview'
            requestedEnabled: !root.feed.journal?.undoPending && !root.feed.pendingSession
            iconSource: root.feed.icon('screenshot/undo')
            accessibleName: root.feed.t('Undo session')
            width: Metrics.controlSmall
            onClicked: root.feed.reviewSession(root.group)
        }
    }
    Component {
        id: reviewControls
        ReviewActions {}
    }
    component ReviewActions: Row {
        spacing: Metrics.space1
        SessionButton {
            objectName: 'chat-session-details'
            iconSource: Qt.resolvedUrl('../../assets/icons/pentad/info-symbolic.svg')
            accessibleName: root.feed.t(root.detailsOpen ? 'Hide details' : 'Details')
            width: Metrics.controlSmall
            checkable: true
            checked: root.detailsOpen
            Accessible.expandable: true
            Accessible.expanded: root.detailsOpen
            onClicked: root.detailsOpen = !root.detailsOpen
        }
        SessionButton {
            objectName: 'chat-session-confirm'
            requestedEnabled: !!root.feed.review?.ok && !root.feed.journal?.undoPending
            variant: 'primary'
            ink: variantInk
            text: root.feed.t('Restore')
            onClicked: root.feed.restoreSession(root.group)
        }
        SessionButton {
            objectName: 'chat-session-cancel'
            iconSource: root.feed.icon('close')
            accessibleName: root.feed.t('Cancel')
            width: Metrics.controlSmall
            onClicked: root.feed.dismissReview()
        }
    }
    component SessionButton: PentadButton {
        id: button
        controlHeight: Metrics.controlSmall
        iconSize: Metrics.panelIcon
        variant: 'quiet'
        ink: Theme.tokens.textMuted
        focusPolicy: Qt.StrongFocus
        PentadToolTip {
            text: button.accessibleName
            visible: !!button.iconSource.toString() && (button.hovered || button.visualFocus)
        }
        Keys.onReturnPressed: e => { if (!e.isAutoRepeat && enabled) clicked(); }
        Keys.onEnterPressed: e => { if (!e.isAutoRepeat && enabled) clicked(); }
    }
}
