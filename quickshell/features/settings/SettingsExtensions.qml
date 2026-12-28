pragma ComponentBehavior: Bound
import QtQuick
import qs.components
import qs.theme
import "../../logic/extension-permissions-ui.mjs" as Permissions

// Installed executable contributions, not widget placement or an installer. Opening the page
// only reads the registry. A write originates at exactly one user-operated switch.
Column {
    id: root
    required property var services
    readonly property var manager: services?.plugins?.extensions ?? null
    readonly property var packages: {
        if (!manager)
            return [];
        const revision = manager.revision;
        return Array.isArray(manager.items) ? manager.items : [];
    }
    readonly property bool safe: !!services?.safeMode || !!services?.plugins?.safeMode
    readonly property bool preview: !!services?.preview
    readonly property bool unavailable: !manager || manager.available === false
    readonly property bool locked: unavailable || safe || preview
    readonly property bool scanning: !!manager?.busy
    readonly property string scanError: manager?.error || ""
    property string pendingKey: ""
    property string failedKey: ""
    property string feedbackOwner: ""
    property string feedbackRevision: ""
    property string notice: ""
    property string openOwner: ""
    property bool picked: false

    width: parent ? parent.width : 0
    objectName: "settings-panel-extensions"
    spacing: Metrics.space3
    topPadding: Metrics.space3
    bottomPadding: Metrics.space3
    function t(source, args) {
        return root.services.text(source, args);
    }
    function key(owner, id) {
        return JSON.stringify([owner, id]);
    }
    function canChange(item) {
        return !root.locked && !root.scanning && !root.scanError && root.pendingKey === "" && item?.available === true && !!item.ownerId && !!item.revision;
    }
    function request(item, id, desired) {
        if (!root.canChange(item))
            return;
        const key = root.key(item.ownerId, id);
        root.failedKey = "";
        root.notice = "";
        root.feedbackOwner = item.ownerId;
        root.feedbackRevision = item.revision;
        root.pendingKey = key;
        // Only a matching receipt ends this pending state. Rejected/stale intents never
        // change a grant locally. The switch reflects the host snapshot, including on failure.
        if (!root.manager.setGrant(item.ownerId, id, desired, item.revision)) {
            root.pendingKey = "";
            root.failedKey = key;
            root.notice = root.t("Permission was not changed. Refresh and review it again.");
        }
    }
    function clearFeedback() {
        root.pendingKey = "";
        root.failedKey = "";
        root.notice = "";
        root.feedbackOwner = "";
        root.feedbackRevision = "";
    }
    onPackagesChanged: {
        if (root.failedKey && !root.packages.some(p => p.ownerId === root.feedbackOwner && p.revision === root.feedbackRevision))
            root.clearFeedback();
    }
    onManagerChanged: root.clearFeedback()
    onLockedChanged: if (locked)
        root.clearFeedback()

    Connections {
        target: root.manager
        function onGrantFinished(ownerId, id, ok, reason) {
            const key = root.key(ownerId, id);
            if (root.pendingKey !== key)
                return;
            root.pendingKey = "";
            root.failedKey = ok ? "" : key;
            root.notice = ok ? "" : Permissions.grantError(reason, root.t);
        }
    }

    PentadSectionHeader {
        x: Metrics.settingsRowInset
        width: Math.max(0, root.width - 2 * x)
        text: root.t("Installed extensions")
        count: root.locked || root.scanning || root.scanError ? -1 : root.packages.length
        PentadButton {
            objectName: "extensions-refresh"
            text: root.t("Refresh")
            accessibleName: root.t("Refresh installed extensions")
            variant: "quiet"
            controlHeight: Metrics.controlSmall
            requestedEnabled: !root.locked && !root.scanning && root.pendingKey === ""
            onClicked: {
                root.clearFeedback();
                root.manager.refresh();
            }
        }
    }
    PentadText {
        objectName: "extensions-trust"
        x: Metrics.settingsRowInset
        width: Math.max(0, root.width - 2 * x)
        text: root.t("Extension programs run as you, without a sandbox. Permissions are off after installation or an update.")
        color: Theme.tokens.textMuted
        role: "caption"
    }
    PentadText {
        objectName: "extensions-status"
        x: Metrics.settingsRowInset
        width: Math.max(0, root.width - 2 * x)
        text: root.safe ? root.t("Extensions are paused in safe mode.") : root.preview ? root.t("Permissions cannot be changed in preview.") : root.unavailable ? root.t("Extension service unavailable") : root.notice ? root.notice : root.scanError ? root.t("Could not read installed extensions. Try refreshing.") : root.scanning ? root.t("Reading installed extensions…") : ""
        visible: text !== ""
        color: !root.locked && (root.notice !== "" || root.scanError !== "") ? Theme.tokens.error : Theme.tokens.textMuted
        role: "caption"
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }
    PentadEmptyState {
        objectName: "extensions-empty"
        width: root.width
        visible: !root.locked && !root.scanning && !root.scanError && !root.packages.length
        text: root.t("No installed extensions or widgets provide actions or background tasks yet.")
        iconSource: Qt.resolvedUrl("../../assets/icons/tabler/puzzle-symbolic.svg")
        actionText: root.t("Create an extension")
        actionButton.objectName: "extension-create-guide"
        actionButton.accessibleName: root.t("Read the extension author guide")
        onActionRequested: {
            if (!Qt.openUrlExternally("https://github.com/maxxxbond/pentad/blob/main/docs/development/create-an-extension.md"))
                root.notice = root.t("Could not open the extension guide in your browser.");
        }
    }
    KeyedRows {
        id: owners
        keyField: "ownerId"
        items: root.packages
    }
    Column {
        id: list
        width: root.width
        Repeater {
            model: owners.model
            delegate: Column {
                id: pack
                required property string key
                readonly property var item: owners.item(key)
                readonly property var actions: Array.isArray(item?.actions) ? item.actions : []
                readonly property var job: item?.background || null
                readonly property string owner: String(item?.ownerId || "")
                readonly property string title: String(item?.title || owner)
                readonly property string stateText: Permissions.itemStatus(item, root.t)
                readonly property int grantCount: actions.filter(a => a && a.enabled === true).length + (job?.enabled === true ? 1 : 0)
                readonly property bool expanded: root.picked ? root.openOwner === owner && owner !== "" : root.packages.length === 1
                width: list.width

                PentadSeparator {
                    width: parent.width
                    horizontalInset: Metrics.settingsRowInset
                }
                PentadListRow {
                    objectName: "extension-owner-" + pack.owner
                    width: pack.width
                    title: pack.title
                    leftPadding: Metrics.settingsRowInset
                    rightPadding: Metrics.settingsRowInset
                    subtitle: [pack.item?.kind === "widget" ? root.t("Widget") : root.t("Extension"), pack.owner, pack.item?.version].filter(Boolean).join(" · ")
                    iconSource: Qt.resolvedUrl("../../assets/icons/tabler/puzzle-symbolic.svg")
                    Accessible.description: [subtitle, pack.stateText, pack.expanded ? root.t("Expanded") : root.t("Collapsed")].filter(Boolean).join(". ")
                    onActivated: {
                        root.openOwner = pack.expanded ? "" : pack.owner;
                        root.picked = true;
                    }
                    PentadText {
                        anchors.verticalCenter: parent.verticalCenter
                        text: !pack.item?.available ? root.t("Unavailable") : pack.item?.reason === "changed" ? root.t("Review changes") : pack.grantCount ? root.t("{count} on", {
                            count: pack.grantCount
                        }) : root.t("Off")
                        role: "caption"
                        color: pack.grantCount && pack.item?.available && !root.locked ? Theme.tokens.accent : Theme.tokens.textMuted
                    }
                    PentadChevron {
                        anchors.verticalCenter: parent.verticalCenter
                        direction: pack.expanded ? "down" : "right"
                    }
                }
                Loader {
                    width: pack.width
                    active: pack.expanded
                    visible: active
                    sourceComponent: Column {
                        width: pack.width
                        spacing: Metrics.space1
                        topPadding: Metrics.space1
                        bottomPadding: Metrics.space2
                        PentadText {
                            objectName: "extension-status-" + pack.owner
                            x: Metrics.settingsRowInset
                            width: Math.max(0, pack.width - 2 * x)
                            visible: text !== ""
                            text: pack.stateText
                            role: "caption"
                            color: Theme.tokens.textMuted
                        }
                        SectionLabel {
                            visible: pack.actions.length > 0
                            text: root.t("Spotlight actions")
                        }
                        KeyedRows {
                            id: actionRows
                            items: pack.actions
                        }
                        Repeater {
                            model: actionRows.model
                            delegate: GrantRow {
                                required property string key
                                entry: pack.item
                                grant: actionRows.item(key)
                                grantId: key
                                scope: Permissions.actionScope(grant, root.t)
                            }
                        }
                        SectionLabel {
                            visible: !!pack.job
                            text: root.t("Background task")
                        }
                        GrantRow {
                            visible: !!pack.job
                            entry: pack.item
                            grant: pack.job
                            grantId: "@background"
                            scope: Permissions.backgroundScope(grant, root.t)
                        }
                    }
                }
            }
        }
    }

    component SectionLabel: PentadText {
        x: Metrics.settingsRowInset
        width: parent ? Math.max(0, parent.width - 2 * x) : 0
        topPadding: Metrics.space2
        textFormat: Text.PlainText
        role: "caption"
        font.weight: Font.DemiBold
        color: Theme.tokens.textMuted
        Accessible.role: Accessible.Heading
    }

    component GrantRow: Item {
        id: row
        required property var entry
        required property var grant
        required property var scope
        required property string grantId
        readonly property string owner: String(entry?.ownerId || "")
        readonly property string title: String(grant?.title || grantId)
        readonly property bool granted: grant?.enabled === true
        readonly property string grantKey: root.key(owner, grantId)
        width: parent ? parent.width : 0
        implicitHeight: Math.max(Metrics.settingsRowMinHeight, description.implicitHeight + 2 * Metrics.space2)
        Column {
            id: description
            anchors.left: parent.left
            anchors.leftMargin: Metrics.settingsRowInset
            anchors.right: control.left
            anchors.rightMargin: Metrics.space3
            anchors.verticalCenter: parent.verticalCenter
            spacing: Metrics.space1
            PentadText {
                width: parent.width
                text: row.title
                solid: true
            }
            PentadText {
                width: parent.width
                text: row.scope.text
                role: "caption"
                color: Theme.tokens.textMuted
            }
        }
        PentadToggle {
            id: control
            objectName: "extension-grant-" + row.owner + "-" + row.grantId
            anchors.right: parent.right
            anchors.rightMargin: Metrics.settingsRowInset
            anchors.verticalCenter: parent.verticalCenter
            accessibleName: root.t("{extension}: {action}", {
                extension: row.entry?.title || row.owner,
                action: row.title
            })
            Accessible.description: [row.scope.text, pending ? pendingDescription : root.failedKey === row.grantKey ? root.notice : ""].filter(Boolean).join(" ")
            checked: row.granted
            pending: root.pendingKey === row.grantKey
            pendingDescription: root.t("In progress")
            requestedEnabled: !!row.grant && root.canChange(row.entry) && (row.scope.known || row.granted)
            onToggled: {
                const desired = checked;
                checked = Qt.binding(() => row.granted);
                root.request(row.entry, row.grantId, desired);
            }
        }
    }
}
