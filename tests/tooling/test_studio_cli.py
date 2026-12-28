import json, tempfile, pathlib, os, sys, unittest, subprocess
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'tools'))
import pentad_studio as studio
class StudioCliTests(unittest.TestCase):
 def test_regular_bounded_input_and_explicit_consent(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); file=root/'design.json'; file.write_text('{"format":"pentad-studio-card"}')
   self.assertEqual(studio.payload(['preview',str(file)])['action'],'preview')
   self.assertTrue(studio.payload(['apply',str(file),'--confirm'])['confirmed'])
   with self.assertRaises(SystemExit):studio.payload(['apply',str(file)])
   link=root/'link';link.symlink_to(file)
   with self.assertRaises(OSError):studio.payload(['preview',str(link)])
   fifo=root/'fifo';os.mkfifo(fifo)
   with self.assertRaises(ValueError):studio.payload(['preview',str(fifo)])
   file.write_text('{"x":1,"x":2}')
   with self.assertRaises(ValueError):studio.payload(['preview',str(file)])
   file.write_text(' '*17000)
   with self.assertRaises(ValueError):studio.payload(['preview',str(file)])
 def test_real_launcher_waits_for_studio_receipt(self):
  repo=pathlib.Path(__file__).resolve().parents[2]
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); log=root/'log'; bindir=root/'bin';bindir.mkdir();qs=bindir/'qs';file=repo/'packages/studio/v1/starter.json'
   qs.write_text("""#!/usr/bin/env python3
import json, os, sys
assert sys.argv[1:3]==['ipc','--path']
assert sys.argv[4:8]==['call','pentad','request','studio']
data=json.loads(sys.argv[8]);open(os.environ['FAKE_QS_LOG'],'a').write(json.dumps(data)+'\\n')
if data['action']=='apply':print('{\"ok\":true,\"pending\":true,\"ticket\":\"studio-test\"}')
elif data['action']=='status':print('{\"ok\":true,\"pending\":false,\"ticket\":\"studio-test\",\"reason\":\"added\"}')
else:raise AssertionError(data)
""");qs.chmod(0o755)
   env=os.environ.copy();env.update(PATH=str(bindir)+':'+env['PATH'],HOME=d,XDG_CONFIG_HOME=d,XDG_STATE_HOME=d,XDG_CACHE_HOME=d,FAKE_QS_LOG=str(log))
   for key in ['DISPLAY','WAYLAND_DISPLAY','DBUS_SESSION_BUS_ADDRESS','HYPRLAND_INSTANCE_SIGNATURE']:env.pop(key,None)
   reply=subprocess.run([str(repo/'scripts/pentad'),'studio','apply',str(file),'--confirm','--path',str(root)],capture_output=True,text=True,env=env,timeout=10)
   self.assertEqual(reply.returncode,0,reply.stderr);self.assertEqual(json.loads(reply.stdout)['reason'],'added')
   records=[json.loads(line) for line in log.read_text().splitlines()];self.assertEqual(records,[{'action':'apply','file':json.loads(file.read_text()),'confirmed':True},{'action':'status','ticket':'studio-test'}])
if __name__=='__main__':unittest.main()
