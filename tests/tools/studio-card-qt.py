"""Actual Studio Settings and PluginHost, with a fake CAS Config/no host services."""
from pathlib import Path
import sys,json
from PySide6.QtCore import Qt,QObject,QUrl,QPoint
from PySide6.QtGui import QGuiApplication,QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
repo=Path(__file__).resolve().parents[2];out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
imports=out/'imports';imports.mkdir(exist_ok=True)
if not (imports/'qs').exists():(imports/'qs').symlink_to(repo/'quickshell',target_is_directory=True)
app=QGuiApplication([]);assert QFontDatabase.addApplicationFont(str(repo/'quickshell/assets/fonts/Geist-Variable.ttf'))>=0
v=QQuickView();v.engine().addImportPath(str(imports));v.setResizeMode(QQuickView.SizeRootObjectToView)
v.setSource(QUrl.fromLocalFile(str(repo/'quickshell/tests/studio-card-proof.qml')))
if v.status()!=QQuickView.Ready:raise RuntimeError([e.toString() for e in v.errors()])
r=v.rootObject();catalog={}
for path in (repo/'quickshell/widgets').glob('*/manifest.json'):
 m=json.loads(path.read_text());catalog[m['id']]={'manifest':m,'builtin':True}
r.setProperty('catalogJson',json.dumps(catalog));
if len(sys.argv)>3:r.setProperty('inputJson',Path(sys.argv[3]).read_text())
else:
 f=json.loads(r.property('inputJson'));f['design']['blocks'].append({'type':'meter','label':'Manual value','value':65});r.setProperty('inputJson',json.dumps(f))
w=int(sys.argv[1]);v.resize(w,850);v.show();QTest.qWait(250)
def find(name):
 def descend(item):
  if item.objectName()==name:return item
  for child in item.childItems():
   m=descend(child)
   if m is not None:return m
 x=descend(v.contentItem());assert x is not None,name;return x
def click(name):
 x=find(name);assert x.property('visible') and x.property('enabled'),name
 point=x.mapToScene(x.boundingRect().center()).toPoint();assert 0<point.x()<w and 0<point.y()<v.height(),(name,point)
 QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(200)
def shot(name):
 QTest.mouseMove(v,QPoint(0,0));QTest.qWait(100);assert v.grabWindow().save(str(out/f'{w}-{name}.png'))
config=r.property('config');assert r.review();QTest.qWait(150);assert config.property('serial')==0
shot('review');click('studio-apply');assert config.property('serial')==1
host=find('studio-host');assert host.property('diagnostic')=='' and host.property('visible');assert host.property('view').property('parsed').toVariant()['ok'];shot('installed')
click('studio-undo');assert config.property('serial')==2
assert r.review();config.intervene();click('studio-apply');assert config.property('serial')==2
assert r.review();click('studio-apply');assert config.property('serial')==3
config.intervene();click('studio-undo');assert config.property('serial')==3
# Invalid persisted text renders no blocks; this never reaches a Loader or source URL.
bad=json.loads(r.property('inputJson'));bad['design']['blocks'][0]['command']='fake'
host.setProperty('settings',{'designJson':json.dumps(bad)});QTest.qWait(100)
assert not host.property('view').property('parsed').toVariant()['ok']
print(f'{w}px: actual Settings preview/add, PluginHost load, undo and stale refusal, malformed persisted widget fail-closed passed')
v.hide();app.processEvents()
