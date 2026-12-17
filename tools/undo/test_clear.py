import sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
import clear_og as c
class Tests(unittest.TestCase):
 def test_profiles(self):
    for p,(s,_,e) in c.PROFILES.items():
        self.assertEqual([l for l,_ in c.plan(p)],[20,17,20,17,6,14])
        for l,n in c.plan(p)+[(8,s),(18,e)]:
            self.assertRegex(c.PINS[f'libJit_level{l}_{n}.so'],r'^[0-9a-f]{64}$')
 def test_partial(self):
    s,_,e=c.PROFILES['5376']
    t='Level 8: complete. Stored record: stock. The 13 table sites: 13 stock, 0 changed, 0 other'
    u=f'Level 18 ({e}): verdict APPLIED. av-cam.bin: guards 45 as in the file, 0 not; sites 0 stock, 437 target, 0 other. libmpr.so at 0x123-0x456 r-xp: guards 41 as in the file, 0 not; sites 0 stock, 14 target, 0 other'
    self.assertEqual(c.classify(t,8,s),'stock')
    self.assertEqual(c.classify(u,18,e),'applied')
    self.assertEqual(c.classify(u.replace('41 as','40 as'),18,e),'unknown')
    self.assertEqual(c.classify(t.replace('complete','NOT complete'),8,s),'unknown')
    v=u.replace('APPLIED','READY').replace('0 stock, 437 target','437 stock, 0 target').replace('0 stock, 14 target','14 stock, 0 target')
    self.assertEqual(c.classify(v,18,e),'stock')
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'open_gate_apply.py').touch()
        kit=Mock()
        with patch.dict(sys.modules,open_gate_apply=kit),patch.object(sys,'argv',['script','5376','--undo','--kit',tmp]):
            self.assertEqual(c.main(),2)
            kit.one_session_modules.assert_not_called()
            with patch.object(c,'check_files',return_value=[]),patch.object(c,'verify',return_value=['stock','applied']):
                self.assertEqual(c.main(),1)
                kit.one_session_apply.assert_not_called()
 def test_tamper(self):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp,'helper','libJit_level6_og5376n880ntsc_v1.so')
        f.parent.mkdir()
        f.write_bytes(b'bad')
        self.assertEqual(c.check_files(Path(tmp),[(6,'og5376n880ntsc_v1')]),[f.name])
if __name__=='__main__':unittest.main()
