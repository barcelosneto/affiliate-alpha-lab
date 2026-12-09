# Changelog — Affiliate Alpha Lab

Formato inspirado em Keep a Changelog. Datas em 2026-12-09 (ambiente local).

## [0.6.1] — 2026-12-09 — Partner Tag Amazon nos links de afiliado

### Adicionado
- Configuração local do Partner Tag da Amazon (arquivo `affiliate_config.json`, fora do Git) com campo na tela Conexões; produtos Amazon da listagem/detalhe passam a gerar automaticamente o link de afiliado com `?tag=<sua-tag>` (incl. cadastro manual de produto Amazon). Doc oficial da Creators API reconferida: tag sozinha monta links, mas preço automático exige credenciais (Credential ID/Secret/Version de conta Associates aceita com vendas qualificadas) — nunca pedidas no chat nem versionadas.
- Total de testes atualizado: **87 aprovados** na venv (root 75 + WAN 12).

## [0.6.0] — 2026-12-09 — Web local (ambiente web, Dashboard + Radar)

### Adicionado
- `web_app/` (stdlib `http.server`, bind 127.0.0.1): servidor + API JSON (`/api/dashboard`, `/api/products`, busca/importações, premissas/ranking/briefing da Intelligence, `/api/shutdown`) e frontend responsivo em pt-BR (menu lateral com os seis módulos, cartões/gráfico do dashboard, Radar completo com imagens/filtros/histórico/exportação/envio ao Intelligence, Intelligence funcional). Cada requisição usa sessão própria do serviço sobre o mesmo SQLite.
- Backend: campo `sold_quantity` mapeado das fontes; busca oficial por termo no Mercado Livre (token opcional via env); fetch JSON com contexto truststore quando disponível.
- Atalho da Área de Trabalho passou a abrir a web (`pythonw web_app/server.py` + navegador automático; botão Encerrar servidor na interface). A GUI Tk da V0.5 permanece no repositório como legado preservado.
- 5 testes de integração HTTP novos (+1 de mapeamento de imagem das fontes); total 83 testes aprovados na venv. Verificado no navegador real: dashboard e Radar com os 5 produtos reais importados (imagens/preços visíveis, 5/5 miniaturas e detalhe carregados).

## [0.5.1] — 2026-12-09 — Affiliate Intelligence na GUI

### Adicionado
- Página **Affiliate Intelligence** funcional na interface existente: formulário de premissas do operador (views, CTR, CVR, aprovação, custo de produção) persistido em `premissas.json` (validação pelo carregador oficial, chaves por produto preservadas), tabela de ranking econômico (comissão/venda, lucro esperado e sob estresse, elegibilidade, audiovisual) com filtros (somente elegíveis, incluir demonstrativos, busca), painel **Top 5**, detalhes/motivos do produto selecionado, geração de **briefing comercial** em Markdown e salvamento da seleção Top 5 para o Intelligence.
- Testes: premissas+ranking elegível, briefing do serviço e smoke da página tocando os widgets (total do projeto: 77 aprovados na venv).

## [0.5.0] — 2026-12-09 — Desktop (GUI) + Affiliate Radar completo

### Adicionado
- `desktop_app/` (Tkinter/stdlib, venv existente): janela operacional em pt-BR com menu lateral (Painel geral + seis módulos), dashboard com indicadores reais separados de demonstrações e gráfico por fonte, e o **Affiliate Radar completo** ligado às funções reais: seleção de marketplaces, busca textual e por ID do Mercado Livre, cadastro manual, importação JSON (fontes) e CSV (núcleo), filtros por categoria/preço/demanda/comissão/proveniência, histórico comercial com evolução, tela de conexões (status sem valores), exportação CSV/JSON e envio ao Intelligence (seleção + prévia Top 5). Demais módulos no menu como páginas informativas com contadores reais.
- Atalho **Affiliate Alpha Lab** na Área de Trabalho (`.venv\Scripts\pythonw.exe` + `desktop_app/main.py`, sem terminal); `truststore` instalado na venv do projeto para o fetch HTTPS da GUI usar a loja do Windows.
- 7 testes novos do serviço do Radar + smoke de construção da janela; total 73 testes aprovados (66 anteriores preservados).

