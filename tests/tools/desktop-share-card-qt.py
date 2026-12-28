"""Isolated SettingsDesktopShare UI pointer checks (synthetic services, no shell)."""
from pathlib import Path
import sys
import tempfile
from PySide6.QtCore import Qt, QObject, QUrl, QPoint
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
repo = Path(__file__).resolve().parents[2]
p = Path(sys.argv[2]) if len(sys.argv)>2 else Path(tempfile.mkdtemp(prefix='pentad-desktop-card-'))
p.mkdir(parents=True,exist_ok=True)
imports = p/'imports'; imports.mkdir(exist_ok=True)
if not (imports/'qs').exists(): (imports/'qs').symlink_to(repo/'quickshell',target_is_directory=True)
app=QGuiApplication([]); v=QQuickView()
v.engine().addImportPath(str(imports));v.setResizeMode(QQuickView.SizeRootObjectToView)
v.setSource(QUrl.fromLocalFile(str(repo/'quickshell/tests/desktop-share-card.qml')))
if v.status()!=QQuickView.Ready: raise RuntimeError([e.toString() for e in v.errors()])
w=int(sys.argv[1]);v.resize(w,850);v.show();QTest.qWait(250)
r=v.rootObject()
def find(name):
    x=r.findChild(QObject,name); assert x is not None, name;return x
def click(name):
    x=find(name); assert x.property('visible') and x.property('enabled'),name
    point=x.mapToScene(x.boundingRect().center()).toPoint()
    assert 0<point.x()<w and 0<point.y()<v.height(),(name,point)
    QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(80)
def shot(name):
    QTest.mouseMove(v,QPoint(0,0));QTest.qWait(80)
    card=find('settings-desktop-share') if r.findChild(QObject,'settings-desktop-share') else find('desktop-card')
    assert card.property('implicitHeight')+32 < v.height(),card.property('implicitHeight')
    assert v.grabWindow().save(str(p/f'{w}-{name}.png'))
shot('idle');click('desktop-share-export');assert r.property('exports')==1
click('desktop-share-import');assert r.property('imports')==1 and find('desktop-share-review').property('visible')
shot('review');click('desktop-share-apply');assert r.property('applies')==1 and not find('desktop-share-review').property('visible')
click('desktop-share-undo');assert r.property('undos')==1
print(f'{w}px: export/import/review/apply/undo actual Qt pointer actions passed')
v.hide(); app.processEvents()
