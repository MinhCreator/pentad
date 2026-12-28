"""Actual settings page pointer checks, with disposable synthetic provider states (no microphone)."""
from pathlib import Path
import sys
from PySide6.QtCore import QUrl, Qt, QPointF
from PySide6.QtGui import QGuiApplication, QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

repo = Path(__file__).resolve().parents[2]
out = Path(sys.argv[3]).resolve()
out.mkdir(parents=True, exist_ok=True)
imports = out / 'imports'
imports.mkdir(exist_ok=True)
if not (imports / 'qs').exists():
    (imports / 'qs').symlink_to(repo / 'quickshell', target_is_directory=True)
app = QGuiApplication([])
assert QFontDatabase.addApplicationFont(str(repo / 'quickshell/assets/fonts/Geist-Variable.ttf')) >= 0
view = QQuickView()
view.engine().addImportPath(str(imports))
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.setSource(QUrl.fromLocalFile(str(repo / 'quickshell/tests/voice-typing-proof.qml')))
assert view.status() == QQuickView.Ready, [err.toString() for err in view.errors()]
width, height = int(sys.argv[1]), int(sys.argv[2])
view.resize(width, height)
view.show()
QTest.qWait(250)
root = view.rootObject()

def find(name):
    def walk(item):
        if item.objectName() == name:
            return item
        for child in item.childItems():
            found = walk(child)
            if found is not None:
                return found
        return None
    obj = walk(root)
    assert obj is not None, name
    return obj

def click(name):
    obj = find(name)
    assert obj.isVisible() and obj.isEnabled(), name
    point = obj.mapToScene(QPointF(obj.width()/2, obj.height()/2)).toPoint()
    assert 0 < point.x() < width and 0 < point.y() < height, (name, point)
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
    QTest.qWait(150)

def shot(name):
    assert view.grabWindow().save(str(out / f'{width}-{name}.png'))

# No action triggered merely by opening the page.
assert root.property('actions') == 0
# Simulate the original real screenshot: checked, no helper/terminal and no package.
root.setProperty('installOptions', {'voxtype': {'method': '', 'reason': 'no-aur-helper'},
                                    'handy': {'method': '', 'reason': 'no-aur-helper'}})
QTest.qWait(150)
for name in ['voxtype', 'handy']:
    button = find('voice-install-' + name)
    assert button.isVisible() and not button.isEnabled(), name
    reason = find('voice-install-reason-' + name)
    assert reason.isVisible() and 'AUR helper' in reason.property('text')
    point = button.mapToScene(QPointF(button.width()/2, button.height()/2)).toPoint()
    if 0 < point.x() < width and 0 < point.y() < height:
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
assert root.property('actions') == 0
shot('unsupported')
# Local repository support independent of AUR helper or installed terminal.
root.setProperty('installOptions', {'voxtype': {'method': 'repo', 'package': 'voxtype'},
                                    'handy': {'method': 'aur', 'package': 'handy-bin'}})
QTest.qWait(150)
assert find('voice-install-voxtype').property('text') == 'Install'
assert find('voice-install-handy').property('text') == 'Install in terminal'
shot('uninstalled')
click('voice-install-voxtype')
assert root.property('lastAction') == 'voxtype:install'
assert find('voice-install-voxtype').property('pending')
assert not find('voice-install-voxtype').isEnabled() and not find('voice-install-handy').isEnabled()
shot('pending')
root.setProperty('installBusy', False)
root.setProperty('installFailure', 'install-not-detected')
QTest.qWait(150)
assert find('voice-install-voxtype').isEnabled()
root.setProperty('installFailure', '')
root.setProperty('configured', True)
QTest.qWait(200)
assert not find('voice-install-voxtype').isVisible()
assert find('voice-start-voxtype').isVisible()
click('voice-start-voxtype')
assert root.property('lastAction') == 'voxtype:start-service'
root.setProperty('voxtypeState', 'available')
QTest.qWait(150)
assert not find('voice-start-voxtype').isVisible()
shot('configured')
# Use the actual provider control and isolated preview.
click('voice-provider-handy')
assert 'Handy' in find('voice-active-status').property('text')
click('voice-provider-voxtype')
assert 'Voxtype' in find('voice-active-status').property('text')
click('voice-provider-off')
assert find('voice-active-status').property('text') == 'Off'
click('voice-provider-auto')
click('voice-test')
assert find('voice-test-transcript').property('text') == 'Listening…'
click('voice-test')
assert find('voice-test-transcript').property('text') == 'An example draft.'
shot('test')
print(f'Voice typing {width}px: install, daemon, preview buttons and states passed')
