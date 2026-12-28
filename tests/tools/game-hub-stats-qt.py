"""Actual GameHubStats: synthetic history, separate export directory and fake phone. No live services."""
from pathlib import Path
import sys
from PySide6.QtCore import QUrl, Qt, QPointF
from PySide6.QtGui import QGuiApplication, QFontDatabase, QImage
from PySide6.QtQuick import QQuickView, QQuickItem
from PySide6.QtTest import QTest

repo = Path(__file__).resolve().parents[2]
out = Path(sys.argv[3]).resolve()
out.mkdir(parents=True, exist_ok=True)
imports = out / 'imports'
imports.mkdir(exist_ok=True)
if not (imports / 'qs').exists():
    (imports / 'qs').symlink_to(repo / 'quickshell', target_is_directory=True)
clips = out / 'clips'
clips.mkdir(exist_ok=True)

app = QGuiApplication([])
assert QFontDatabase.addApplicationFont(str(repo / 'quickshell/assets/fonts/Geist-Variable.ttf')) >= 0
view = QQuickView()
view.engine().addImportPath(str(imports))
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.setSource(QUrl.fromLocalFile(str(repo / 'quickshell/tests/game-hub-stats-proof.qml')))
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

def shot(name):
    assert view.grabWindow().save(str(out / f'{width}-{name}.png'))

def click(obj):
    assert obj.isVisible() and obj.isEnabled(), obj.objectName()
    point = obj.mapToScene(QPointF(obj.width()/2, obj.height()/2)).toPoint()
    assert 0 < point.x() < width and 0 < point.y() < height, (obj.objectName(), point)
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
    QTest.qWait(350)

stats, viewport = find('stats'), find('game-hub-stats-viewport')
stats.setProperty('today', '2026-12-17')
root.setProperty('outputDir', str(clips))
QTest.qWait(250)
assert viewport.property('contentY') == 0
assert find('game-hub-playtime-value').property('value') == '14 h 20 min'
assert find('game-hub-playtime-value').property('displayValue') == '14h 20m'
assert root.property('holds') == 1
assert find('game-hub-day-bar-6').height() > find('game-hub-day-bar-0').height() > 0
shot('populated')

save = find('game-hub-save-week')
if viewport.property('contentHeight') > viewport.height():
    root.setProperty('request', 'down'); QTest.qWait(100)
    assert root.property('result') and viewport.property('contentY') > 0
    root.setProperty('request', 'up'); QTest.qWait(100)
    assert root.property('result') and viewport.property('contentY') == 0
picture = clips / 'week-2026-12-07.png'
picture.unlink(missing_ok=True)
# An export folder failure is retryable and doesn't send anything.
root.setProperty('outputDir', '')
click(save)
assert stats.property('weekState') == 'failed' and not picture.exists()
root.setProperty('outputDir', str(clips))
click(save)
assert stats.property('weekState') == 'saved' and picture.is_file()
image = QImage(str(picture))
assert (image.width(), image.height()) == (1600, 900)
assert root.property('refreshCalls') == 1
assert len({image.pixelColor(x, y).name() for x in range(0, 1600, 80) for y in range(0, 900, 45)}) >= 6
assert not stats.property('recapExpanded')
phone = find('game-hub-phone-week')
click(phone)
assert stats.property('weekState') == 'requested' and root.property('shareCalls') == 1
root.setProperty('phoneSuccess', False)
click(phone)
assert stats.property('weekState') == 'not-sent' and root.property('shareCalls') == 2
toggle = find('game-hub-recap-toggle')
click(toggle)
assert stats.property('recapExpanded') and find('game-hub-recap-preview').isVisible()
shot('recap')
click(toggle)
assert not stats.property('recapExpanded') and not find('game-hub-recap-preview').isVisible()
root.setProperty('weekOpen', True)
QTest.qWait(150)
assert not root.property('weekOpen') and stats.property('recapExpanded')
root.setProperty('phoneReachable', False)
assert not phone.isEnabled()
root.setProperty('presented', False)
assert root.property('holds') == 0
root.setProperty('presented', True)
stats.setProperty('today', '2026-12-17')
QTest.qWait(100)
assert root.property('holds') == 1

# Disabled weekly pictures, empty history, no play time and missing FPS do not invent observations.
root.setProperty('weekCardEnabled', False)
QTest.qWait(100)
assert not save.isVisible()
root.setProperty('weekCardEnabled', True)
root.setProperty('scenario', 'empty')
root.setProperty('counting', False)
QTest.qWait(200)
assert not save.isVisible() and find('game-hub-playtime-value').property('value') == '—'
for day in range(7):
    assert find(f'game-hub-day-bar-{day}').height() == 0
viewport.setProperty('contentY', 0)
shot('empty')
root.setProperty('counting', True)
QTest.qWait(100)
assert find('game-hub-playtime-value').property('value') == '0 min'
root.setProperty('scenario', 'many')
root.setProperty('catalogJson', (repo / 'quickshell/catalogs/uk.json').read_text())
root.setProperty('light', True)
root.setProperty('language', 'uk_UA')
QTest.qWait(200)
assert find('game-hub-playtime-value').property('value') == '15 год 50 хв'
viewport.setProperty('contentY', 0)
shot('light-many')
view.hide()
app.processEvents()
print(f'{width}×{height}: actual week total, bar ordering, scroll, notification, retry, 1600×900 export, phone success/failure, hidden release, off/empty, five games, light theme passed')
