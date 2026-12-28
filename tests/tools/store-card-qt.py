"""Actual Store page and StoreTemplates pointer/receipt proof with isolated fake Config/network.
Run with import dir containing qs symlink and a no-I/O Quickshell.Io FileView stub.
"""
from pathlib import Path
import sys
from PySide6.QtCore import Qt, QObject, QUrl, QPoint
from PySide6.QtGui import QGuiApplication, QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
repo = Path(__file__).resolve().parents[2]
p = Path(sys.argv[2]); p.mkdir(parents=True,exist_ok=True)
imports=p/'imports'; imports.mkdir(exist_ok=True)
if not (imports/'qs').exists(): (imports/'qs').symlink_to(repo/'quickshell',target_is_directory=True)
io=imports/'Quickshell/Io'; io.mkdir(parents=True,exist_ok=True)
(io/'qmldir').write_text('module Quickshell.Io\nFileView 1.0 FileView.qml\n')
(io/'FileView.qml').write_text('import QtQml\nQtObject { property string path; property bool printErrors; property bool blockLoading; signal loaded(); function text(){return ""} }\n')
app=QGuiApplication([]); assert QFontDatabase.addApplicationFont(str(repo/"quickshell/assets/fonts/Geist-Variable.ttf")) >= 0
v=QQuickView()
v.engine().addImportPath(str(p/'imports'));v.setResizeMode(QQuickView.SizeRootObjectToView)
v.setSource(QUrl.fromLocalFile(str(repo/'quickshell/tests/store-card.qml')))
if v.status()!=QQuickView.Ready: raise RuntimeError([e.toString() for e in v.errors()])
w=int(sys.argv[1]);v.resize(w,900);v.show();QTest.qWait(250);r=v.rootObject()
def find(name):
    # Popup descendants are reparented to Overlay.
    def descend(item):
        if item.objectName()==name: return item
        for child in item.childItems():
            match=descend(child)
            if match is not None: return match
        return None
    result=descend(v.contentItem()); assert result is not None,name
    return result
def click(name):
    x=find(name); assert x.property('visible') and x.property('enabled'),name
    point=x.mapToScene(x.boundingRect().center()).toPoint()
    assert 0<point.x()<w and 0<point.y()<v.height(),(name,point)
    QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(240)
def shot(name):
    QTest.mouseMove(v,QPoint(0,0));QTest.qWait(80); assert v.grabWindow().save(str(p/f'{w}-{name}.png'))
shot('store');click('catalog-filter-automation');click('catalog-card-pentad.low-motion');shot('review')
config=r.property('config'); backend=r.property('backend');assert config.property('saves')==0
click('store-template-apply');assert config.property('saves')==1
click('store-template-undo');assert config.property('saves')==2
click('store-template-apply');config.intervene();click('store-template-apply');assert config.property('saves')==2
QTest.keyClick(v,Qt.Key_Escape);QTest.qWait(250);click('catalog-filter-widget');click('catalog-card-maxxxbond.downloader');assert backend.property('inspections')==0
click('catalog-install');assert backend.property('inspections')==1 and backend.property('installs')==0;shot('permissions');click('catalog-install');assert backend.property('installs')==1
QTest.keyClick(v,Qt.Key_Escape);QTest.qWait(250);click('catalog-filter-theme');click('catalog-card-pentad.dusk')
click('catalog-install');shot('theme');click('catalog-install');assert config.property('saves')==2
click('catalog-apply');assert config.property('saves')==3
click('catalog-theme-undo');assert config.property('saves')==4
click('catalog-apply');assert config.property('saves')==5
config.intervene();click('catalog-theme-undo');assert config.property('saves')==5
click('catalog-remove')
print(f'{w}px: Store filter/review/apply/undo/stale refusal/inspect/install/theme preview and theme apply/undo/stale refusal/remove pointer checks passed')
v.hide();app.processEvents()