### Notas
- Nenhum dado fictício é apresentado como resultado real: dashboard e Radar rotulam proveniência e mantêm contadores separados.
- Snapshot pré-Desktop em `../affiliate_alpha_lab_v0_4_4_agnes_attempt/`. O ciclo autorizado da Agnes concluiu em segundo plano: 5/5 tentativas com HTTP 503 `video_queue_full` (esperas de 60/120/300/600 s, total 1.093,97 s), sem arquivo e sem custo — condição transitória do provedor, detalhes em `HOMOLOGATION_AI_VIDEO.md`.

## [0.4.4] — 2026-12-09 — Nova tentativa Agnes autorizada: HTTP 503 video_queue_full

- Pré-verificação completa do `POST /v1/videos` (payload validado campo a campo; `video_id` é o identificador de polling, `id`/`task_id` identificam a tarefa; nenhuma tarefa anterior recuperável pela API; elegibilidade e bloqueio de fallback pago reconfirmados) e captura integral da resposta preparada no servidor/gateway (corpo sanitizado, três IDs + `create_response`, auditoria de erro).
- Com autorização explícita, **uma** tentativa (Flash 5 s 720P 9:16) retornou **HTTP 503 `video_queue_full`** em 2,17 s — mensagem original e request-id registrados no relatório de homologação; nenhum arquivo, nenhum custo neste caminho, nenhuma retentativa automática. Total de testes mantido em 66 aprovados na venv.

## [0.4.3] — 2026-12-09 — Tentativa única Agnes: resultado e correção de mapeamento

### Resultado (sem nova geração)
- Após confirmação pessoal do usuário no helper (marcador temporal válido até 2027-01-08; nova chave no Credential Manager) e diagnóstico elegível via sonda MCP, a única tentativa autorizada (Flash, 5 s, 720P, 9:16, cafeteira preta) retornou `blocked/sem job_id` em 1,92 s, sem arquivo e sem custo neste caminho. Auditoria sem entrada `pending` e listagem `GET /v1/videos` inexistente (404): não houve `video_id` recuperável; a causa exata (erro HTTP descartado pelo código antigo vs. resposta sem `video_id`) não pode ser distinguida retroativamente — registrado sem invenção em `HOMOLOGATION_AI_VIDEO.md`.

### Corrigido (sem repetir a geração)
- Servidor MCP: criação Agnes aceita `video_id|id|task_id`, erros HTTP viram retorno auditado com código/detalhe sanitizado (sem `raise_for_status` opaco). Gateway projeta o detalhe. Teste novo do caminho de erro; total 66 testes aprovados na venv.
- Próximo passo depende de nova autorização explícita para uma tentativa, ou do `video_id` de uma eventual tarefa no console para apenas concluir polling/download da mesma tarefa.

## [0.4.2] — 2026-12-09 — Agnes: TLS truststore, validade temporal e auditoria

Foco exclusivo na Agnes (NVIDIA suspensa). Servidor MCP preservado em `backups/mcp-server-v0.4.1/` antes das mudanças; venv dedicada do servidor com `truststore` 0.10.5.

