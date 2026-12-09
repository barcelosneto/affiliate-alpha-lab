"""Wan Studio: geração, montagem e exportação de vídeos."""
import base64, io, json, os, re, shutil, subprocess, time, uuid, textwrap
from pathlib import Path
from urllib.parse import urlparse
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

FORMATS={'9:16 (Reels / Shorts)':(720,1280),'16:9 (YouTube)':(1280,720),'1:1 (Feed)':(720,720)}
SIZES={'9:16 (Reels / Shorts)':'480*832','16:9 (YouTube)':'832*480','1:1 (Feed)':'624*624'}
ROOT=Path(os.getenv('OUTPUT_DIR','outputs')).resolve()
REGIONS={'Singapore':'ap-southeast-1','Virginia':'us-east-1','Frankfurt':'eu-central-1','Pequim':'cn-beijing'}

def run(*args, cwd=None):
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2',*map(str,args)],cwd=cwd,check=True,timeout=180)

def duration(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(path)],timeout=30))

def plan(scenes, narration=''):
    prompts=[s.strip() for s in scenes.splitlines() if s.strip()]
    lines=[s.strip() for s in narration.splitlines() if s.strip()]
    if not 1<=len(prompts)<=6: raise ValueError('Informe de 1 a 6 cenas, uma por linha.')
    if any(len(p)>800 for p in prompts): raise ValueError('Cada prompt deve ter até 800 caracteres.')
    if lines and len(lines)!=len(prompts): raise ValueError('Use uma linha de narração para cada cena.')
    if any(len(s)>140 for s in lines): raise ValueError('Limite de 140 caracteres por fala; prefira frases curtas.')
    return list(zip(prompts,lines or ['']*len(prompts)))

def image_data(path, fmt=None):
    with Image.open(path) as im:
        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1600,1600))
        if fmt: im=ImageOps.pad(im,FORMATS[fmt],color='black')
        b=io.BytesIO(); im.save(b,'JPEG',quality=90)
    return 'data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()

def payload(prompt, fmt, image=None):
    if image:
        return {'model':'wan2.2-i2v-plus','input':{'prompt':prompt,'img_url':image_data(image,fmt)},'parameters':{'resolution':'480P','prompt_extend':True}}
    return {'model':'wan2.2-t2v-plus','input':{'prompt':prompt},'parameters':{'size':SIZES[fmt],'prompt_extend':True}}

