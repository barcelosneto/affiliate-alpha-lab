"""Single-user, single-worker durable project queue. No paid POST retries."""
import os, json, uuid, threading, queue, time, re
from pathlib import Path
from decimal import Decimal
from PIL import Image, ImageOps
import engine

class Jobs:
    def __init__(self, root, producer=engine.produce):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
        self.producer=producer; self.lock=threading.RLock(); self.q=queue.Queue(); self.worker=None
    def path(self,jid):
        if not re.fullmatch(r'[0-9a-f]{32}',jid): raise ValueError('Projeto inválido.')
        return self.root/jid
    def read(self,jid): return json.loads((self.path(jid)/'job.json').read_text(encoding='utf-8'))
    def write(self,jid,data):
        p=self.path(jid)/'job.json'; temp=p.with_suffix('.tmp'); temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); temp.replace(p)
    def update(self,jid,**fields):
        with self.lock:
            data=self.read(jid); data.update(fields,updated=time.time()); self.write(jid,data)
    def list(self):
        with self.lock:
            data=[json.loads(p.read_text(encoding='utf-8')) for p in self.root.glob('*/job.json')]
        return sorted(data,key=lambda d:d['created'],reverse=True)
    def create(self,scenes,narration,fmt,image,live,consent):
        shots=engine.plan(scenes,narration)
        if fmt not in engine.FORMATS: raise ValueError('Formato inválido.')
        estimate=Decimal('0.10')*len(shots) if live else Decimal('0')
        if live:
            if not consent: raise ValueError('Confirme envio e custo antes de gerar.')
            engine.WanClient(os.getenv('DASHSCOPE_API_KEY',''),os.getenv('WAN_WORKSPACE',''),'Singapore')
            if estimate>Decimal(os.getenv('WAN_MAX_PROJECT_USD','0.30')): raise ValueError('Projeto excede o limite estimado configurado.')
        with self.lock:
            if len([d for d in self.list() if d['state'] in ('queued','running')])>=4: raise ValueError('Fila cheia.')
            # Guard against accidental double-clicks while an identical project is active.
            jid=uuid.uuid4().hex; folder=self.path(jid); folder.mkdir()
            try:
                if image:
                    with Image.open(image) as im:
                        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1600,1600)); im.save(folder/'input.jpg',quality=90)
                d={'id':jid,'created':time.time(),'state':'queued','message':'Na fila','scenes':scenes,'narration':narration,'fmt':fmt,'image':bool(image),'live':live,'estimate_usd':str(estimate)}
                # A content match is only deduplicated while active; user may explicitly start a new project later.
                import hashlib
                h=hashlib.sha256(json.dumps([scenes,narration,fmt,live],ensure_ascii=False).encode())
                if image: h.update((folder/'input.jpg').read_bytes())
                d['fingerprint']=h.hexdigest()
                existing=next((x for x in self.list() if x.get('fingerprint')==d['fingerprint'] and x['state'] in ('queued','running')),None)
                if existing:
                    import shutil; shutil.rmtree(folder); return existing['id']
                self.write(jid,d); self.q.put(jid); return jid
            except Exception:
                import shutil; shutil.rmtree(folder,ignore_errors=True); raise
    def resume(self,jid):
        with self.lock:
            d=self.read(jid)
            if d['state']!='error': raise ValueError('Somente projetos interrompidos podem ser retomados.')
            self.update(jid,state='queued',message='Retomando o mesmo projeto'); self.q.put(jid)
    def start(self):
        if self.worker and self.worker.is_alive(): return
        # At process restart, continue existing jobs using the same per-scene journals.
        for d in reversed(self.list()):
            if d['state'] in ('queued','running'):
                self.update(d['id'],state='queued',message='Recuperado após reinício'); self.q.put(d['id'])
        self.worker=threading.Thread(target=self.loop,daemon=True); self.worker.start()
    def process(self,jid):
        d=self.read(jid)
        if d['state']!='queued': return
        self.update(jid,state='running',message='Preparando cenas')
        try:
            f=self.path(jid)
            self.producer(d['scenes'],d['narration'],d['fmt'],f/'input.jpg' if d['image'] else None,d['live'],os.getenv('DASHSCOPE_API_KEY',''),os.getenv('WAN_WORKSPACE',''),'Singapore',True,lambda m:self.update(jid,message=m),folder=f)
            self.update(jid,state='done',message='MP4 pronto')
        except Exception as e:
            # Requests exceptions can contain signed URLs; do not expose them.
            msg=str(e) if isinstance(e,(ValueError,RuntimeError,TimeoutError)) and not isinstance(e,engine.requests.RequestException) else type(e).__name__
            self.update(jid,state='error',message=msg[:500])
    def loop(self):
        while True:
            jid=self.q.get()
            try: self.process(jid)
            finally: self.q.task_done()
