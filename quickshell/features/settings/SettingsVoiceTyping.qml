pragma ComponentBehavior: Bound
import QtQuick
import qs.components
import qs.theme
import "../../logic/voice-typing.mjs" as Voice

Column {
    id: root
    required property var services
    readonly property var voice: services.systemSettings?.voice || null
    property string failure: ""
    spacing: Metrics.space3

    function refresh() {
        failure = "";
        voice?.refresh();
    }
    Component.onCompleted: if (visible) refresh()
    onVisibleChanged: if (visible) refresh()

    Repeater {
        model: root.voice?.apps || Voice.choices(null, "")
        delegate: Item {
            id: card
            required property var modelData
            readonly property bool selected: root.voice?.provider === modelData.id
            width: root.width
            implicitHeight: body.implicitHeight + 2 * Metrics.space4

            ContinuousSurface {
                anchors.fill: parent
                fill: Theme.tokens.surfaceRaised
                extent: Metrics.radiusCard
            }
            Column {
                id: body
                x: Metrics.settingsRowInset
                y: Metrics.space4
                width: parent.width - 2 * x
                spacing: Metrics.space2
                PentadText {
                    width: parent.width
                    role: "section"
                    text: card.modelData.name
                }
                PentadText {
                    width: parent.width
                    color: Theme.tokens.textMuted
                    text: card.modelData.id === "handy"
                        ? root.services.text("Choose a model in the app. Handy pastes your words into the focused field.")
                        : root.services.text("Hold a shortcut to dictate. Voxtype can also send text straight to your chat draft.")
                }
                PentadText {
                    width: parent.width
                    visible: text !== ""
                    color: Theme.tokens.accent
                    text: card.selected ? root.services.text("Used in chat")
                        : card.modelData.installed ? root.services.text("Installed")
                        : !root.voice?.provider && card.modelData.recommended ? root.services.text("Recommended") : ""
                }
                Flow {
                    width: parent.width
                    spacing: Metrics.space2
                    PentadButton {
                        visible: card.modelData.installed && !card.selected
                        restFill: Theme.tokens.surfaceOverlay
                        text: root.services.text("Use in chat")
                        accessibleName: root.services.text("Use {name} in chat", { name: card.modelData.name })
                        requestedEnabled: !!root.voice?.enabled && root.voice.phase === "idle"
                        onClicked: root.voice.preferred = card.modelData.id
                    }
                    PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        text: root.services.text("Setup guide")
                        accessibleName: root.services.text("Set up {name}", { name: card.modelData.name })
                        requestedEnabled: !!root.voice?.enabled
                        onClicked: root.failure = Qt.openUrlExternally(card.modelData.guide) ? ""
                            : root.services.text("Could not open the setup guide.")
                    }
                }
            }
        }
    }

    SettingsRow {
        width: root.width
        label: failureText()
        function failureText() {
            if (root.failure) return root.failure;
            if (root.voice?.checking) return root.services.text("Loading…");
            if (root.voice?.status?.ok === false) return root.services.text("Could not check installed apps.");
            return root.services.text("Check for installed apps");
        }
        PentadButton {
            restFill: Theme.tokens.surfaceOverlay
            text: root.services.text("Refresh")
            requestedEnabled: !!root.voice?.enabled && !root.voice.checking
            onClicked: root.refresh()
        }
    }
}