class WanClient:
    def __init__(self, key, workspace, region):
        if not key or not re.fullmatch(r'[a-zA-Z0-9-]+',workspace or '') or region not in REGIONS: raise ValueError('Configure chave, Workspace ID e região da Alibaba.')
        self.base=f'https://{workspace}.{REGIONS[region]}.maas.aliyuncs.com/api/v1'
        self.headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'}
    def request(self, method, path, **kwargs):
        headers={**self.headers,**kwargs.pop('headers',{})}
        response=requests.request(method,self.base+path,headers=headers,timeout=60,**kwargs)
        if not response.ok: raise RuntimeError(f'Alibaba HTTP {response.status_code}; confira conta, região, saldo e parâmetros.')
        data=response.json()
        if data.get('code'): raise RuntimeError('Alibaba: '+str(data['code']))
        return data
    def submit(self, body, dest, notify=lambda x:None, path='/services/aigc/video-generation/video-synthesis'):
        # Never automatically retry a potentially billable POST.
        journal=dest.with_suffix('.task.json')
        def save(data):
            temp=journal.with_suffix('.tmp'); temp.write_text(json.dumps(data),encoding='utf-8'); temp.replace(journal)
        if dest.exists() and dest.stat().st_size and journal.exists():
            try:
                if duration(dest)>0: return dest
            except Exception: pass
        if journal.exists():
            record=json.loads(journal.read_text(encoding='utf-8')); task=record.get('task_id')
            if not task: raise RuntimeError('Envio anterior incerto. Confira o painel Alibaba antes de criar outra tarefa.')
        else:
            save({'model':body['model'],'state':'submitting'})
            data=self.request('POST',path,json=body,headers={'X-DashScope-Async':'enable'})
            task=data['output']['task_id']
            save({'task_id':task,'model':body['model']})
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',task): raise RuntimeError('ID de tarefa inválido.')
        for _ in range(180):
            try:
                result=self.request('GET','/tasks/'+task)['output']
            except (requests.RequestException, RuntimeError):
                notify(f'Consulta indisponível; retomando tarefa {task}'); time.sleep(10); continue
            status=result.get('task_status'); notify(f'Wan: {status} | {task}')
            if status=='SUCCEEDED':
                url=result.get('video_url') or (result.get('results') or {}).get('video_url')
                u=urlparse(url or '')
                if u.scheme!='https' or not u.hostname or not u.hostname.endswith('.aliyuncs.com') or u.username or u.password or u.port not in (None,443): raise RuntimeError('URL de resultado fora do domínio Alibaba.')
                part=dest.with_suffix('.part'); total=0
                try:
                    with requests.get(url,stream=True,timeout=(20,90),allow_redirects=False) as r:
                        if r.status_code!=200: raise RuntimeError(f'Download HTTP {r.status_code}')
                        with part.open('wb') as f:
                            for chunk in r.iter_content(1024*1024):
                                total+=len(chunk)
                                if total>250*1024*1024: raise RuntimeError('Vídeo excede 250 MB.')
                                f.write(chunk)
                    if duration(part)<=0: raise RuntimeError('Vídeo inválido.')
                    part.replace(dest)
                finally: part.unlink(missing_ok=True)
                return dest
            if status in ('FAILED','CANCELED','UNKNOWN'): raise RuntimeError(f'Tarefa {task}: {status} ({result.get("code", "")})')
            time.sleep(10)
        raise TimeoutError(f'Prazo de consulta excedido: {task}. Retome o mesmo projeto, sem novo envio.')
    def avatar(self, image_url,audio_url,dest,notify):
        if '.cn-beijing.' not in self.base: raise ValueError('S2V requer workspace e chave da região Pequim.')
        for u in (image_url,audio_url):
            if urlparse(u).scheme!='https' or not urlparse(u).netloc: raise ValueError('Use URLs HTTPS de mídia autorizada.')
        check=self.request('POST','/services/aigc/image2video/face-detect',json={'model':'wan2.2-s2v-detect','input':{'image_url':image_url}})
        if not check['output'].get('check_pass'): raise ValueError('Imagem reprovada na verificação S2V.')
        return self.submit({'model':'wan2.2-s2v','input':{'image_url':image_url,'audio_url':audio_url},'parameters':{'resolution':'480P'}},dest,notify,'/services/aigc/image2video/video-synthesis')

def _fonte(bold,size):
    nome='DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    candidatos=[Path('/usr/share/fonts/truetype/dejavu')/nome,Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/nome]
    for p in candidatos:
        if p.exists(): return ImageFont.truetype(str(p),size)
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()

