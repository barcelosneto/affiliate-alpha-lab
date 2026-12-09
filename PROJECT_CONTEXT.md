# Affiliate Alpha Lab — contexto consolidado

Objetivo: construir uma operação de afiliados que encontre oportunidades, produza conteúdo e acompanhe lucro, com prioridade à primeira venda comprovadamente lucrativa. A recuperação da conversa foi examinada integralmente; suas alegações sobre versões e testes anteriores são histórico, não uma validação independente do ambiente atual.

Os seis módulos são Radar (produtos), Intelligence (ranking econômico), WAN Studio (produção de vídeo), Pages (páginas), Distribution (preparação e distribuição) e Analytics (comissões, despesas, estornos e lucro). A conversa relata um pacote V0.1 com implementação inicial e seis testes, mas o ZIP original e as demonstrações mencionados não foram encontrados no workspace atual. Os resultados comerciais e campanhas relatados eram simulados; não há venda real comprovada neste workspace.

## Estado confirmado

- Python 3.14.7 instalado; OpenCode Desktop 2.5.0 instalado. Não reinstalar.
- Affiliate Media Studio registrado no Codex; possui seis ferramentas solicitadas. A configuração experimental do OpenCode usa `mcp.servers` com `codemode: false`, mas `mcp list` não reconheceu o servidor. Nenhum handshake efetivo confirmado no OpenCode.
- Nemotron 3.5 Lightning e Nemotron 3 Ultra responderam pela OpenRouter Responses em streaming com tool call e custo relatado US$ 0 em testes curtos anteriores. Eles não foram homologados como agentes de programação. Qwen solicitados estavam indisponíveis na última consulta.
- Nenhum vídeo generativo foi entregue ou homologado. A promoção Agnes depende da elegibilidade efetiva da conta. O serviço de avaliação da NVIDIA tem restrições de uso e não deve ser presumido autorizado para produção comercial.
- Configuração do Codex original preservada; perfil independente de OpenRouter criado anteriormente. As chaves NVIDIA, Agnes e uma chave OpenRouter apareceram em conversas: considerar comprometidas, revogar e substituir. Nunca registrar credenciais nos arquivos do projeto.

## Restrições

Não contratar serviços, não incorrer em custos, não contornar controles de segurança, não publicar ou enviar mensagens sem autorização e não classificar testes simulados como produção real. Não alterar Codex ou Antigravity. Verificar preço e elegibilidade no momento da geração.

## Atualização — auditoria OpenCode, 9 de dezembro de 2026

- Código Windows corrigido sem mudar comportamento: UTF-8 explícito em toda leitura/escrita de texto, stdout/stderr UTF-8 com erro limpo (saída 2) na CLI, fonte DejaVu com fallback Linux/Windows e resolução de `espeak-ng`/`ESPEAK_DATA_PATH`.
- Dependências gratuitas instaladas com autorização do usuário: gradio 6.5.1 via pip (rebaixou `huggingface-hub` para 1.33.0 no Python do usuário) e eSpeak NG 1.52.0 em `%LOCALAPPDATA%\Programs\eSpeak NG` (PATH do usuário; MSI silencioso exigia elevação). Testes no Windows: núcleo 9/9 e WAN 12/12, sem `PYTHONUTF8`. Novo comando `doctor` (ambiente) com testes.
- MCP Affiliate Media Studio localizado em `~/.codex/plugins/affiliate-media-studio/server.py` (venv própria) e integrado ao projeto via `opencode.json` gerado pelo `mcp add` do CLI — sem tocar configs do Codex/Antigravity/globais. `debug config` interpreta o arquivo; `mcp list` retorna vazio (bug/limitação do 2.5.0, reproduzido em pasta limpa). Handshake stdio direto validou as 6 ferramentas e a sessão movida para a pasta do lab carregou o servidor no OpenCode; chave presente no ambiente do processo nos dois provedores (só booleanos foram lidos), custo-zero não confirmado em ambos, geração bloqueada.
- Piloto local ponta a ponta no Windows (importar→ranquear→campanha→render MP4→eventos→analytics) executado em pasta temporária com dados fictícios: MP4 720×1280/15,04 s e analytics de demonstração. Continua sem venda real, sem fonte comercial conectada e sem publicação; o marco de lucro comprovado segue pendente (ver `AI_TASK_QUEUE.md`).