### Adicionado / alterado
- Contexto SSL explícito no servidor MCP (`truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` passado como `verify=` a todos os clientes HTTPX; validação preservada, sem `verify=False`): `CERTIFICATE_VERIFY_FAILED` resolvido usando a loja de certificados do Windows. Nova ferramenta somente-leitura `list_agnes_models` valida o `GET /v1/models` autenticado pelo próprio processo MCP (HTTP 200, modelo-alvo presente).
- Validade temporal do marcador de custo-zero (`yes|<expiração>`, TTL padrão 30 dias no helper de credenciais; legado sem data = expirado) e bloqueio de fallback pago (`safe_to_generate` exige marcador válido **e** trial publicado zero; campo `paid_fallback_blocked`).
- Auditoria por geração em `outputs/audit_generation.jsonl` no plugin (bloqueado/pendente/concluído/download; só hash curto do prompt, sem segredos).
- Projeto: `MediaGateway.list_agnes_models`, sonda MCP preferencial no `diagnose` (transporte `mcp_server_httpx_truststore`) com campos temporais; +3 testes (total 65 aprovados na venv). Veredito inalterado: geração segue bloqueada até a confirmação humana da elegibilidade da conta Agnes.

## [0.4.1] — 2026-12-09 — Homologação de vídeo por IA (Agnes/NVIDIA)

Foco exclusivo em homologar a geração (V0.4 preservada em snapshot irmão). Relatório completo em `HOMOLOGATION_AI_VIDEO.md`.

### Adicionado
- `media_homologation.py`: verificação automatizada de elegibilidade gratuita sem remover/contornar a trava — `diagnose` (status MCP + sonda oficial somente-leitura `GET /v1/models` da Agnes via curl/schannel, sem vazar a chave, + alcance da rota NVIDIA), `attempt` (só gera com `safe_to_generate` do servidor; valida o MP4 com ffprobe) e razões codificadas por provedor. 8 testes novos; total do projeto 62 testes aprovados na venv.
- `MediaGateway.generate_video` aceita `num_frames` (NVIDIA 5 s @24 fps = 121 quadros).

### Resultado da homologação
- **Nenhum vídeo gerado e nenhum custo incorrido.** Causa-raiz exata de `safe_to_generate=false`: o servidor MCP só libera com o marcador humano de custo-zero (Credential Manager ou env), ausente nos dois provedores — as chaves existem no ambiente do processo e a da Agnes autentica (HTTP 200 em `/v1/models`, modelo presente), mas elegibilidade de conta não é verificável pelas APIs oficiais (Agnes: console/fatura, trial só para chave Free/Default; NVIDIA: API reference só lista o POST de geração). Chamada direta à ferramenta MCP e `attempt` nos dois provedores retornaram `blocked` sem arquivo.
- Impedimentos humanos precisos e licença documentados no relatório (confirmar painel → `configure_credentials.py` com `CONFIRM ZERO COST`; revisar Trial Terms/OpenMDW na NVIDIA e direitos de Output/divulgação de IA na Agnes; corrigir confiança TLS do Python nesta máquina para o caminho httpx do servidor).

## [0.4.0] — 2026-12-09 — Commercial Content Factory

Objetivo: transformar um produto real em campanha comercial completa, pronta para divulgação, sem inventar informações e sem contornar a trava financeira/licenciamento dos provedores de IA. Snapshot da V0.3 preservado em `../affiliate_alpha_lab_v0_3_commercial_intelligence/` (manifesto SHA-256). Novo módulo `content_factory.py` + 15 testes; total do projeto: 54 testes aprovados na venv dedicada.

