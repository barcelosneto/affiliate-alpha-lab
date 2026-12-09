---
title: WAN Studio 1.1
emoji: 🎬
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
---
# WAN Studio 1.1 — motor remoto e fila persistente

Aplicativo de usuário único. A API oficial Alibaba Model Studio executa a Wan 2.2; não precisa de GPU no servidor do aplicativo. A integração foi testada com respostas simuladas, não com credenciais reais. Nenhuma cobrança foi efetuada. Não há URL publicada neste pacote.

## Publicar

1. Crie uma conta no [Alibaba Model Studio](https://modelstudio.console.alibabacloud.com/), habilite os modelos e confirme preços e saldo. Crie uma chave no workspace da região Singapore (International). Documentação: https://www.alibabacloud.com/help/en/model-studio/get-api-key .
2. Use um servidor Docker com HTTPS, autenticação e volume persistente. Alternativamente, crie um Docker Space privado em https://huggingface.co/new-space (a hospedagem Docker pode exigir assinatura/pagamento). Envie os arquivos deste ZIP, **exceto** `.env` e credenciais. Configure secrets no painel do host: `DASHSCOPE_API_KEY`, `WAN_WORKSPACE` (ID do workspace), `STUDIO_USER`, `STUDIO_PASSWORD` (senha forte). O motor 1.1 está deliberadamente limitado a Singapore, por consistência de preço e disponibilidade; `WAN_REGION` da versão anterior não é usado pela fila nova. Opcional: `WAN_MAX_PROJECT_USD=0.30` (limite estimado por projeto, não por conta ou mês).
3. Use armazenamento persistente montado em `/app/outputs` (UID 1000, gravável). Em Spaces, o disco padrão é efêmero e não preserva a fila após reinicializações; configure armazenamento adequado antes de usar em produção. Execute uma única réplica. Não exponha o serviço por HTTP aberto.
4. Abra o endereço HTTPS do host no celular. Faça login. Escolha Wan 2.2 (pago), descreva a cena, envie foto opcional, confirme custo e toque em Produzir vídeo. A fila continua enquanto o servidor permanecer ativo, inclusive se o navegador fechar. O histórico permite reabrir o projeto. Baixe MP4 e SRT quando pronto.

## Executar em computador/servidor via Docker

```bash
cp .env.example .env
# Edite .env com os valores reais, sem compartilhar a chave.
docker compose up -d --build
```

A porta está vinculada ao localhost do host; para acesso remoto, configure proxy reverso HTTPS autenticado (ou VPN confiável). O volume `studio_data` conserva resultados e tarefas. Não use múltiplos processos/réplicas. Para acesso local de teste: http://127.0.0.1:7860.

## Testes de software sem custo

Linux com Python, FFmpeg (libx264/libass), eSpeak e fontes DejaVu:

```bash
pip install -r requirements.txt
python -m unittest -v test_engine test_jobs
python app.py
```

O modo demonstração cria storyboard estático, narração sintética e legendas; não é vídeo generativo. Testes automatizados incluem a montagem real de MP4 com uma resposta Wan simulada. A importação da interface foi testada, mas não houve validação em aparelho Android, deployment Docker ou inferência real.

## Custo e formato

Wan2.2 T2V Plus / I2V Plus, Singapore, 480p: US$ 0,02 por segundo, 5 segundos por cena = US$ 0,10 por cena conforme preços oficiais consultados. Não há promessa de cota gratuita. O valor é estimativa, não limite de cobrança do provedor; confirme preços atuais e configure controles de faturamento na Alibaba. A saída do editor é 720x1280, 1280x720 ou 720x720, 24 fps (redimensionamento; não é inferência 720p nativa). A narração usa eSpeak offline; o vídeo pode ficar mais longo se a fala exceder a cena. A foto de referência é adaptada ao formato por preenchimento preto e reutilizada por cena. A narração e legendas são opcionais. As descrições em inglês são preferíveis para os modelos documentados.

## Segurança e retomada

A fila grava o ID de cada tarefa antes de consultar a API. Se a conexão cair após envio de POST sem confirmação, a cena fica bloqueada para evitar reenvio potencialmente cobrado; consulte o console Alibaba manualmente. Se o ID foi recebido, retomar o projeto reutiliza o mesmo ID, sem novo POST. Os vídeos são baixados imediatamente de URLs HTTPS Alibaba e validados pelo FFprobe. URLs de resultado podem expirar em 24 horas; tarefas que falharam no provedor não são reenviadas automaticamente. A fila reinicia tarefas registradas como pendentes quando o servidor volta. Os arquivos ficam no host, não há limpeza automática; mantenha backups e espaço livre. Não use a mesma instância com usuários diferentes.

O recurso S2V da V1.0 permanece no código do motor, mas foi retirado da interface 1.1 até que sua cobrança, mídia e região separadas sejam verificadas. O roteiro comercial segue baseado em template. Não há publicação automática em redes sociais.

## Referências

- https://www.alibabacloud.com/help/en/model-studio/legacy-wan-text-to-video-api-reference
- https://www.alibabacloud.com/help/en/model-studio/legacy-image-to-video-api-reference
- https://www.alibabacloud.com/help/en/model-studio/wan2-2-t2v-plus
- https://www.alibabacloud.com/help/en/model-studio/wan2-2-i2v-plus
- https://huggingface.co/docs/hub/spaces-sdks-docker
