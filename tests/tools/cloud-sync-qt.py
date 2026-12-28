"""Actual CloudSync + DesktopSetup settings and CAS flows. Transport is mocked; no host files or network."""
from pathlib import Path
import sys,json
from PySide6.QtCore import Qt,QUrl,QPoint
from PySide6.QtGui import QGuiApplication,QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
repo=Path(__file__).resolve().parents[2];out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
imports=out/'imports';imports.mkdir(exist_ok=True)
if not (imports/'qs').exists():(imports/'qs').symlink_to(repo/'quickshell',target_is_directory=True)
app=QGuiApplication([]);assert QFontDatabase.addApplicationFont(str(repo/'quickshell/assets/fonts/Geist-Variable.ttf'))>=0
v=QQuickView();v.engine().addImportPath(str(imports));v.setResizeMode(QQuickView.SizeRootObjectToView)
v.setSource(QUrl.fromLocalFile(str(repo/'quickshell/tests/cloud-sync-proof.qml')))
if v.status()!=QQuickView.Ready:raise RuntimeError([e.toString() for e in v.errors()])
r=v.rootObject();catalog={}
for path in (repo/'quickshell/widgets').glob('*/manifest.json'):
 m=json.loads(path.read_text());catalog[m['id']]={'manifest':m,'builtin':True}
r.setProperty('catalogJson',json.dumps(catalog));w=int(sys.argv[1]);v.resize(w,1000);v.show();QTest.qWait(250)
def descend(item,name):
 if item.objectName()==name:return item
 for child in item.childItems():
  found=descend(child,name)
  if found is not None:return found
 return None
def find(name):
 x=descend(v.contentItem(),name);assert x is not None,name;return x
def click(name):
 x=find(name);assert x.property('visible') and x.property('enabled'),name
 point=x.mapToScene(x.boundingRect().center()).toPoint();assert 0<point.x()<w and 0<point.y()<v.height(),(name,point)
 QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(150)
def shot(name):
 QTest.mouseMove(v,QPoint(0,0));QTest.qWait(100);assert v.grabWindow().save(str(out/f'{w}-{name}.png'))
config=r.property('config');assert r.property('calls').toVariant()==['status'];shot('idle')
click('cloud-init');assert config.property('serial')==0;click('cloud-upload');assert not r.property('failure');click('cloud-recovery');shot('paired')
r.setProperty('cloudConflict',True);click('cloud-pull');assert config.property('serial')==0 and not find('desktop-share-review').property('visible')
r.setProperty('cloudConflict',False);click('cloud-pull');assert config.property('serial')==0 and find('desktop-share-review').property('visible');shot('review')
click('desktop-share-apply');assert config.property('serial')==2
click('desktop-share-undo');assert config.property('serial')==4
click('cloud-manage');click('cloud-delete');assert r.property('localPair');click('cloud-confirm');assert not r.property('localPair') and config.property('serial')==4
print(f'{w}px: local status only, explicit init/upload/recovery, conflict no write, pull actual review then apply/undo CAS, delete confirmation passed')
v.hide();app.processEvents()
