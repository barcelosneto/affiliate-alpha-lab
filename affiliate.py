"""Affiliate Alpha Lab — offline commercial pilot. Python stdlib only."""
import argparse, csv, json, math, os, re, shutil, sqlite3, hashlib, sys
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime, timezone
from html import escape
from decimal import Decimal, ROUND_HALF_UP

DB = '''CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS campaigns(id TEXT PRIMARY KEY, product TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, campaign TEXT NOT NULL REFERENCES campaigns(id), kind TEXT NOT NULL, amount INTEGER NOT NULL, ts TEXT NOT NULL);'''
KINDS={'view','click','approved_commission','reversal','cost'}
def money(v):
    x=Decimal(str(v));
    if not x.is_finite() or x<0: raise ValueError('Valor monetário inválido')
    return int((x*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def frac(v):
    x=float(v)
    if not math.isfinite(x) or not 0<=x<=1: raise ValueError('Taxa deve estar entre 0 e 1')
    return x
def ident(s):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',s): raise ValueError('ID inválido')
    return s
def valid_url(s):
    u=urlsplit(s)
    if u.scheme!='https' or not u.hostname or u.username or u.password or any(c.isspace() for c in s): raise ValueError('URL HTTPS inválida')
    return s
def connect(path):
    c=sqlite3.connect(path); c.execute('PRAGMA foreign_keys=ON'); c.executescript(DB); return c
def dump(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def load_products(c,path):
    rows=[]
    with open(path,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            p={k:r[k].strip() for k in ('id','name','platform','source','observed_at','benefit','affiliate_url','mode')}
            ident(p['id']);
            if p['mode'] not in ('demo','real'): raise ValueError('mode: demo ou real')
            if not all(p[k] for k in ('name','platform','source','benefit')): raise ValueError('Dados essenciais faltando')
            t=datetime.fromisoformat(p['observed_at']);
            if t.tzinfo is None or t>datetime.now(timezone.utc): raise ValueError('Data com fuso obrigatório e não futura')
            p['affiliate_url']=valid_url(p['affiliate_url']) if p['mode']=='real' else ''
            p['commission_cents']=money(r['commission_brl']); p['cost_cents']=money(r['campaign_cost_brl']); p['ctr']=frac(r['ctr']); p['cvr']=frac(r['cvr']); p['approval']=frac(r['approval']); p['views']=int(r['expected_views']); p['demand']=int(r['demand_signal'])
            if p['views']<=0 or p['demand']<0: raise ValueError('Projeções inválidas')
            rows.append(p)
    if len({p['id'] for p in rows})!=len(rows): raise ValueError('IDs duplicados')
    with c: c.executemany('INSERT INTO products VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',[(p['id'],json.dumps(p)) for p in rows])
    return len(rows)
def evaluate(p):
    clicks=p['views']*p['ctr']; sales=clicks*p['cvr']*p['approval']; revenue=sales*p['commission_cents']; cost=p['cost_cents']; stress=revenue*.5-cost
    age=(datetime.now(timezone.utc)-datetime.fromisoformat(p['observed_at'])).total_seconds()/86400
    return dict(id=p['id'],name=p['name'],mode=p['mode'],expected_clicks=round(clicks,2),expected_approved_sales=round(sales,3),expected_net_brl=round((revenue-cost)/100,2),stress_net_brl=round(stress/100,2),breakeven_cvr=(cost/(clicks*p['approval']*p['commission_cents']) if clicks*p['approval']*p['commission_cents'] else None),demand_signal=p['demand'],fresh=age<=7,eligible=age<=7 and p['demand']>0 and stress>0)
def rank(c):
    return sorted([evaluate(json.loads(d)) for d, in c.execute('SELECT data FROM products')],key=lambda r:(r['eligible'],r['stress_net_brl'],r['demand_signal']),reverse=True)
def product(c,id):
    r=c.execute('SELECT data FROM products WHERE id=?',(id,)).fetchone()
    if not r: raise ValueError('Produto não encontrado')
    return json.loads(r[0])
def campaign(c,pid,cid,out):
    ident(cid); p=product(c,pid); e=evaluate(p)
    if not e['eligible']: raise ValueError('Produto não passa no filtro econômico e de atualização')
    if c.execute('SELECT 1 FROM campaigns WHERE id=?',(cid,)).fetchone(): raise ValueError('Campanha já existe')
    d=Path(out)/cid; d.mkdir(parents=True,exist_ok=False)
    name,benefit=p['name'],p['benefit']; disclosure='Publicidade • link de afiliado. Posso receber comissão.'
    # No invented price, guarantee, testimonial, or performance claim.
    scenes=[f'Product reference: {name[:100]}. Neutral studio close-up, preserve actual product appearance.',f'Show only verified feature: {benefit[:120]}. Use authorized reference imagery.',f'Product hero shot: {name[:100]}. Clean background. No invented branding or specs.']
    narration=[f'Conheça {name[:80]}.',benefit[:130],'Confira os detalhes no link indicado. Link de afiliado.']
    meta={'id':cid,'product':p,'projection':e,'disclosure':disclosure,'scenes':scenes,'narration':narration,'status':'draft_review_required'}
    dump(d/'campaign.json',meta); dump(d/'wan_input.json',{'scenes':'\n'.join(scenes),'narration':'\n'.join(narration),'format':'9:16 (Reels / Shorts)','live':False})
    (d/'post.txt').write_text(f'{disclosure}\n{name}\n{benefit}\nConfira os detalhes no link indicado.\n',encoding='utf-8')
    dump(d/'carousel.json',[{'slide':1,'text':name},{'slide':2,'text':benefit},{'slide':3,'text':'Confira detalhes e condições na loja. '+disclosure}])
    link=f'<a rel="sponsored nofollow noopener" href="{escape(p["affiliate_url"],quote=True)}">Ver detalhes na loja</a>' if p['mode']=='real' else '<p>DEMONSTRAÇÃO — sem link comercial ativo.</p>'
    (d/'index.html').write_text(f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(name)}</title><style>body{{font:18px system-ui;background:#f3f5f8;color:#172638;margin:0}}main{{max-width:640px;margin:8vh auto;padding:32px;background:white;border-radius:18px}}a{{display:inline-block;background:#172638;color:white;padding:15px 22px;border-radius:8px}}small{{color:#596777}}</style><main><small>{escape(disclosure)}</small><h1>{escape(name)}</h1><p>{escape(benefit)}</p>{link}<p><small>Consulte preço, disponibilidade e condições na loja.</small></p></main></html>''',encoding='utf-8')
    dump(d/'distribution.json',[{'channel':ch,'format':'9:16','status':'manual_review_required','campaign_id':cid,'caption_file':'post.txt','destination':'index.html'} for ch in ('Instagram Reels','YouTube Shorts','TikTok','Facebook Reels')])
    with c: c.execute('INSERT INTO campaigns VALUES (?,?,?)',(cid,pid,json.dumps(meta)))
    return str(d)
def event(c,eid,cid,kind,value=0):
    ident(eid); ident(cid)
    if kind not in KINDS: raise ValueError('Evento inválido')
    a=money(value)
    if (kind in ('view','click') and a) or (kind not in ('view','click') and not a): raise ValueError('Valor incompatível com evento')
    with c:
        old=c.execute('SELECT campaign,kind,amount FROM events WHERE id=?',(eid,)).fetchone()
        if old:
            if old!=(cid,kind,a): raise ValueError('Conflito de ID de evento')
            return False
        c.execute('INSERT INTO events VALUES (?,?,?,?,?)',(eid,cid,kind,a,datetime.now(timezone.utc).isoformat()))
    return True
def analytics(c):
    result=[]
    for cid,d in c.execute('SELECT id,data FROM campaigns'):
        sums={k:(n,a) for k,n,a in c.execute('SELECT kind,count(*),sum(amount) FROM events WHERE campaign=? GROUP BY kind',(cid,))}; get=lambda k:sums.get(k,(0,0)); views=get('view')[0]; clicks=get('click')[0]; approved=get('approved_commission')[1]; reversed_=get('reversal')[1]; costs=get('cost')[1]; net=approved-reversed_-costs
        result.append({'campaign':cid,'mode':json.loads(d)['product']['mode'],'views':views,'clicks':clicks,'ctr':clicks/views if views else None,'approved_commission_brl':approved/100,'reversals_brl':reversed_/100,'cost_brl':costs/100,'net_brl':net/100,'roi':net/costs if costs else None,'decision':'review_data' if not clicks or clicks>views or reversed_>approved else 'continue_test' if net>0 else 'review_or_pause'})
    return result
def ambiente():
    fontes=[Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'DejaVuSans.ttf']
    def tem_modulo(n):
        try: __import__(n); return True
        except Exception: return False
    return {'python':sys.version.split()[0],'ffmpeg':shutil.which('ffmpeg') is not None,'ffprobe':shutil.which('ffprobe') is not None,'espeak_ou_espeak_ng':shutil.which('espeak') is not None or shutil.which('espeak-ng') is not None,'fonte_dejavu':any(p.exists() for p in fontes),'Pillow':tem_modulo('PIL'),'requests':tem_modulo('requests'),'gradio':tem_modulo('gradio'),'utf8_stdout':(sys.stdout.encoding or '').lower().replace('-','')=='utf8'}
def main():
    for fluxo in (sys.stdout,sys.stderr):
        try: fluxo.reconfigure(encoding='utf-8')
        except Exception: pass
    a=argparse.ArgumentParser(); a.add_argument('--db',default='affiliate.sqlite'); sub=a.add_subparsers(dest='cmd',required=True)
    b=sub.add_parser('import'); b.add_argument('csv'); sub.add_parser('rank'); b=sub.add_parser('campaign'); b.add_argument('product'); b.add_argument('id'); b.add_argument('--out',default='campaigns'); b=sub.add_parser('event'); b.add_argument('id'); b.add_argument('campaign'); b.add_argument('kind',choices=sorted(KINDS)); b.add_argument('value',nargs='?',default='0'); sub.add_parser('analytics'); sub.add_parser('doctor')
    b=sub.add_parser('render-demo'); b.add_argument('campaign_dir')
    args=a.parse_args(); c=connect(args.db)
    try:
        if args.cmd=='import': r=load_products(c,args.csv)
        elif args.cmd=='rank': r=rank(c)
        elif args.cmd=='campaign': r=campaign(c,args.product,args.id,args.out)
        elif args.cmd=='event': r=event(c,args.id,args.campaign,args.kind,args.value)
        elif args.cmd=='analytics': r=analytics(c)
        elif args.cmd=='doctor': r=ambiente()
        else:
            from wan_studio.engine import produce
            d=Path(args.campaign_dir).resolve(); w=json.loads((d/'wan_input.json').read_text(encoding='utf-8')); r=produce(w['scenes'],w['narration'],w['format'],live=False,folder=d/'video_demo')
    except (ValueError,FileNotFoundError,RuntimeError,OSError) as e:
        print(f'Erro: {e}',file=sys.stderr); return 2
    print(json.dumps(r,ensure_ascii=False,indent=2)); return 0
if __name__=='__main__': sys.exit(main())