def card_frame(dest, prompt, fmt, index, image=None):
    w,h=FORMATS[fmt]; im=Image.new('RGB',(w,h),'#121b2d'); draw=ImageDraw.Draw(im)
    if image:
        with Image.open(image) as src: im.paste(ImageOps.contain(ImageOps.exif_transpose(src).convert('RGB'),(w-64,int(h*.48))), (32,int(h*.16)))
    draw=ImageDraw.Draw(im); draw.rectangle((0,0,w,12),fill='#49d7cb'); draw.text((32,35),'WAN STUDIO  /  PRÉVIA',font=_fonte(True,24),fill='#49d7cb')
    draw.text((32,100),f'CENA {index:02d}',font=_fonte(True,38),fill='white')
    lines=textwrap.wrap(prompt,width=max(24,w//22))[:7]
    draw.multiline_text((32,int(h*.63) if image else int(h*.32)),'\n'.join(lines),font=_fonte(False,28),fill='white',spacing=12)
    draw.text((32,h-60),'DEMONSTRAÇÃO • SEM GERAÇÃO IA',font=_fonte(True,21),fill='#aab6c8'); im.save(dest)

def stamp(t):
    ms=round(t*1000); return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def make_voice(text, dest):
    exe=shutil.which('espeak-ng') or shutil.which('espeak')
    if not exe: raise RuntimeError('eSpeak/espeak-ng não encontrado no PATH; instale para gerar a narração.')
    env=None; dados=Path(exe).resolve().parent/'espeak-ng-data'
    if dados.is_dir() and not os.environ.get('ESPEAK_DATA_PATH'): env={**os.environ,'ESPEAK_DATA_PATH':str(dados)}
    subprocess.run([exe,'-v','pt-br','-s','165','-w',str(dest),'--',text],check=True,timeout=30,env=env)
    if duration(dest)>15: raise ValueError('Narração longa demais para uma cena; encurte a frase.')

def produce(scenes,narration,fmt,image=None,live=False,key='',workspace='',region='Singapore',consent=False,notify=lambda x:None,folder=None):
    shots=plan(scenes,narration); w,h=FORMATS[fmt]
    if live and not consent: raise ValueError('Confirme a cobrança e o envio de mídia ao provedor.')
    client=WanClient(key,workspace,region) if live else None
    folder=Path(folder) if folder else ROOT/uuid.uuid4().hex; folder.mkdir(parents=True,exist_ok=True)
    voices=[]
    for i,(_,line) in enumerate(shots):
        voice=folder/f'voice{i}.wav' if line else None
        if voice: make_voice(line,voice)
        voices.append(voice)
    clips=[]; captions=[]; offset=0
    for i,(prompt,line) in enumerate(shots):
        notify(f'Cena {i+1}/{len(shots)}')
        raw=folder/f'raw{i}.mp4'; final=folder/f'clip{i}.mp4'; voice=voices[i]
        if live: client.submit(payload(prompt,fmt,image),raw,notify)
        else:
            frame=folder/f'frame{i}.png'; card_frame(frame,prompt,fmt,i+1,image)
            run('-loop','1','-i',frame,'-t','5','-r','24','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',raw)
        rawdur=duration(raw); length=max(rawdur,duration(voice) if voice else 0)
        vf=f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration={max(0,length-rawdur)+0.05:.3f}'
        audio=['-i',voice] if voice else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        run('-i',raw,*audio,'-map','0:v:0','-map','1:a:0','-vf',vf,'-af','apad','-t',f'{length:.3f}','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2',final)
        actual=duration(final); clips.append(final)
        if line: captions.append(f'{len(captions)+1}\n{stamp(offset)} --> {stamp(offset+min(actual,duration(voice)))}\n{line}\n')
        offset+=actual
    (folder/'concat.txt').write_text('\n'.join(f"file '{p.name}'" for p in clips),encoding='utf-8'); joined=folder/'joined.mp4'
    run('-f','concat','-safe','1','-i','concat.txt','-c','copy','joined.mp4',cwd=folder)
    out=folder/'video.mp4'; srt=folder/'legendas.srt'
    if captions:
        srt.write_text('\n'.join(captions),encoding='utf-8'); run('-i','joined.mp4','-vf',"subtitles=legendas.srt:force_style='FontName=DejaVu Sans,FontSize=16,Outline=2,MarginV=24'",'-c:v','libx264','-preset','fast','-c:a','copy','-movflags','+faststart','video.mp4',cwd=folder)
    else: joined.rename(out)
    (folder/'projeto.json').write_text(json.dumps({'modo':'wan2.2' if live else 'demonstracao','formato':fmt,'cenas':shots,'duracao':duration(out)},ensure_ascii=False,indent=2),encoding='utf-8')
    return str(out),str(srt) if captions else None,str(folder/'projeto.json')
