import os
import gradio as gr
from engine import ROOT, FORMATS
from jobs import Jobs
JOBS=Jobs(ROOT)

def refresh(jid=None):
    items=JOBS.list(); choices=[(f"{d['id'][:8]} | {d['state']} | {d['scenes'].splitlines()[0][:45]}",d['id']) for d in items]
    ids=[x[1] for x in choices]; jid=jid if jid in ids else (ids[0] if ids else None)
    sel=gr.update(choices=choices,value=jid)
    if not jid: return sel,'Nenhum projeto.',None,None,None
    d=JOBS.read(jid); p=JOBS.path(jid); msg=f"{d['state'].upper()} — {d['message']} | IA: US$ {d['estimate_usd']} estimados"
    if d['state']=='done': return sel,msg,str(p/'video.mp4'),str(p/'legendas.srt') if (p/'legendas.srt').exists() else None,str(p/'projeto.json')
    return sel,msg,None,None,None

def generate(s,n,f,i,m,c):
    try: return refresh(JOBS.create(s,n,f,i,m=='Wan 2.2 (pago)',c))
    except Exception as e: raise gr.Error(str(e)) from None

def resume(j):
    try: JOBS.resume(j); return refresh(j)
    except Exception as e: raise gr.Error(str(e)) from None

def estimate(s,m):
    n=len([x for x in s.splitlines() if x.strip()]); return f'**Estimativa IA: US$ {n*0.10:.2f}** ({n} cenas de 5 segundos).' if m=='Wan 2.2 (pago)' else 'Demonstração local: US$ 0,00.'

def tick(j,previous):
    if not j:
        return (*refresh(None),'')
    d=JOBS.read(j); state=j+':'+d['state']
    result=refresh(j)
    if state==previous and d['state']=='done': result=(*result[:2],gr.skip(),gr.skip(),gr.skip())
    return (*result,state)

with gr.Blocks(title='WAN Studio 1.1') as demo:
    gr.Markdown('# WAN STUDIO · 1.1\nProdução de vídeos | Fila automática | Histórico de projetos')
    gr.Markdown('**Motor remoto:** '+('credenciais presentes (não verificadas)' if os.getenv('DASHSCOPE_API_KEY') and os.getenv('WAN_WORKSPACE') else 'aguardando configuração do administrador'))
    with gr.Tab('Criar vídeo'):
        mode=gr.Radio(['Demonstração (gratuita)','Wan 2.2 (pago)'],value='Demonstração (gratuita)',label='Motor')
        fmt=gr.Radio(list(FORMATS),value=next(iter(FORMATS)),label='Formato final')
        scenes=gr.Textbox(label='Cenas — uma por linha',lines=4,value='Cinematic close-up of a black espresso machine in a modern kitchen, espresso streams into a glass cup, delicate rising steam, golden morning light, slow camera push-in, photorealistic premium commercial.')
        image=gr.Image(type='filepath',label='Imagem inicial (opcional)')
        narration=gr.Textbox(label='Narração — uma frase por cena (opcional)',lines=3,value='Transforme seu café em um momento especial.')
        cost=gr.Markdown('Demonstração local: US$ 0,00.')
        consent=gr.Checkbox(label='Autorizo envio ao provedor e cobrança estimada no modo Wan.',value=False)
        btn=gr.Button('Produzir vídeo',variant='primary')
        projects=gr.Dropdown(label='Projetos salvos',choices=[],interactive=True)
        status=gr.Textbox(label='Andamento',interactive=False)
        retry=gr.Button('Retomar projeto interrompido')
        video=gr.Video(label='Vídeo final',interactive=False); srt=gr.File(label='Legendas'); metadata=gr.File(label='Metadados')
        outputs=[projects,status,video,srt,metadata]; seen=gr.State('')
        scenes.change(estimate,[scenes,mode],cost,api_name=False); mode.change(estimate,[scenes,mode],cost,api_name=False)
        btn.click(generate,[scenes,narration,fmt,image,mode,consent],outputs,api_name=False,concurrency_limit=1)
        projects.input(refresh,projects,outputs,api_name=False)
        retry.click(resume,projects,outputs,api_name=False)
        timer=gr.Timer(4); timer.tick(tick,[projects,seen],[*outputs,seen],api_name=False,queue=False)
        demo.load(lambda:refresh(None),None,outputs,api_name=False)
    with gr.Tab('Comercial'):
        p=gr.Textbox(label='Produto'); b=gr.Textbox(label='Benefício comprovado'); c=gr.Textbox(label='Chamada para ação',value='Confira o produto no link.')
        def template(p,b,c):
            if not all(x.strip() for x in [p,b,c]): raise gr.Error('Preencha os campos.')
            return f'Close-up de {p[:80]}, iluminação premium.\nDemonstração realista de {p[:80]}, destacando {b[:80]}.\nPlano final do produto, fundo neutro.',f'Conheça {p[:80]}.\n{b[:80]}.\n{c[:80]} Link de afiliado.'
        gr.Button('Preparar roteiro').click(template,[p,b,c],[scenes,narration],api_name=False)
        gr.Markdown('Revise o roteiro na aba Criar vídeo antes de autorizar.')

def launch():
    user=os.getenv('STUDIO_USER'); pw=os.getenv('STUDIO_PASSWORD'); host=os.getenv('HOST','127.0.0.1')
    if host!='127.0.0.1' and (not user or not pw or pw=='troque-por-uma-senha-forte'): raise RuntimeError('Configure usuário e senha forte antes de publicar.')
    JOBS.start(); demo.queue(max_size=8).launch(server_name=host,server_port=int(os.getenv('PORT','7860')),auth=(user,pw) if user and pw else None,show_error=False)
if __name__=='__main__': launch()
