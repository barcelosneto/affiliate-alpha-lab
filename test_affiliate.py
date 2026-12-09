import unittest, tempfile, csv, json, subprocess, sys
from pathlib import Path
from datetime import datetime,timezone
import affiliate as a
class TestCommercial(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.c=a.connect(':memory:')
        with open('demo_products.csv',encoding='utf8') as f: rows=list(csv.DictReader(f))
        for r in rows: r['observed_at']=datetime.now(timezone.utc).isoformat()
        with (self.root/'p.csv').open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
        a.load_products(self.c,self.root/'p.csv')
    def tearDown(self): self.c.close(); self.tmp.cleanup()
    def test_rank(self):
        r=a.rank(self.c); self.assertEqual([x['id'] for x in r],['curso','compressor','fone']); self.assertEqual(r[0]['expected_net_brl'],105); self.assertEqual(r[1]['stress_net_brl'],28); self.assertFalse(r[2]['eligible'])
    def test_campaign(self):
        d=Path(a.campaign(self.c,'compressor','c',self.root)); self.assertTrue((d/'wan_input.json').exists()); self.assertIn('DEMONSTRAÇÃO', (d/'index.html').read_text(encoding='utf-8')); self.assertIn('afiliado',(d/'post.txt').read_text(encoding='utf-8')); self.assertEqual(len(json.loads((d/'distribution.json').read_text(encoding='utf-8'))),4)
        with self.assertRaises(ValueError): a.campaign(self.c,'fone','bad',self.root)
    def test_ledger(self):
        a.campaign(self.c,'curso','c',self.root); a.event(self.c,'v','c','view'); a.event(self.c,'cl','c','click'); self.assertTrue(a.event(self.c,'s','c','approved_commission',50)); self.assertFalse(a.event(self.c,'s','c','approved_commission',50)); a.event(self.c,'r','c','reversal',10); a.event(self.c,'cost','c','cost',15); self.assertEqual(a.analytics(self.c)[0]['net_brl'],25)
        with self.assertRaises(ValueError): a.event(self.c,'s','c','approved_commission',60)
    def test_unsafe_url(self):
        for url in ('javascript:alert(1)','http://example.com','https://user:pw@example.com','https://ex ample.com'):
            with self.assertRaises(ValueError): a.valid_url(url)
    def test_stale(self):
        p=a.product(self.c,'curso'); p['observed_at']='2020-01-01T00:00:00+00:00'; self.assertFalse(a.evaluate(p)['eligible'])
    def test_validation(self):
        for value in ('nan','-1','inf'):
            with self.assertRaises(ValueError): a.money(value)
        with self.assertRaises(ValueError): a.frac(1.1)
        with self.assertRaises(ValueError): a.ident('../escape')
class TestAmbiente(unittest.TestCase):
    def test_doctor_estrutura(self):
        d=a.ambiente()
        for k in ('python','ffmpeg','ffprobe','espeak_ou_espeak_ng','fonte_dejavu','Pillow','requests','gradio','utf8_stdout'):
            self.assertIn(k,d)
        self.assertIsInstance(d['ffmpeg'],bool); self.assertTrue(any(c.isdigit() for c in d['python']))
    def test_doctor_cli(self):
        raiz=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as td:
            r=subprocess.run([sys.executable,'affiliate.py','--db',str(Path(td)/'d.sqlite'),'doctor'],cwd=raiz,capture_output=True,text=True,encoding='utf-8',timeout=120)
        self.assertEqual(r.returncode,0,r.stderr); self.assertIn('python',json.loads(r.stdout))
    def test_cli_erro_limpo(self):
        raiz=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as td:
            r=subprocess.run([sys.executable,'affiliate.py','--db',str(Path(td)/'d.sqlite'),'campaign','inexistente','c1'],cwd=raiz,capture_output=True,text=True,encoding='utf-8',timeout=60)
        self.assertEqual(r.returncode,2); self.assertIn('Erro:',r.stderr); self.assertNotIn('Traceback',r.stderr)
if __name__=='__main__': unittest.main()