### Adicionado
- Cadastro de produto real por URL (`register-url`: lê só título/meta tags, nunca extrai preço) e importação manual JSON (`import-manual`, modelo demo em `examples/manual_product_demo.json`), com normalização para centavos/percentuais.
- Validação comercial em relatório por campo: nome, link de afiliado HTTPS, preço BRL, comissão, benefício e evidência são bloqueantes; avaliação/mídia/demanda/URL/freshness (>7 dias) são avisos. Produto demonstrativo nunca fica `ready`.
- Três abordagens distintas geradas só a partir de campos verificados (problema→solução, detalhe→prova, chamada direta), com prova textual apenas quando o dado existe; roteiros de 15/30/60 s (3/5/6 cenas) com divulgação em todas.
- Gateway MCP efetivo (`MediaGateway` + cliente stdio JSON-RPC próprio, sem nova dependência): fala com o servidor Affiliate Media Studio existente (Agnes Image/Video e NVIDIA Cosmos), mas **só chama `generate_*` com custo-zero confirmado**; caso contrário retorna `blocked` sem gerar e o editor local assume. Licença registrada por ativo (NVIDIA trial exige autorização; Agnes exige verificação de termos). `media-status` expõe disponibilidade/custos sem valores de credenciais.
- Editor local gratuito: narração eSpeak (blocos por frase + `atempo` limitado para respeitar a duração-alvo), transições fade entre cenas, legendas queimadas (.srt preservado), endcard de CTA e entrega 9:16 via primitivas do WAN Studio.
- Página comercial responsiva com divulgação, fatos apenas quando presentes, frescor do preço e link rastreado (`alpha_campaign=<id>` preservando query existente).
- Identificação individual por campanha (`camp-<data>-<fonte>-<id>-<hash>`) integrada ao Analytics existente: comandos de evento view/clique/comissão/custo com IDs únicos no manifesto de tracking.
- Exportação por canal (YouTube Shorts, Instagram Reels, TikTok, Facebook): vídeo mestre 9:16, `copy.txt` com divulgação/link rastreado/hashtags derivadas só do texto verificado e `specs.txt` com duração real medida.

### Notas
- Interoperabilidade real verificada: `media-status` respondeu pelo servidor real (6 ferramentas; chaves presentes no ambiente, custo-zero **não** confirmado → `safe_to_generate=false`). Campanha demonstrativa completa executada em pasta temporária: IA bloqueada registrada, editor local gerou MP4 720×1280 (alvo 15 s → 18,667 s reais com endcard, valor medido no manifesto), página e 4 exports; `ready=false` apenas por ser produto demonstrativo.
- O caminho de geração liberado (com cópia/download do arquivo) foi exercitado com cliente fake nos testes; nenhum ativo de IA foi gerado nesta versão.

## [0.3.0] — 2026-12-09 — Commercial Intelligence

Objetivo: encontrar produtos reais (físicos e digitais) com potencial de comissão, sem inventar dados. Módulo novo `commercial_intelligence.py` (stdlib; sem scraping e sem chamadas pagas) + 18 testes.

### Adicionado
- Adaptadores para Amazon, Mercado Livre, Shopee, Hotmart e Kiwify que normalizam payloads de APIs/exportações oficiais: preço (+moeda), comissão fixa/percentual quando a fonte informa, avaliação, nº de avaliações, disponibilidade, demanda sinalizada, URLs/mídia e tipo físico/digital. Campo ausente vira `None` — nunca valor presumido; itens inválidos são pulados com erro registrado.
- Proveniência rigorosa: `data_kind` `real` vs `demo` (fixtures em `examples/commercial_demo/`, uma por fonte, marcadas como fictícias); premissas de conversão/custo do operador são estimativas separadas e rotuladas, nunca dados da fonte. Coleta registra fonte, `collected_at` (UTC com fuso) e `observed_at` da fonte quando presente, além do payload bruto.
- Ranking econômico (líquido esperado e sob estresse de receita -50% apenas com comissão + premissas completas; sem isso, `None` com motivos), índice heurístico transparente de apelo audiovisual (componentes e confiança), mecanismo Top 5 (exclui demonstrações havendo candidatos reais; sinaliza `demo_only`), briefing comercial em Markdown por produto (fato/estimativa/lacuna/próximos passos) e exportação CSV compatível com o Radar existente (pula o que não tiver comissão/benefício/demanda/link autorizado, com motivo).
- Banco histórico append-only em SQLite (`commercial.sqlite`): snapshots imutáveis, últimos por produto, histórico e evolução (variações de preço/comissão/avaliação e transições de disponibilidade).
- CLI `commercial_intelligence.py`: `sources`, `import`, `fetch mercadolivre <item_id>`, `rank`, `top5`, `briefing`, `history`, `export-products`.

