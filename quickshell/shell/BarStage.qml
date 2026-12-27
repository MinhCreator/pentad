import QtQuick
import qs.components
import qs.theme
import "../logic/bar-edge.mjs" as BarEdge

// Move only the bar's contents. The compositor reserves the final space from the first frame.
Item {
    id: stage
    required property string edge
    required property bool autoHide
    required property bool barHidden
    required property bool gameHidden
    property bool entered: false
    readonly property real progress: Math.min(entrance.value, 1 - slide.value)
    readonly property var offset: BarEdge.slideOffset(edge, stage, 0, progress)

    // Wait until both eased values have taken their initial positions.
    Component.onCompleted: Qt.callLater(function() { stage.entered = true; })
    PentadEasedValue {
        id: entrance
        kind: "effects"
        to: stage.entered ? 1 : 0
        animated: !stage.barHidden
    }
    PentadEasedValue {
        id: slide
        to: stage.barHidden && stage.autoHide ? 1 : 0
        animated: stage.autoHide
    }

    x: offset.x
    y: offset.y
    opacity: entrance.value
    visible: !gameHidden && !(barHidden && slide.value >= 0.99)
}
