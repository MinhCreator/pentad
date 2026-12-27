pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.services
import qs.theme
import "../../logic/storage.mjs" as DiskLogic

Item {
    id: root
    required property var services
    required property var memory
    property var chatOptions: null
    property string page: "disks"
    readonly property var choices: DiskLogic.actions(dataSet)
    readonly property var ram: memory || dataSet?.memory
    readonly property bool available: reader.enabled && !reader.busy
    signal back()
    onPageChanged: scroll.contentY = 0

    function scan(folder) {
        page = "files";
        reader.run("scan", {folder});
    }
    function review(item) {
        reader.run("plan", {item});
    }
    readonly property var dataSet: reader.result
    function label(source, args) {
        return typeof services.text === "function" ? services.text(source, args) : source;
    }
    function size(bytes) {
        if (bytes === 0) return "0 B";
        const unit = Math.min(4, Math.floor(Math.log(bytes) / Math.log(1024)));
        return (bytes / Math.pow(1024, unit)).toLocaleString(Qt.locale(), "f", 1) + " " + ["B", "KiB", "MiB", "GiB", "TiB"][unit];
    }
    StorageReader {
        id: reader
        preview: (root.services.desktop || root.services).preview !== false
        onReviewChanged: if (review) scroll.contentY = 0
        onResultChanged: scroll.contentY = 0
        onFailedChanged: if (failed) scroll.contentY = 0
        safeMode: (root.services.desktop || root.services).safeMode !== false
    }
    Row {
        id: actions
        spacing: Metrics.space2
        PentadButton {
            restFill: Theme.tokens.surfaceOverlay
            objectName: "storage-back"
            text: root.label("Back")
            requestedEnabled: !reader.busy || reader.mode !== "apply"
            onClicked: {
                if (reader.review) reader.review = null;
                else root.back();
            }
            Component.onCompleted: forceActiveFocus()
        }
        PentadButton {
            restFill: Theme.tokens.surfaceOverlay
            text: reader.busy ? root.label("Cancel") : root.label("Refresh")
            requestedEnabled: reader.enabled && !reader.review && (!reader.busy || reader.mode !== "apply")
            onClicked: {
                if (reader.busy) reader.cancel();
                else if (root.page === "files") root.scan(root.dataSet?.folder || "");
                else reader.run("refresh");
            }
        }
    }
    component Usage: Column {
        id: usage
        required property string title
        required property var sample
        width: body.width
        spacing: Metrics.space1
        PentadText {
            width: parent.width
            text: usage.title
            elide: Text.ElideMiddle
        }
        Rectangle {
            width: parent.width
            height: Metrics.space2
            radius: Metrics.radiusPill
            color: Theme.tokens.surfaceOverlay
            Rectangle {
                height: parent.height
                width: usage.sample.total ? parent.width * usage.sample.used / usage.sample.total : 0
                radius: parent.radius
                color: Theme.tokens.textMuted
            }
        }
        PentadText {
            width: parent.width
            role: "caption"
            color: Theme.tokens.textMuted
            wrapMode: Text.Wrap
            text: root.label("{used} used · {free} available · {total} total", {
                used: root.size(usage.sample.used), free: root.size(usage.sample.free), total: root.size(usage.sample.total)
            })
        }
    }
    PentadSegmented {
        id: tabs
        anchors.top: actions.bottom
        anchors.topMargin: Metrics.space2
        width: parent.width
        enabled: !reader.review && !reader.busy
        value: root.page
        accessibleName: root.label("Storage")
        options: [{value: "disks", label: root.label("Disks")}, {value: "files", label: root.label("Files")},
                  {value: "memory", label: "RAM"}]
        onActivated: function(value) { root.page = value; }
    }
    Flickable {
        id: scroll
        anchors.top: tabs.bottom
        anchors.topMargin: Metrics.space3
        anchors.bottom: parent.bottom
        width: parent.width
        clip: true
        contentHeight: body.height
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: body
            width: parent.width - Metrics.space3
            spacing: Metrics.space3
            PentadText {
                width: parent.width
                visible: reader.busy || reader.failed || reader.completed || !root.dataSet
                text: reader.busy ? reader.mode === "apply" ? root.label("Applying changes… Keep this view open.") : root.label("Loading…")
                    : reader.failed ? root.label("Could not finish. Check access, links and disk space, then refresh.")
                    : reader.completed ? root.label("Done. Scan again to update folder sizes.") : root.label("Storage statistics unavailable")
            }
            Column {
                width: parent.width
                visible: !!reader.review
                spacing: Metrics.space2
                PentadText {
                    width: parent.width
                    role: "section"
                    text: reader.review?.action === "move" ? root.label("Move folder") : root.label("Clear cache")
                }
                PentadText {
                    width: parent.width
                    wrapMode: Text.WrapAnywhere
                    text: reader.review ? "~/" + reader.review.source + (reader.review.destination ? "\n→ " + reader.review.destination : "")
                        + "\n" + root.size(reader.review.size) + " · " + root.label("Files") + " " + reader.review.count : ""
                }
                PentadText {
                    width: parent.width
                    text: reader.review?.destination ? root.label("Close apps using this folder. After verification, the original will be replaced with a link.")
                        : root.label("This permanently removes the listed cache. Apps may download files again.")
                }
                Row {
                    spacing: Metrics.space2
                    PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        objectName: "storage-confirm"
                        text: root.label("Confirm")
                        variant: "danger"
                        onClicked: reader.run("apply", {item: reader.review})
                    }
                    PentadButton { restFill: Theme.tokens.surfaceOverlay; text: root.label("Cancel"); onClicked: reader.review = null }
                }
            }
            Column {
                width: parent.width
                visible: !reader.review && root.page === "disks"
                spacing: Metrics.space3
                Repeater {
                    model: root.dataSet?.volumes || []
                    delegate: Usage {
                        required property var modelData
                        title: modelData.name
                        sample: modelData
                    }
                }
                PentadButton {
                    restFill: Theme.tokens.surfaceOverlay
                    objectName: "storage-scan"
                    text: root.label("Scan home folder")
                    requestedEnabled: root.available
                    onClicked: root.scan("")
                }
                PentadText { role: "section"; text: root.label("Local snapshots") }
                PentadText {
                    width: parent.width
                    role: "caption"
                    color: Theme.tokens.textMuted
                    text: root.dataSet?.snapshots?.length ? root.label("Snapshots may retain space after files are removed.")
                        : root.label("No visible snapshots in .snapshots")
                }
                Repeater {
                    model: root.dataSet?.snapshots || []
                    delegate: PentadText {
                        required property string modelData
                        width: body.width
                        text: modelData
                        wrapMode: Text.WrapAnywhere
                    }
                }
            }
            Column {
                width: parent.width
                visible: !reader.review && root.page === "memory"
                spacing: Metrics.space3
                Usage {
                    title: "RAM"
                    visible: !!root.ram
                    sample: root.ram ? { used: root.ram.used, total: root.ram.total, free: root.ram.total - root.ram.used } : { total: 0, used: 0, free: 0 }
                }
                Usage {
                    title: root.label("Swap")
                    visible: !!root.dataSet
                    sample: root.dataSet ? { used: root.dataSet.swap.total - root.dataSet.swap.free, total: root.dataSet.swap.total, free: root.dataSet.swap.free } : { total: 0, used: 0, free: 0 }
                }
                PentadText { text: root.label("Processes by resident memory"); width: parent.width; role: "section" }
                Repeater {
                    model: root.dataSet?.processes || []
                    delegate: PentadText {
                        required property var modelData
                        width: body.width
                        text: root.size(modelData.size) + "   " + modelData.name + " · " + modelData.pid
                        elide: Text.ElideRight
                    }
                }
            }
            Column {
                width: parent.width
                spacing: Metrics.space2
                visible: !reader.review && root.page === "files" && !reader.busy
                PentadButton {
                    restFill: Theme.tokens.surfaceOverlay
                    visible: !root.dataSet?.folders
                    text: root.label("Scan home folder")
                    requestedEnabled: root.available
                    onClicked: root.scan("")
                }
                PentadText {
                    width: parent.width
                    visible: !!root.dataSet?.folders
                    text: "~/" + (root.dataSet?.folder || "")
                    wrapMode: Text.WrapAnywhere
                }
                Row {
                    visible: !!root.dataSet?.url
                    spacing: Metrics.space2
                    PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        visible: !!root.dataSet?.folder
                        text: root.label("Up")
                        onClicked: root.scan(root.dataSet.folder.split("/").slice(0, -1).join("/"))
                    }
                    PentadButton { restFill: Theme.tokens.surfaceOverlay; text: root.label("Open folder"); onClicked: Qt.openUrlExternally(root.dataSet.url) }
                }
                Loader {
                    width: parent.width
                    active: !!root.chatOptions && !!root.dataSet?.folders && visible
                    sourceComponent: StorageAdvice {
                        services: root.services
                        options: root.chatOptions
                        report: root.dataSet
                        choices: root.choices
                        onSelected: function(item) { root.review(item); }
                    }
                }
                PentadText {
                    width: parent.width
                    visible: !!root.dataSet?.folders
                    role: "caption"
                    text: root.dataSet?.partial ? root.label("Some files could not be read")
                        : !root.dataSet?.folders?.length ? root.label("Folder is empty") : root.label("Largest folders · Select a folder to scan it")
                }
                Repeater {
                    model: root.dataSet?.folders || []
                    delegate: PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        required property var modelData
                        objectName: "storage-folder"
                        width: body.width
                        text: root.size(modelData.size) + "  " + (modelData.name === "." ? root.label("Files in this folder") : modelData.name)
                        onClicked: {
                            if (modelData.name === ".") Qt.openUrlExternally(modelData.url);
                            else root.scan([root.dataSet.folder, modelData.name].filter(Boolean).join("/"));
                        }
                    }
                }
                PentadText { visible: root.choices.length > 0; role: "section"; text: root.label("Review changes") }
                Repeater {
                    model: root.choices
                    delegate: PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        required property var modelData
                        objectName: "storage-action"
                        width: body.width
                        text: root.size(modelData.size) + "  " + (modelData.action === "clean" ? root.label("Clear cache") + " · " + modelData.source
                            : root.label("Move folder") + " · " + modelData.source + " → " + modelData.target)
                        onClicked: root.review(modelData)
                    }
                }
                PentadText { visible: !!root.dataSet?.files?.length; role: "section"; text: root.label("Largest files") }
                Repeater {
                    model: root.dataSet?.files || []
                    delegate: PentadButton {
                        restFill: Theme.tokens.surfaceOverlay
                        required property var modelData
                        width: body.width
                        text: root.size(modelData.size) + "  " + modelData.name
                        onClicked: Qt.openUrlExternally(modelData.url)
                    }
                }
            }
        }
    }
}
