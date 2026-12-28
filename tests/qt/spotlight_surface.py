"""Render the production ContinuousSurface in isolated Qt at fractional scales.
No Quickshell/compositor, physical display or OS services. The software renderer
must retain the complete direct silhouette; shader shadow rendering needs GPU.
"""
import os
import sys
import tempfile
from pathlib import Path

for key in ('DISPLAY', 'WAYLAND_DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'SWAYSOCK', 'I3SOCK', 'DBUS_SESSION_BUS_ADDRESS'):
    os.environ.pop(key, None)
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1')
REPO = Path(__file__).resolve().parents[2]

with tempfile.TemporaryDirectory() as temp:
    stage = Path(temp)
    for key in ('HOME','XDG_RUNTIME_DIR','XDG_CONFIG_HOME','XDG_CACHE_HOME','XDG_STATE_HOME','XDG_DATA_HOME'):
        folder = stage / key
        folder.mkdir(mode=0o700)
        os.environ[key] = str(folder)
    imports = stage/'imports'; imports.mkdir()
    (imports/'qs').symlink_to(REPO/'quickshell')
    fixture = stage/'Surface.qml'
    fixture.write_text('''
import QtQuick
import qs.components
import qs.theme
Rectangle {
    width: 720; height: 384; color: "white"
    Rectangle { width: parent.width; height: parent.height / 2; color: "#203850" }
    property bool light: false
    onLightChanged: Theme.resolve({appearance: light ? 'light' : 'dark', accent: '#869677', fontFamily: 'Geist', reducedMotion: true})
    ContinuousSurface {
        objectName: 'solid'; x: 24; y: 24; width: 300; height: 56; extent: height / 2
        fill: Theme.tokens.surfaceRaised; castsShadow: true; singlePassShadow: true; clipContent: false
    }
    ContinuousSurface {
        objectName: 'solidReference'; x: 384; y: 24; width: 300; height: 56; extent: height / 2
        fill: Theme.tokens.surfaceRaised; clipContent: false
    }
    ContinuousSurface {
        objectName: 'translucent'; x: 24; y: 96; width: 300; height: 72; extent: Metrics.attachedRadius
        fill: Qt.alpha(Theme.tokens.surfaceRaised, 0.9); castsShadow: true; singlePassShadow: true; clipContent: false
    }
    ContinuousSurface {
        objectName: 'translucentReference'; x: 384; y: 96; width: 300; height: 72; extent: Metrics.attachedRadius
        fill: Qt.alpha(Theme.tokens.surfaceRaised, 0.9); clipContent: false
    }
    ContinuousSurface {
        objectName: 'legacy'; x: 24; y: 216; width: 300; height: 104; extent: Metrics.radiusPopover
        fill: Theme.tokens.surface; castsShadow: true; clipContent: false
    }
    ContinuousSurface {
        objectName: 'legacyReference'; x: 384; y: 216; width: 300; height: 104; extent: Metrics.radiusPopover
        fill: Theme.tokens.surface; clipContent: false
    }
}
''')
    from PySide6.QtCore import QPointF, QUrl, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    app = QGuiApplication([])
    view = QQuickView(); view.engine().addImportPath(str(imports))
    view.setSource(QUrl.fromLocalFile(str(fixture)))
    assert view.status() == QQuickView.Ready, [err.toString() for err in view.errors()]
    view.show(); QTest.qWait(120)
    root = view.rootObject()
    for light in (False, True):
        root.setProperty('light', light); QTest.qWait(100)
        image = view.grabWindow(); dpr = image.width()/view.width()
        for name, y, h in [('solid',24,56), ('translucent',96,72), ('legacy',216,104)]:
            surface = root.findChild(QObject,name)
            assert surface and surface.property('singlePassShadow') == (name != 'legacy')
            assert not surface.property('singlePassEffect')  # software doesn't support MultiEffect
            assert surface.property('edge').alpha() == 0
            assert not surface.contains(QPointF(0,0)) and surface.contains(QPointF(150,h/2))
            # Equal geometry, equal paint: the full perimeter and every interior pixel
            # match the reference with no shadow effect, even at noninteger DPR.
            width = round(300*dpr); height = round(h*dpr)
            actual = image.copy(round(24*dpr),round(y*dpr),width,height)
            expected = image.copy(round(384*dpr),round(y*dpr),width,height)
            assert actual == expected, (name, light, dpr)
        if len(sys.argv)>1:
            out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
            assert image.save(str(out/f'{"light" if light else "dark"}-{dpr}.png'))
    view.close(); print(f'PASS: solid, translucent and unchanged legacy silhouettes at DPR {dpr}, light/dark')
