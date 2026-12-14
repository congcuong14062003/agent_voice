import pathlib,tempfile,unittest
from tao_giong import produce, convert_audio, Cancelled
from test_tool import Fake

class Mp3Tests(unittest.TestCase):
    def test_gen_mp3(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'bài 01.mp3'
            generate=lambda:produce(Fake(),'Hai câu. Có dấu.','Minh Đức',p,1.15,.94,1,160,.65)
            self.assertEqual(generate(),p)
            self.assertTrue(p.read_bytes().startswith(b'ID3'))
            self.assertGreater(p.stat().st_size,5000)
            before=p.read_bytes()
            with self.assertRaises(Cancelled):
                produce(Fake(),'Tệp cũ phải còn.','Minh Đức',p,1,1,0,160,.65,cancelled=lambda:True)
            self.assertEqual(p.read_bytes(),before)
            self.assertEqual(list(p.parent.iterdir()),[p])
    def test_settings(self):
        with self.assertRaises(ValueError):
            convert_audio('speech.wav','voice.mp3',speed=2.5)
if __name__=='__main__':unittest.main()
