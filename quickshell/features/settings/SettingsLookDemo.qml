import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.theme
import "../../logic/jelly.mjs" as Jelly
import "../../logic/theme.mjs" as ThemeLogic
import "../../logic/appearance.mjs" as Appearance
import "../../logic/wallpaper.mjs" as WallpaperRules

// Keep tentative edits local to the sample. Success and failure both return it to the saved theme.
Item {
    id: root
    objectName: "settings-look-preview"
    required property var services
    readonly property var settings: services.settings
    readonly property var pending: settings.pendingCommit
    readonly property var theme: pending?.item?.document === "theme" && pending.preview
        ? Appearance.resolvedAt(pending.preview, new Date()) : Theme.upcomingConfig
    readonly property var colors: settings.accentPreview
        ? ThemeLogic.resolveTheme(Object.assign({}, theme, { accent: settings.accentPreview }))
        : theme === Theme.config ? Theme.tokens : ThemeLogic.resolveTheme(theme)
    readonly property string fontFamily: colors.fontFamily
    readonly property string motionStyle: colors.motionStyle
    readonly property bool reducedMotion: colors.reducedMotion
    readonly property real alpha: settings.transparencyPreview >= 0
        ? (100 - settings.transparencyPreview) / 100 : ThemeLogic.windowAlpha(theme)
    readonly property bool compact: height < 184
    readonly property var wallpaper: services.wallpaper || null
    readonly property var background: pending?.item?.document === "wallpaper" && pending.preview
        ? pending.preview : services.config.documents.wallpaper
    readonly property string fit: background?.fill || "crop"
    readonly property string path: {
        if (!wallpaper) return "";
        if (settings.wallpaperHover) return settings.wallpaperHover;
        return WallpaperRules.expandHome(WallpaperRules.wallpaperFor(background, settings.wallpaperTarget || ""), wallpaper.home)
            || wallpaper.builtinPath || "";
    }
    readonly property string sampleTitle: services.text("Notes")
    readonly property string sampleText: services.text("The quick brown fox jumps over the lazy dog. 0123456789")
    readonly property string panelTitle: services.text("Wi-Fi")
    readonly property string playLabel: services.text("Play the motion")
    // Travel of the panel out of the bar, 0..1, with a jelly squash on landing.
    property real travel: 1
    property real travelSpeed: 0
    property real deform: 0
    property real deformSpeed: 0
    property bool running: false
    readonly property var style: Jelly.motionStyle(motionStyle)
    implicitHeight: Math.round(width * 10 / 16 * 0.62)

    function play() {
        if (reducedMotion) {
            running = false;
            travel = 1;
            deform = 0;
            return;
        }
        travel = 0;
        travelSpeed = 0;
        deform = 0;
        deformSpeed = 0;
        running = true;
    }
    onMotionStyleChanged: play()
    onFontFamilyChanged: play()
    onReducedMotionChanged: play()

    FrameAnimation {
        running: root.running && root.visible
        onTriggered: {
            const dt = Math.min(frameTime, 0.05);
            const step = Jelly.stepTravel(root.travel, root.travelSpeed, 1, dt, root.style);
            const pixels = step.velocity * panel.travelLength;
            const squash = Jelly.stepDeform(root.deform, root.deformSpeed, pixels, dt, root.style);
            root.travel = step.progress;
            root.travelSpeed = step.velocity;
            root.deform = squash.value;
            root.deformSpeed = squash.velocity;
            if (step.done && Math.abs(squash.value) < 0.001 && Math.abs(squash.velocity) < 0.01) {
                root.deform = 0;
                root.running = false;
            }
        }
    }

    ContinuousSurface {
        id: screen
        anchors.fill: parent
        extent: Metrics.radiusCard
        fill: root.colors.surface
        WallpaperSurface {
            id: picture
            wallpaper: root.wallpaper
            anchors.fill: parent
            clip: true
            Image {
                anchors.fill: parent
                readonly property string file: root.wallpaper ? root.wallpaper.presentedStill(root.path, picture.raster) : ""
                source: file ? "file://" + file.split("/").map(encodeURIComponent).join("/") : ""
                sourceSize.width: 960
                fillMode: root.fit === "fit" ? Image.PreserveAspectFit : root.fit === "stretch" ? Image.Stretch
                    : root.fit === "center" ? Image.Pad : Image.PreserveAspectCrop
                asynchronous: true
            }
        }
        // The bar.
        // It stays above the panel coming out from under it, as on the desktop.
        ContinuousSurface {
            id: bar
            z: 1
            x: Metrics.space3
            y: Metrics.space3
            width: parent.width - 2 * Metrics.space3
            height: Metrics.controlSmall
            capsule: true
            fill: root.colors.surface
            PentadText {
                anchors.verticalCenter: parent.verticalCenter
                x: Metrics.space4
                text: "1 2 3"
                font.family: root.fontFamily
                font.weight: Font.DemiBold
                color: root.colors.accent
                textFormat: Text.PlainText
            }
            PentadText {
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: Metrics.space4
                color: root.colors.text
                text: "14:32"
                font.family: root.fontFamily
                font.weight: Font.DemiBold
                textFormat: Text.PlainText
            }
        }
        // A window with text in the chosen font.
        ContinuousSurface {
            id: note
            x: Metrics.space3
            y: bar.y + bar.height + Metrics.space3
            width: Math.round((parent.width - 3 * Metrics.space3) * 0.58)
            height: parent.height - y - Metrics.space3
            extent: Metrics.radiusCard
            fill: Qt.alpha(root.colors.surfaceRaised, root.alpha)
            Column {
                x: Metrics.space4
                y: root.compact ? Metrics.space2 : Metrics.space4
                width: parent.width - 2 * Metrics.space4
                spacing: Metrics.space2
                PentadText {
                    width: parent.width
                    color: root.colors.text
                    text: root.sampleTitle
                    role: "title"
                    font.family: root.fontFamily
                    font.weight: Font.DemiBold
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    wrapMode: Text.NoWrap
                }
                PentadText {
                    width: parent.width
                    visible: note.height >= 92
                    text: root.sampleText
                    font.family: root.fontFamily
                    color: root.colors.textMuted
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    maximumLineCount: Math.max(1, Math.min(3, Math.floor((note.height - 66) / 20)))
                    elide: Text.ElideRight
                }
            }
        }
        // A panel that comes out of the bar.
        Item {
            id: panel
            readonly property real restY: bar.y + bar.height + Metrics.space2
            readonly property real travelLength: height + Metrics.space3
            x: note.x + note.width + Metrics.space3
            width: parent.width - x - Metrics.space3
            height: Math.min(parent.height - restY - (root.compact ? Metrics.space2 : Metrics.controlSmall + Metrics.space5), Metrics.space6 * 4)
            y: restY - (1 - root.travel) * travelLength
            clip: false
            opacity: root.style.reveal ? Jelly.contentReveal(root.travel, root.style) : 1
            transform: Scale {
                origin.y: 0
                origin.x: panel.width / 2
                yScale: 1 + root.deform
                xScale: 1 - root.deform * root.style.limits.across
            }
            ContinuousSurface {
                anchors.fill: parent
                extent: Metrics.radiusCard
                fill: Qt.alpha(root.colors.surfaceOverlay, root.alpha)
                Column {
                    x: Metrics.space3
                    y: root.compact ? Metrics.space2 : Metrics.space3
                    width: parent.width - 2 * Metrics.space3
                    spacing: Metrics.space2
                    ContinuousSurface {
                        width: parent.width
                        height: Metrics.controlSmall
                        capsule: true
                        fill: root.colors.accent
                        PentadText {
                            anchors.verticalCenter: parent.verticalCenter
                            x: Metrics.space3
                            width: parent.width - 2 * Metrics.space3
                            text: root.panelTitle
                            font.family: root.fontFamily
                            color: root.colors.onAccent
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            wrapMode: Text.NoWrap
                        }
                    }
                    Rectangle {
                        width: parent.width
                        visible: panel.height >= 72
                        height: Metrics.space1
                        radius: height / 2
                        color: root.colors.layerWell
                        Rectangle {
                            width: parent.width * 0.6
                            height: parent.height
                            radius: height / 2
                            color: root.colors.accent
                        }
                    }
                }
            }
        }
        PentadButton {
            id: playButton
            objectName: "look-demo-play"
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: Metrics.space3
            z: 2
            visible: !root.reducedMotion && !root.compact
            width: Metrics.controlSmall
            controlHeight: Metrics.controlSmall
            iconSource: Qt.resolvedUrl("../../assets/icons/material/media/play-arrow-symbolic.svg")
            iconSize: Metrics.panelIcon
            accessibleName: root.playLabel
            PentadHint { shown: playButton.hovered || playButton.visualFocus; text: playButton.accessibleName }
            onClicked: root.play()
        }
    }
}
