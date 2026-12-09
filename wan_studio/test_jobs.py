import os, tempfile, unittest,json
from pathlib import Path
from unittest.mock import patch, MagicMock
import engine
from jobs import Jobs
FMT=next(iter(engine.FORMATS))
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root=Path(self.temp.name)
    def test_duplicate_active(self):
        j=Jobs(self.root); a=j.create('test','',FMT,None,False,False); b=j.create('test','',FMT,None,False,False); self.assertEqual(a,b)
    def test_cost_and_consent(self):
        j=Jobs(self.root)
        with patch.dict(os.environ,{'DASHSCOPE_API_KEY':'key','WAN_WORKSPACE':'test','WAN_MAX_PROJECT_USD':'0.10'}):
            with self.assertRaises(ValueError): j.create('test','',FMT,None,True,False)
            with self.assertRaises(ValueError): j.create('a\nb','',FMT,None,True,True)
            jid=j.create('a','',FMT,None,True,True); self.assertEqual(j.read(jid)['estimate_usd'],'0.10')
    def test_saved_queue(self):
        p=MagicMock(); j=Jobs(self.root,p); jid=j.create('test','',FMT,None,False,False); j.update(jid,state='running')
        new=Jobs(self.root,p); new.start(); new.q.join(); self.assertEqual(new.read(jid)['state'],'done'); p.assert_called_once()
    def test_uncertain_submission(self):
        c=engine.WanClient('key','workspace','Singapore'); dest=self.root/'raw.mp4'; body=engine.payload('a',FMT)
        with patch.object(c,'request',side_effect=engine.requests.Timeout) as r:
            with self.assertRaises(engine.requests.Timeout): c.submit(body,dest)
            with self.assertRaisesRegex(RuntimeError,'incerto'): c.submit(body,dest)
            self.assertEqual(r.call_count,1)
    def test_resume_existing_remote(self):
        c=engine.WanClient('key','workspace','Singapore'); dest=self.root/'raw.mp4'; dest.with_suffix('.task.json').write_text(json.dumps({'task_id':'old','model':'wan2.2-t2v-plus'}),encoding='utf-8')
        with patch.object(c,'request',return_value={'output':{'task_status':'FAILED'}}) as r:
            with self.assertRaisesRegex(RuntimeError,'FAILED'): c.submit(engine.payload('a',FMT),dest)
            self.assertEqual(r.call_args.args,('GET','/tasks/old'))
    def test_remote_mock_end_to_end(self):
        sample=self.root/'fixture.mp4'; engine.run('-f','lavfi','-i','color=c=blue:s=320x240:r=24','-t','1','-c:v','libx264','-pix_fmt','yuv420p',sample)
        response=MagicMock(); response.__enter__.return_value=response; response.status_code=200; response.iter_content.return_value=[sample.read_bytes()]
        with patch.dict(os.environ,{'DASHSCOPE_API_KEY':'key','WAN_WORKSPACE':'test'}),patch.object(engine.WanClient,'request',side_effect=[{'output':{'task_id':'remote-1'}},{'output':{'task_status':'SUCCEEDED','video_url':'https://dashscope-result.oss.aliyuncs.com/clip.mp4'}}]) as req,patch.object(engine.requests,'get',return_value=response):
            j=Jobs(self.root/'jobs'); jid=j.create('test','Olá.',FMT,None,True,True); j.process(jid); self.assertEqual(j.read(jid)['state'],'done',j.read(jid)); self.assertTrue((j.path(jid)/'video.mp4').exists()); self.assertEqual(req.call_count,2)
    def test_ui_import(self):
        import app
        self.assertIsNotNone(app.demo)
if __name__=='__main__': unittest.main()
