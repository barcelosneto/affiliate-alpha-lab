import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import engine

class Tests(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(engine.plan('a\nb','x\ny'),[('a','x'),('b','y')])
        with self.assertRaises(ValueError): engine.plan('a\nb','x')
        with self.assertRaises(ValueError): engine.plan('')
    def test_payload(self):
        self.assertEqual(engine.payload('a',list(engine.FORMATS)[0])['parameters']['size'],'480*832')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.png'; Image.new('RGB',(500,500)).save(p)
            self.assertTrue(engine.payload('a',list(engine.FORMATS)[0],p)['input']['img_url'].startswith('data:image/jpeg;base64,'))
    def test_consent(self):
        with self.assertRaises(ValueError): engine.produce('a','',list(engine.FORMATS)[0],live=True)
    def test_endpoint(self):
        c=engine.WanClient('key','workspace','Singapore')
        self.assertEqual(c.base,'https://workspace.ap-southeast-1.maas.aliyuncs.com/api/v1')
    def test_render(self):
        with tempfile.TemporaryDirectory() as d, patch.object(engine,'ROOT',Path(d)):
            v,s,p=engine.produce('Cena de teste\nProduto em destaque','Olá.\nConfira o produto.',list(engine.FORMATS)[0])
            self.assertTrue(Path(v).exists()); self.assertTrue(Path(s).exists()); self.assertTrue(Path(p).exists()); self.assertGreaterEqual(engine.duration(v),9.9)
if __name__=='__main__': unittest.main()
