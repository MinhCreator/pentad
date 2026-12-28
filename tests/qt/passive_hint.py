"""Pointer/delay regression against the production text-only hint, in private Qt."""
import os
import tempfile
from pathlib import Path

for key in ('DISPLAY', 'WAYLAND_DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'SWAYSOCK', 'I3SOCK', 'DBUS_SESSION_BUS_ADDRESS'):
    os.environ.pop(key, None)
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1')
REPO = Path(__file__).resolve().parents[2]

with tempfile.TemporaryDirectory() as temp:
    stage = Path(temp)
    for key in ('HOME','XDG_RUNTIME_DIR','XDG_CONFIG_HOME','XDG_CACHE_HOME','XDG_STATE_HOME','XDG_DATA_HOME'):
        folder = stage / key; folder.mkdir(mode=0o700); os.environ[key] = str(folder)
    imports = stage/'imports'; imports.mkdir(); (imports/'qs').symlink_to(REPO/'quickshell')
    fixture=stage/'Hint.qml'
    fixture.write_text('''
import QtQuick
import QtQuick.Controls.Basic
import qs.components
import qs.theme
Rectangle {
    width: 400; height: 300; color: Theme.tokens.surface
    property alias seenA: hintA.visible
    property alias seenB: hintB.visible
    property alias seenNotice: notice.visible
    property alias hoverB: second.hovered
    property bool forceA: false
    property bool noticeShown: false
    property int clickedB: 0
    property alias infoPinned: info.pinned
    property alias infoHelp: info.helpPopup.visible
    property alias infoHint: info.helpHint.visible
    property alias infoFocus: info.activeFocus
    property alias infoHover: info.hovered
    readonly property bool infoTimer: info.helpHoverTimer.running
    property alias actionHelp: actionInfo.helpPopup.visible
    property alias actionPinned: actionInfo.pinned
    property int actions: 0
    function focusInfo() { info.forceActiveFocus(Qt.TabFocusReason); }
    Button { id: first; x: 120; y: 170; width: 120; height: 32; text: 'First'; hoverEnabled: true
        PentadHint { id: hintA; text: 'First button hint'; shown: first.hovered || parent.visualFocus || forceA }
    }
    Button { id: second; x: 122; y: 105; width: 116; height: 54; text: 'Second'; hoverEnabled: true
        onClicked: clickedB++
        PentadHint { id: hintB; text: 'Second button hint'; shown: second.hovered }
    }
    Item { x: 8; y: 270; width: 1; height: 1
        PentadHint { id: notice; text: 'Saved'; shown: noticeShown; delay: 0 }
    }
    PentadInfoButton { id: info; hoverEnabled:true; x: 330; y: 170; helpText: 'Text only explanation' }
    PentadInfoButton { id: actionInfo; hoverEnabled:true; x: 330; y: 240; helpText: 'A real explanation'; helpActionText: 'Action'; onHelpActionTriggered: actions++ }
}
''')
    from PySide6.QtCore import QPoint, Qt, QUrl, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    app=QGuiApplication([]); view=QQuickView(); view.engine().addImportPath(str(imports)); view.setSource(QUrl.fromLocalFile(str(fixture)))
    assert view.status()==QQuickView.Ready, [err.toString() for err in view.errors()]
    view.show(); QTest.qWait(120); root=view.rootObject()
    def move(x,y): QTest.mouseMove(view,QPoint(x,y)); QTest.qWait(45)
    def click(x,y): QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(x,y)); QTest.qWait(45)
    def prop(name): return root.property(name)
    move(180,185); QTest.qWait(450); assert not prop('seenA'), 'opens early'
    QTest.qWait(300); assert prop('seenA')
    # The tooltip lies atop the second button; the same motion and click reach it.
    move(180,130); assert not prop('seenA') and prop('hoverB') and not prop('seenB')
    click(180,130); assert prop('clickedB')==1
    QTest.qWait(320); assert not prop('seenB'), 'neighbor tooltip inherited previous warmth'
    QTest.qWait(400); assert prop('seenB')
    move(20,30); assert not prop('seenB')
    # Keep a visible hint forced on: the visual layer itself still allows hover/click through.
    root.setProperty('forceA',True); QTest.qWait(780); assert prop('seenA')
    move(180,130); assert prop('hoverB') and prop('seenA'); click(180,130); assert prop('clickedB')==2
    root.setProperty('forceA',False); assert not prop('seenA')
    move(20,30); root.setProperty('noticeShown',True); assert prop('seenNotice'); root.setProperty('noticeShown',False); assert not prop('seenNotice')
    root.focusInfo(); QTest.qWait(50); assert prop('infoFocus') and prop('infoHint') and not prop('infoHelp')
    QTest.keyClick(view,Qt.Key_Escape); QTest.qWait(40); assert not prop('infoHint')
    click(180,130); move(20,30)
    move(342,182); QTest.qWait(500); assert not prop('infoHint') and not prop('infoHelp')
    QTest.qWait(300); assert prop('infoHint') and not prop('infoHelp'), (prop('infoHover'),prop('infoTimer'),prop('infoHint'),prop('infoHelp'))
    move(342,140); assert not prop('infoHint')
    click(342,182); QTest.qWait(260); assert prop('infoPinned') and prop('infoHelp') and not prop('infoHint')
    QTest.keyClick(view,Qt.Key_Escape); QTest.qWait(260); assert not prop('infoHelp') and not prop('infoPinned')
    click(342,252); QTest.qWait(260); assert prop('actionPinned') and prop('actionHelp')
    def items(item):
        yield item
        for child in item.childItems(): yield from items(child)
    action=next(item for item in items(view.contentItem()) if item.objectName()=='bubble-action' and item.isVisible()); pt=action.mapToScene(action.boundingRect().center()).toPoint()
    click(pt.x(),pt.y()); QTest.qWait(260); assert prop('actions')==1 and not prop('actionHelp')
    print('PASS: unpinned text-only info hint hides on exit; explicitly pinned help and interactive action keep working')
    print('PASS: full per-target delay, hover/click through a still-visible hint, immediate loss-of-trigger hide, explicit zero-delay notice')
    view.close()
