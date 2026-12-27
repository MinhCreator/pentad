pragma ComponentBehavior: Bound
import QtQuick
import "../../components"
import qs.theme

Column {
    id: root
    required property var services
    readonly property var session: services.session
    readonly property string action: session.state.action
    readonly property string actionLabel: action === "logout" ? services.text("Log out")
        : action === "reboot" ? services.text("Restart")
        : action === "poweroff" ? services.text("Shut down")
        : services.text("Lock")
    spacing: Metrics.space3

    PentadText {
        width: parent.width
        text: root.actionLabel
        role: "title"
        wrapMode: Text.WordWrap
    }
    PentadText {
        width: parent.width
        visible: !!root.session.state.error
        text: root.errorText(root.session.state.error)
        role: "body"
        color: Theme.tokens.error
        wrapMode: Text.WordWrap
    }

    PentadButton {
        objectName: "session-restore"
        visible: root.session.state.error === "recovery"
        text: root.services.text("Restore System")
        pending: !!root.session.preparingRecovery
        onClicked: root.session.prepareRecovery()
    }

    function errorText(reason) {
        if (reason === "recovery") return root.session.recoveryFailed
            ? services.text("Could not prepare recovery. Wait for updates to finish and try again.")
            : services.text("Startup files are unverified. Wait for updates to finish or choose recovery for the next restart.");
        if (reason === "read-only") return services.text("Session actions are off in this mode.");
        if (reason === "unavailable" || reason === "session-unavailable")
            return services.text("This action is unavailable right now.");
        if (reason === "timeout") return services.text("The system did not answer. Try again.");
        return services.text("Could not complete this action. Try again.");
    }
}
