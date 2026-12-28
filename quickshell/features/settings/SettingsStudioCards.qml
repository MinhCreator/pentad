pragma ComponentBehavior: Bound
import QtQuick
import qs.components
import qs.theme

SettingsSection {
    id: root
    required property var services
    readonly property var studio: services.studioCards
    objectName: "settings-studio-cards"
    title: services.text("Studio cards")
    prominent: true
    SettingsRow {
        width: parent.width
        label: root.services.text("Design a widget")
        helpText: root.services.text("Arrange text, clock, date and manual meters in Pentad Studio.")
        PentadButton {
            text: root.services.text("Open Studio")
            controlHeight: Metrics.controlSmall
            onClicked: Qt.openUrlExternally("https://pentad.one/studio/")
        }
    }
    SettingsRow {
        width: parent.width
        label: root.services.text("Add a design")
        helpText: root.services.text("Choose a Studio JSON card. No code, network access or packages are installed.")
        PentadButton {
            objectName: "studio-choose"
            text: root.services.text("Choose file")
            controlHeight: Metrics.controlSmall
            pending: root.studio?.ioBusy === true
            requestedEnabled: root.studio?.ready === true && !root.studio.busy
            onClicked: root.studio.chooseImport()
        }
    }
    Column {
        id: review
        objectName: "studio-review"
        x: Metrics.settingsRowInset
        width: Math.max(0, parent.width - 2 * x)
        visible: !!root.studio?.chosen
        spacing: Metrics.space2
        PentadText {
            width: parent.width
            role: "title"
            text: root.studio?.chosen?.manifest.name || ""
            wrapMode: Text.WrapAnywhere
        }
        PentadText {
            width: parent.width
            role: "caption"
            color: Theme.tokens.textMuted
            text: root.services.text("Preview · Right menu · No permissions")
        }
        StudioCard {
            objectName: "studio-preview"
            width: Math.min(parent.width, 366)
            height: implicitHeight
            document: root.studio?.chosen || null
            clockDate: root.services.clock?.date || new Date(2000, 0, 1, 9, 41)
        }
        Flow {
            width: parent.width
            spacing: Metrics.space2
            PentadButton {
                objectName: "studio-apply"
                variant: "primary"
                text: root.services.text("Add card")
                pending: root.studio?.busy === true
                requestedEnabled: root.studio?.ready === true && !root.studio.busy
                onClicked: root.studio.applyChosen()
            }
            PentadButton {
                objectName: "studio-cancel"
                variant: "quiet"
                text: root.services.text("Cancel")
                onClicked: root.studio.cancelImport()
            }
        }
    }
    SettingsRow {
        width: parent.width
        visible: !!root.studio?.lastUndo
        label: root.services.text("Last Studio card")
        PentadButton {
            objectName: "studio-undo"
            text: root.services.text("Undo")
            requestedEnabled: root.studio?.ready === true && !root.studio.busy
            onClicked: root.studio.undoChosen()
        }
    }
    PentadText {
        width: Math.max(0, parent.width - 2 * x)
        x: Metrics.settingsRowInset
        visible: !!root.studio?.error || !!root.studio?.receipt
        text: root.studio?.error ? root.services.text(({
                conflict: "Settings changed. Review again.",
                "section-full": "The right menu is full.",
                "invalid-card": "Invalid Studio card",
                "invalid-manifest": "Invalid Studio card",
                "invalid-design": "Invalid Studio card",
                unavailable: "Settings are not ready"
            })[root.studio.error] || "Could not add card") : root.studio?.receipt?.pending ? root.services.text("Adding card…") : root.studio?.receipt?.reason === "undone" ? root.services.text("Changes undone") : root.studio?.receipt?.ok ? root.services.text("Card added to the right menu") : ""
        color: root.studio?.error ? Theme.tokens.error : Theme.tokens.textMuted
        role: "caption"
        wrapMode: Text.Wrap
    }
}