## Atualização — V0.2 consolidada e V0.3 Commercial Intelligence (9 de dezembro de 2026)

- V0.2 Foundation & Integration registrada em `CHANGELOG.md` e preservada em snapshot irmão (`../affiliate_alpha_lab_v0_2_foundation_integration/`, manifesto SHA-256). A pasta de trabalho mantém o nome `..._v0_1` por estabilidade de sessão/caminhos; a versão vigente é a dos documentos.
- Dependências isoladas em `.venv/` dedicada (canônica do projeto). Impacto do rebaixamento global de `huggingface-hub`: `pip check` limpo, dependentes globais importando; sem transformers/diffusers globais — detalhe e risco residual no relatório de execução.
- V0.3: `commercial_intelligence.py` com adaptadores (Amazon, Mercado Livre, Shopee, Hotmart, Kiwify) para payloads oficiais/exportações autorizadas, proveniência real/estimativa/demo rigorosa (ausente = `null`, inválido = rejeitado), ranking econômico com estresse, apelo audiovisual heurístico transparente, Top 5 (demo só sem reais), briefing, histórico append-only e exportação ao Radar. 18 testes novos; total 39 (núcleo 9 + WAN 12 + CI 18) na venv.
- Fetch ao vivo: só item do ML implementado; tentativa real daqui falhou com `URLError`. Demais fontes aguardam credenciais do usuário (comando `sources`). Comissões de catálogo não são inventadas: permanecem ausentes até fonte/painel autorizado informá-las. Trava financeira de IA intacta. Próximo passo comercial real está no item 5 da fila V0.3 em `AI_TASK_QUEUE.md`.

## Atualização — V0.4 Commercial Content Factory (9 de dezembro de 2026)

- V0.3 preservada em snapshot irmão com manifesto; `CHANGELOG.md` registra 0.4.0. Novo módulo `content_factory.py`: cadastro real por URL (só título/meta) e manual JSON, validação comercial bloqueante (link HTTPS, preço, comissão, benefício, evidência), 3 abordagens e roteiros 15/30/60 só com dados verificados.
- Gateway MCP efetivo (cliente stdio próprio) para Agnes Image/Video e NVIDIA Cosmos com trava estrutural: sem custo-zero confirmado, nenhuma geração é chamada — verificado contra o servidor real (`media-status`: 6 ferramentas, `safe_to_generate=false`) e por fakes nos testes. Editor local gratuito (eSpeak em blocos, legendas, fades, endcard CTA) produz o vídeo 9:16 enquanto a IA estiver bloqueada; licenças pendentes ficam registradas por ativo.
- Página responsiva rastreável (`alpha_campaign`), exports Shorts/Reels/TikTok/Facebook e tracking por campanha no Analytics existente. Campanha demo ponta a ponta executada em temp (MP4 real de 18,667 s no alvo de 15 s, `ready=false` só por ser demo).
- Testes: 15 novos + regressão na venv = **54/54** (núcleo 9, CI 18, WAN 12, factory 15). Falta para lucro real: produto real cadastrado pelo operador com dados conferidos na fonte (+ confirmação de custo-zero/licença nos provedores de IA quando se quiser mídia generativa).

## Atualização — Homologação de vídeo por IA (9 de dezembro de 2026)

- V0.4 preservada em snapshot irmão com manifesto; foco exclusivo em Agnes Video 2.5 Flash × NVIDIA Cosmos 3 Nano via MCP já integrado. Relatório integral em `HOMOLOGATION_AI_VIDEO.md`; mecanismo `media_homologation.py` (`diagnose`/`attempt`/`validate_mp4`) entregue sem remover a trava.
- Causa exata do `safe_to_generate=false`: o servidor só libera com o marcador humano de custo-zero (Credential Manager/env), ausente nos dois provedores. Chaves presentes no ambiente do processo; a Agnes autentica em sonda somente-leitura (`/v1/models` 200 com o modelo), mas elegibilidade de conta é console-only nos dois casos (Agnes: trial só para chave Free/Default, fatura é a verdade; NVIDIA: sem endpoint de cota na API reference, rota 404 daqui, Trial Terms + SynthID sobre o OpenMDW-1.1).
- Tentativa experimental (cafeteira espresso, 5 s) via MCP e via CLI: `blocked`, nenhum arquivo, nenhum custo. Impedimento secundário de ambiente: TLS do Python/httpx não confia na CA do Windows (`CERTIFICATE_VERIFY_FAILED`), a corrigir pelo usuário/admin antes de gerar pelo servidor. Passos humanos precisos na fila (seção Homologação) e no relatório.

