pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

// Original, scalable play-field motif for the weekly story. It is an illustration, not a
// measurement. Cropping at the poster's edge is intentional; the charts stay separate.
Item {
    id: art
    required property color violet
    required property color peach
    clip: true
    Accessible.ignored: true
    Item {
        id: drawing
        width: 800
        height: 520
        transform: Scale { xScale: art.width / drawing.width; yScale: art.height / drawing.height }
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: art.violet
                strokeWidth: 62
                fillColor: 'transparent'
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: 'M 38 548 L 38 342 C 38 224 130 140 244 140 L 417 140 C 459 140 478 115 520 73 Q 558 35 601 35 L 642 35' }
            }
            ShapePath {
                strokeColor: art.peach
                strokeWidth: 58
                fillColor: 'transparent'
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: 'M 126 548 L 126 374 C 126 288 198 230 290 230 L 475 230 Q 522 230 555 194 L 842 -86' }
            }
            ShapePath {
                strokeColor: art.violet
                strokeWidth: 68
                fillColor: 'transparent'
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: 'M 854 522 L 339 522 C 260 522 213 465 213 405 C 213 360 274 330 352 330 L 470 330 Q 523 330 570 286 L 848 19' }
            }
            ShapePath {
                strokeColor: art.peach
                strokeWidth: 42
                fillColor: 'transparent'
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: 'M 855 458 L 401 458 C 355 458 332 442 332 422 C 332 396 367 385 411 385 L 497 385 Q 555 385 594 345 L 844 114' }
            }
        }
    }
    Rectangle {
        width: Math.min(art.width, art.height) * 0.30
        height: width
        x: art.width * 0.78
        y: art.height * 0.47
        radius: width / 2
        color: art.violet
        antialiasing: true
    }
}
