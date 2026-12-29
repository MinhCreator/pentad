pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import qs.components
import qs.theme
import "../../logic/voice-typing.mjs" as Voice

Column {
    id: root
    required property var services
    readonly property var voice: services.systemSettings?.voice || null
    readonly property bool allowed: !!voice?.canChoose
    property string guideFailure: ""
    property string testText: ""
    property string testError: ""
    readonly property bool testing: voice?.owner === root
    spacing: Metrics.space4
    objectName: "settings-voice-typing"

    function t(source, args) { return services.text(source, args); }
    function refresh() {
        guideFailure = "";
        if (voice) voice.notice = "";
        voice?.refresh();
    }
    function appStatus(app) {
        if (!voice?.status || voice.checking || !voice.status.ok) return t("Not checked");
        switch (app.state) {
        case "available": return app.id === "voxtype" ? t("Daemon idle") : t("CLI available");
        case "busy": return t("Busy");
        case "daemon-stopped": return t("Daemon stopped");
        case "unsupported": return t("Update required");
        case "missing": return t("Not installed");
        default: return t("Status unknown");
        }
    }
    function installHint(app) {
        if (!voice?.status?.ok || voice.checking) return t("Checking package availability…");
        if (app.installMethod === "repo") return t("Install {package} from your system repositories.", { package: app.installPackage });
        if (app.installMethod === "aur") return t("Install {package} from the AUR. Review the transaction in the terminal.", { package: app.installPackage });
        if (app.installMethod === "terminal") return t("Review the package and system update in the terminal.");
        switch (app.installReason) {
        case "no-aur-helper": return t("Not in your repositories. An AUR helper (paru or yay) is needed.");
        case "no-package-auth": return t("No package authorization tool was found.");
        case "no-terminal": return t("No terminal app was found to install it in.");
        case "unsupported-system": return t("Pentad can't install it on this system. Install it with your package manager.");
        default: return t("No supported install method was found.");
        }
    }
    function setupError() {
        switch (voice?.failure || "") {
        case "": return "";
        case "save-failed": return t("Could not save provider.");
        case "setup-failed": return t("Could not open setup. Try the setup guide.");
        case "cancelled": case "denied": return t("Installation cancelled.");
        case "install-not-detected": return t("The package manager finished, but the app was not found. Check the installation.");
        case "install-timeout": case "timeout": return t("Installation status is unknown. Check your package manager before retrying.");
        case "no-terminal": return t("No terminal app was found to install it in.");
        default: return t("Install failed. Check your package manager and try again.");
        }
    }
    function guide(app) {
        guideFailure = Qt.openUrlExternally(app.guide) ? "" : t("Could not open the setup guide.");
    }
    Component.onCompleted: if (visible) refresh()
    onVisibleChanged: {
        if (visible) refresh();
        else {
            voice?.cancel(root);
            testText = "";
            testError = "";
        }
    }
    Component.onDestruction: voice?.cancel(root)
    Connections {
        target: root.voice
        function onCompleted(target, text, failed) {
            if (target !== root || !root.visible) return;
            root.testError = failed ? root.t("Dictation failed. Check the app in Input settings.") : "";
            root.testText = failed ? "" : text;
        }
    }

    SettingsSection {
        width: root.width
        title: root.t("Chat dictation")
        prominent: true
        PentadText {
            width: parent.width
            leftPadding: Metrics.settingsRowInset
            rightPadding: Metrics.settingsRowInset
            bottomPadding: Metrics.space2
            color: Theme.tokens.textMuted
            text: root.t("Speak into the microphone button. Review the draft before sending.")
        }
        SettingsRow {
            width: parent.width
            label: root.t("Provider")
            controlWidth: providerChoices.naturalWidth
            Flow {
                id: providerChoices
                readonly property real naturalWidth: {
                    let result = 0;
                    for (const child of children) {
                        if (child.implicitWidth > 0) result += child.implicitWidth + spacing;
                    }
                    return Math.max(0, result - spacing);
                }
                width: parent.width
                spacing: Metrics.space1
                Repeater {
                    model: [{ value: "auto", label: root.t("Automatic") }, { value: "handy", label: "Handy" },
                        { value: "voxtype", label: "Voxtype" }, { value: "off", label: root.t("Off") }]
                    delegate: PentadButton {
                        id: choice
                        required property var modelData
                        objectName: "voice-provider-" + modelData.value
                        controlHeight: Metrics.controlSmall
                        restFill: Theme.tokens.surfaceOverlay
                        checkable: true
                        checked: (root.voice?.preferred || "auto") === modelData.value
                        filledChecked: true
                        text: modelData.label
                        requestedEnabled: root.allowed
                        onClicked: {
                            root.voice.choose(modelData.value);
                            checked = Qt.binding(() => (root.voice?.preferred || "auto") === choice.modelData.value);
                        }
                    }
                }
            }
        }
        SettingsRow {
            width: parent.width
            label: root.t("Status")
            PentadText {
                objectName: "voice-active-status"
                role: "caption"
                color: root.voice?.provider ? Theme.tokens.accent : Theme.tokens.textMuted
                text: root.voice?.preferred === "off" ? root.t("Off")
                    : root.voice?.checking ? root.t("Loading…")
                    : root.voice?.provider === "handy" ? root.t("Handy · paste into chat")
                    : root.voice?.provider === "voxtype" ? root.t("Voxtype · direct draft")
                    : root.t("Set up voice typing")
            }
        }
    }
    SettingsSection {
        width: root.width
        title: root.t("Dictation apps")
        prominent: true
        PentadText {
            width: parent.width
            leftPadding: Metrics.settingsRowInset
            rightPadding: Metrics.settingsRowInset
            bottomPadding: Metrics.space2
            color: Theme.tokens.textMuted
            text: root.t("For system-wide dictation, configure each app’s model, microphone and shortcuts. Pentad does not claim their shortcuts.")
        }
        Repeater {
            model: root.voice?.apps || Voice.choices(null, "auto")
            delegate: Item {
                id: card
                required property var modelData
                readonly property bool selected: root.voice?.provider === modelData.id
                readonly property bool missing: !modelData.installed
                readonly property bool checked: root.voice?.status?.ok === true
                width: root.width
                implicitHeight: body.implicitHeight + 2 * Metrics.space3
                objectName: "voice-card-" + modelData.id
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: Metrics.settingsRowInset
                    anchors.rightMargin: Metrics.settingsRowInset
                    height: 1
                    color: Theme.tokens.outline
                    visible: card.y > 1
                }
                GridLayout {
                    id: body
                    x: Metrics.settingsRowInset
                    y: Metrics.space3
                    width: parent.width - 2 * x
                    columns: width >= 640 ? 2 : 1
                    columnSpacing: Metrics.space4
                    rowSpacing: Metrics.space2
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Metrics.space3
                        Rectangle {
                            Layout.preferredWidth: 40
                            Layout.preferredHeight: 40
                            radius: Metrics.radiusMedium
                            color: card.selected ? Qt.alpha(Theme.tokens.accent, 0.18) : Theme.tokens.surfaceOverlay
                            // Typographic initials, not unofficial provider logos.
                            PentadText {
                                anchors.centerIn: parent
                                role: "section"
                                font.weight: Font.Medium
                                color: card.selected ? Theme.tokens.accent : Theme.tokens.textMuted
                                text: card.modelData.name.slice(0, 1)
                                Accessible.ignored: true
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Metrics.space1
                            Flow {
                                Layout.fillWidth: true
                                spacing: Metrics.space2
                                PentadText {
                                    role: "section"
                                    font.weight: Font.Medium
                                    text: card.modelData.name
                                }
                                PentadText {
                                    height: Metrics.textSection + 2
                                    verticalAlignment: Text.AlignVCenter
                                    role: "caption"
                                    color: card.selected ? Theme.tokens.accent : Theme.tokens.textMuted
                                    text: root.appStatus(card.modelData) + (card.modelData.recommended && !card.selected
                                        ? " · " + root.t("Recommended") : "")
                                }
                            }
                            PentadText {
                                Layout.fillWidth: true
                                role: "caption"
                                color: Theme.tokens.textMuted
                                text: card.modelData.id === "handy"
                                    ? root.t("Pastes into the focused field")
                                    : root.t("Returns text directly to the draft")
                            }
                            PentadText {
                                Layout.fillWidth: true
                                visible: card.missing && card.checked && !card.modelData.canInstall && !root.voice.checking
                                role: "caption"
                                color: Theme.tokens.textMuted
                                wrapMode: Text.Wrap
                                text: root.installHint(card.modelData)
                                objectName: "voice-install-reason-" + card.modelData.id
                            }
                            PentadText {
                                Layout.fillWidth: true
                                visible: !card.missing
                                role: "caption"
                                color: Theme.tokens.textMuted
                                text: card.modelData.binding
                                    ? root.t("Configured shortcut: {key}", { key: card.modelData.binding })
                                    : card.modelData.bindingSource === "compositor"
                                        ? root.t("Shortcut managed by compositor")
                                        : root.t("Shortcut: check app settings")
                            }
                        }
                    }
                    Flow {
                        Layout.fillWidth: body.columns === 1
                        Layout.preferredWidth: body.columns === 2 ? Math.min(body.width * 0.48, naturalWidth) : body.width
                        Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                        readonly property real naturalWidth: {
                            let result = 0;
                            for (const child of children) {
                                if (child.visible && child.implicitWidth > 0) result += child.implicitWidth + spacing;
                            }
                            return Math.max(0, result - spacing);
                        }
                        spacing: Metrics.space2
                        readonly property bool nativeConfig: card.modelData.id === "handy"
                            || (card.modelData.configure && root.voice?.status?.canTerminal)
                        PentadButton {
                            objectName: "voice-install-" + card.modelData.id
                            visible: card.missing
                            variant: card.modelData.recommended && card.modelData.canInstall ? "primary" : "secondary"
                            restFill: Theme.tokens.surfaceOverlay
                            pending: root.voice?.installingApp === card.modelData.id
                            text: card.modelData.installMethod === "aur" || card.modelData.installMethod === "terminal"
                                ? root.t("Install in terminal") : root.t("Install")
                            feedbackDescription: root.installHint(card.modelData)
                            accessibleName: root.t("Install {name}", { name: card.modelData.name })
                            requestedEnabled: root.allowed && !root.voice.checking && card.modelData.canInstall
                            onClicked: root.voice.setup(card.modelData.id, "install")
                        }
                        PentadButton {
                            objectName: "voice-configure-" + card.modelData.id
                            visible: !card.missing && parent.nativeConfig
                            variant: card.selected ? "primary" : "secondary"
                            restFill: Theme.tokens.surfaceOverlay
                            text: root.t("Configure")
                            requestedEnabled: root.allowed && !root.voice.checking
                            onClicked: root.voice.setup(card.modelData.id, "configure")
                        }
                        PentadButton {
                            objectName: "voice-start-" + card.modelData.id
                            visible: card.modelData.id === "voxtype" && card.modelData.service && card.modelData.state === "daemon-stopped"
                            variant: "primary"
                            restFill: Theme.tokens.surfaceOverlay
                            text: root.t("Start daemon")
                            requestedEnabled: root.allowed && !root.voice.checking
                            onClicked: root.voice.setup(card.modelData.id, "start-service")
                        }
                        PentadButton {
                            objectName: "voice-guide-" + card.modelData.id
                            variant: "quiet"
                            text: root.t("Setup guide")
                            requestedEnabled: !!root.voice?.enabled
                            accessibleName: root.t("Set up {name}", { name: card.modelData.name })
                            onClicked: root.guide(card.modelData)
                        }

                    }
                }
            }
        }
        SettingsRow {
            width: parent.width
            label: root.voice?.notice === "opened" ? root.t("Complete setup, then refresh")
                : root.voice?.notice === "installed" ? root.t("Installed")
                : root.voice?.status?.ok === false ? root.t("Could not check installed apps.")
                : root.t("Check for installed apps")
            pending: !!root.voice?.checking || !!root.voice?.actionPending
            error: !!root.voice?.failure || root.guideFailure !== ""
            showErrorOutline: false
            errorText: root.guideFailure || root.setupError()
            PentadButton {
                objectName: "voice-refresh"
                restFill: Theme.tokens.surfaceOverlay
                text: root.t("Refresh")
                requestedEnabled: !!root.voice?.enabled && !root.voice.checking && !root.voice.actionPending && root.voice.phase === "idle"
                onClicked: root.refresh()
            }
        }
    }

    SettingsSection {
        width: root.width
        title: root.t("Try dictation")
        prominent: true
        PentadText {
            width: parent.width
            leftPadding: Metrics.settingsRowInset
            rightPadding: Metrics.settingsRowInset
            bottomPadding: Metrics.space2
            color: Theme.tokens.textMuted
            text: root.t("Record a sample. Voxtype uses its own processing settings; Pentad displays the draft here without sending it.")
        }
        visible: !!root.voice?.apps?.some(app => app.id === "voxtype" && app.installed)
        SettingsRow {
            width: parent.width
            bare: true
            wideControl: true
            Item {
                width: parent.width
                implicitHeight: previewBody.implicitHeight + 2 * Metrics.space3
                Column {
                    id: previewBody
                    x: Metrics.settingsRowInset
                    y: Metrics.space2
                    width: parent.width - 2 * x
                    spacing: Metrics.space3
                    Rectangle {
                        width: parent.width
                        implicitHeight: Math.max(68, previewText.implicitHeight + 2 * Metrics.space3)
                        color: Theme.tokens.surfaceOverlay
                        radius: Metrics.radiusCard
                        PentadText {
                            id: previewText
                            objectName: "voice-test-transcript"
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: Metrics.space3
                            color: root.testError ? Theme.tokens.error : root.testText ? Theme.tokens.text : Theme.tokens.textMuted
                            text: root.testError || (root.testing
                                ? root.voice.phase === "recording" ? root.t("Listening…") : root.voice.phase === "transcribing" ? root.t("Transcribing…") : root.t("Starting…")
                                : root.testText || root.t("Your transcript will appear here."))
                            maximumLineCount: 6
                            elide: Text.ElideRight
                        }
                    }
                    Flow {
                        width: parent.width
                        spacing: Metrics.space2
                        PentadButton {
                            objectName: "voice-test"
                            variant: "primary"
                            text: root.testing ? root.t("Stop recording") : root.t("Start recording")
                            requestedEnabled: root.testing ? root.voice.phase === "recording"
                                : root.allowed && !root.voice.checking && root.voice.apps.some(app => app.id === "voxtype" && app.available)
                            onClicked: {
                                if (root.testing) root.voice.stop(root);
                                else {
                                    root.testText = "";
                                    root.testError = "";
                                    root.voice.start(root, "voxtype");
                                }
                            }
                        }
                        PentadButton {
                            visible: root.testing
                            variant: "quiet"
                            text: root.t("Cancel")
                            onClicked: root.voice.cancel(root)
                        }
                        PentadButton {
                            visible: !root.testing && root.testText !== ""
                            variant: "quiet"
                            text: root.t("Clear")
                            onClicked: root.testText = ""
                        }
                    }
                }
            }
        }
    }
}