### Ambiente
- Venv dedicada do projeto em `.venv/` (Python 3.14.7; dependências do WAN instaladas nela com `pip check` limpo), para não conflitar com outros sistemas. Impacto do rebaixamento global de `huggingface-hub` (2.2.0 → 1.33.0) verificado: `pip check` limpo e dependentes globais (`faster-whisper`, `tokenizers`, Gradio) importando normalmente; sem transformers/diffusers globais. O interpretador canônico do projeto passa a ser `.venv\Scripts\python.exe`.

### Notas / pendências
- Fetch ao vivo: disponível apenas para item do Mercado Livre (endpoint oficial); tentativa nesta máquina resultou em `URLError` (rede/endpoint inacessível) — caminho exercitado por mock nos testes. Amazon/Shopee/Hotmart/Kiwify exigem credenciais autorizadas do usuário (ver `sources`; apenas nomes de variáveis são expostos). APIs de catálogo normalmente não expõem comissão: ela permanece `None` até vir de uma exportação/painel autorizado — comportamento intencional.
- Trava financeira dos provedores de IA (MCP/WAN live) preservada e intocada; nada de geração paga foi chamado.

## [0.2.0] — 2026-12-09 — Foundation & Integration

Consolidação da implementação recuperada da V0.1 com auditoria e integração no Windows/OpenCode. Snapshot preservado em `../affiliate_alpha_lab_v0_2_foundation_integration/` (irmão desta pasta, com manifesto SHA-256).

### Adicionado
- Comando `doctor` em `affiliate.py` (ambiente: Python, ffmpeg/ffprobe, eSpeak, fonte DejaVu, Pillow/requests/gradio, UTF-8 de saída) com 3 testes (`TestAmbiente`).
- Integração do MCP Affiliate Media Studio via `opencode.json` de projeto (gerado por `opencode mcp add`); servidor existente em `~/.codex/plugins/affiliate-media-studio/` apenas referenciado, sem alterar configs do Codex/Antigravity/globais e sem credenciais no arquivo.
- Dependências gratuitas do WAN Studio instaladas com autorização do usuário: gradio 6.5.1 via pip e eSpeak NG 1.52.0 por usuário.

### Corrigido
- Compatibilidade UTF-8 no Windows: `encoding='utf-8'` explícito em todas as leituras/escritas de texto; stdout/stderr UTF-8 na CLI (saída 2, sem traceback); fonte DejaVu Linux/Windows com fallback; `make_voice` resolve `espeak-ng` e deriva `ESPEAK_DATA_PATH`.
- Núcleo passou de 5/6 para 9/9 sem `PYTHONUTF8=1`; WAN Studio de 9 ok/1 falha/2 erros para 12/12 no Windows.

### Notas
- `opencode mcp list` retorna vazio na 2.5.0 mesmo com a config válida (interpretada por `debug config`); handshake stdio e carregamento na sessão do projeto foram validados. A geração por MCP segue bloqueada: custo zero não confirmado nos provedores (`safe_to_generate=false`).
- A instalação do gradio rebaixou `huggingface-hub` global para 1.33.0 (ver `AI_EXECUTION_REPORT.md`); a V0.3 passa a usar venv dedicada do projeto.

## [0.1.0] — pacote inicial recuperado

### Adicionado
- Seis módulos em fluxo CLI com SQLite: Radar (importação CSV com evidência/data), Intelligence (projeção e filtro econômico de estresse), WAN Studio (demonstração local com narração/legendas; geração real paga preservada e não exercitada), Pages (HTML com divulgação), Distribution (manifesto de 4 canais, postagem manual) e Analytics (comissões/estornos/custos em centavos, ROI).
- 6 testes do núcleo e 12 do WAN Studio (evidência Linux original em `TEST_RESULTS.txt`/`wan_studio/test_results.txt`).
- Pilotos sintéticos `campaigns/piloto-compressor` (com `video_demo/video.mp4` demonstrativo) e `campaigns/piloto-curso`; dados fictícios, sem venda real, sem publicação e sem commit GitHub neste pacote.