## Atualização — Agnes: TLS truststore, validade temporal e auditoria (9 de dezembro de 2026)

- NVIDIA suspensa; foco na Agnes. `CERTIFICATE_VERIFY_FAILED` resolvido no servidor MCP com contexto SSL explícito `truststore.SSLContext(PROTOCOL_TLS_CLIENT)` (loja de certificados do Windows; validação preservada, nunca `verify=False`) na venv dedicada do plugin. Nova ferramenta somente-leitura `list_agnes_models` validou `GET /v1/models` autenticado pelo processo MCP (HTTP 200, modelo-alvo presente); backup do servidor anterior em `backups/mcp-server-v0.4.1/`.
- Marcador de custo-zero com validade temporal (`yes|<expiração>`, TTL padrão 30 dias no helper; legado sem data é inválido), bloqueio de fallback pago (trial publicado zero é exigido no momento da chamada) e auditoria JSONL por geração em `outputs/audit_generation.jsonl` do plugin (sem prompts/segredos). Diagnóstico do projeto prefere a sonda via MCP e expõe os campos temporais.
- Veredito inalterado: geração segue bloqueada **somente** pela confirmação humana da elegibilidade da conta Agnes no painel (chave Free/Default a US$ 0/s) seguida do `CONFIRM ZERO COST` no helper. Testes: 65/65 aprovados na venv.
- **Desfecho da tentativa única:** usuário confirmou pessoalmente no helper (marcador válido até 2027-01-08, nova chave no Credential Manager, diagnóstico elegível via sonda MCP com env limpo). A única geração Flash 5 s 720P 9:16 retornou `blocked/sem job_id` em 1,92 s, sem arquivo/auditoria `pending` — resposta de criação sem `video_id` utilizável no código antigo (erro HTTP descartado). Corrigido mapeamento (`video_id|id|task_id`) e erro auditado/sanitizado **sem nova geração**. Para concluir: `video_id` de eventual tarefa no console (só polling/download) ou nova autorização explícita de tentativa única. Custo esperado desta tentativa: nenhum lançamento; conferir no Billing. Total de testes: 66/66.

## Atualização — Desktop V0.5 + desfecho do ciclo Agnes (9 de dezembro de 2026)

- **Desktop:** interface gráfica em pt-BR (`desktop_app/`, Tkinter/stdlib na venv existente) com menu lateral (Painel geral + seis módulos), dashboard com indicadores reais separados de demonstrações e gráfico por fonte. **Affiliate Radar completo e funcional** sobre SQLite real: seleção de marketplace, busca textual e por ID (Mercado Livre), cadastro manual, importação JSON/CSV, filtros (categoria/preço/demanda/comissão/proveniência), histórico/evolução, conexões (status sem valores), exportação CSV/JSON e envio ao Intelligence. Demais módulos no menu como páginas informativas com contadores reais. Atalho **Affiliate Alpha Lab** na Área de Trabalho (pythonw, sem terminal/Codex/OpenCode); aplicativo aberto ao final. Snapshot pré-desktop em `../affiliate_alpha_lab_v0_4_4_agnes_attempt/`.
- **Agnes (ciclo autorizado concluído em segundo plano):** 5/5 tentativas HTTP 503 `video_queue_full` (revalidação prévia OK nas 5; esperas de 60/120/300/600 s sem `Retry-After`; total 1.093,97 s), sem `video_id`, sem arquivo e sem custo. Bloqueio atual é a fila do provedor em horário de carga — nova rodada apenas com nova autorização explícita em momento mais favorável. Detalhes em `HOMOLOGATION_AI_VIDEO.md`.
- **Testes:** 7 novos do Desktop; total **73/73 aprovados** na venv (66 anteriores preservados).
