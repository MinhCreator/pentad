pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import qs.features.settings as Settings
import qs.services as Services

Rectangle {
    id: demo
    color: Theme.tokens.surface
    width: 680
    height: 900
    property alias safe: serviceBag.safeMode
    property alias preview: serviceBag.preview
    property string snapshotJson: "[]"
    property alias busy: manager.busy
    property alias scanError: manager.error
    property alias stale: manager.rejectNext
    property int writes: 0
    property int reads: 0
    property var sent: null
    readonly property string page: navigation.pageId
    readonly property string tab: navigation.tabId
    property alias hostAvailable: manager.available
    signal receipt(string owner, string action, bool ok, string reason)
    onReceipt: (owner, action, ok, reason) => manager.grantFinished(owner, action, ok, reason)
    QtObject {
        id: manager
        property int revision: 1
        property bool available: true
        property bool busy: false
        property string error: ""
        property bool rejectNext: false
        property var items: JSON.parse(demo.snapshotJson)
        signal grantFinished(string ownerId, string id, bool ok, string reason)
        function refresh() {
            demo.reads++;
        }
        function setGrant(owner, id, desired, rev) {
            demo.writes++;
            demo.sent = [owner, id, desired, rev];
            return !rejectNext;
        }
    }
    QtObject {
        id: serviceBag
        property bool preview: false
        property bool safeMode: false
        property var settings: navigation
        property var i18n: null
        property var config: QtObject {
            signal commandFinished(string id, var result)
            property var documents: ({})
        }
        property var plugins: QtObject {
            property var extensions: manager
        }
        function text(s, args) {
            for (const key of Object.keys(args || {}))
                s = s.replace("{" + key + "}", String(args[key]));
            return s;
        }
    }
    Services.SettingsController {
        id: navigation
        services: serviceBag
    }
    Settings.SettingsSearchResults {
        anchors.fill: parent
        services: serviceBag
        visible: navigation.query !== ""
    }
    Settings.SettingsExtensions {
        visible: navigation.pageId === "catalog" && navigation.tabId === "extensions" && navigation.query === ""
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: Metrics.space4
        services: serviceBag
    }
    Component.onCompleted: {
        navigation.setQuery("background permission");
        Theme.resolve({
            appearance: "dark",
            accent: "#7f99c8",
            fontFamily: "sans-serif",
            reducedMotion: true
        });
    }
}
