import pathlib,tempfile,unittest,wave
from tao_giong import split_script,export,Cancelled

class Fake:
    sample_rate=48000
    def list_preset_voices(self):return [('Minh Đức','Minh Đức')]
    def infer(self,*a,**kw):
        import numpy as np
        return (.18*np.sin(np.arange(24000)*.041)).astype('float32')

class Tests(unittest.TestCase):
    def test_split(self):
        s='Một câu dài có nhiều từ tiếng Việt. '+'ba '*88+'hết.\n\nĐoạn mới.'
        rows=split_script(s)
        self.assertEqual(s.split(),' '.join(x for x,_ in rows).split())
        self.assertTrue(all(len(x)<=142 for x,_ in rows))
        self.assertEqual(rows[-1][1],.45)
    def test_export_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/'thử.wav'
            export(Fake(),'Hai câu. Có dấu.','Minh Đức',p)
            with wave.open(str(p),'rb') as w:
                self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate()),(1,2,48000))
                self.assertGreater(w.getnframes(),48000)
            b=p.read_bytes()
            with self.assertRaises(Cancelled):
                export(Fake(),'Tệp cũ phải còn.','Minh Đức',p,cancelled=lambda:True)
            self.assertEqual(p.read_bytes(),b)
            self.assertEqual(list(pathlib.Path(tmp).iterdir()),[p])
if __name__=='__main__':unittest.main()
