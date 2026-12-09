# Fila de trabalho

Atualizada em 9 de dezembro de 2026 (sessão OpenCode). Detalhes e evidências em `AI_EXECUTION_REPORT.md`.

1. Recuperar o arquivo original `affiliate_alpha_lab_v0_1.zip` e os ativos citados na conversa; verificar integridade e inventariar antes de alterar.
   - **Feito (sessão anterior):** ZIP fornecido pelo usuário, SHA-256 `6DC366E3DC02D33D8FC1C92E5AE3ED7D66B5A7A234AE5C4848D7F4612DB443C4` conferido, 37 arquivos extraídos. Auditoria refeita nesta sessão (estrutura, segredos por padrão, baseline de testes).
2. Diagnosticar por que OpenCode 2.5.0 não carrega ou lista o MCP no projeto, validar esquema e handshake com as seis ferramentas.
   - **Diagnosticado, integrado e carregado:** `opencode.json` de projeto criado com `mcp add`; `debug config` o interpreta, mas `mcp list` retorna vazio mesmo com config gerada pelo CLI em pasta limpa (bug/limitação do `list` no 2.5.0). Handshake stdio direto confirmou as 6 ferramentas e, após mover a sessão para a pasta do lab, o OpenCode carregou o servidor (6 ferramentas no catálogo) e respondeu às leituras de custo/disponibilidade sem gerar mídia.
3. Configurar OpenRouter para um modelo comprovadamente gratuito com bloqueio verificável de modelos pagos; homologar uma tarefa real de leitura, edição e teste.
   - **Pendente — não executado nesta sessão** (fora do escopo da auditoria; nenhum serviço pago contratado). Os artefatos experimentais em `../openrouter-codex/` foram apenas inventariados.
4. Confirmar credenciais rotacionadas e condições gratuitas reais da conta para Agnes e NVIDIA; só então testar geração de vídeo e registrar custo efetivo e licença.
   - **Pendente e bloqueado por desenho:** `check_provider_availability` (via OpenCode) = chave presente no ambiente do processo, mas custo-zero não confirmado nos dois provedores; `generate_*` recusam enquanto `safe_to_generate=false`. Ação do usuário: rotacionar chaves expostas na conversa antiga, rodar `configure_credentials.py` do plugin (Credential Manager) e confirmar no painel o preço zero antes de qualquer geração. Nunca registrar credenciais nos arquivos do projeto.
5. Avaliar e prosseguir os seis módulos a partir dos arquivos reais recuperados, sem substituir sua implementação por demonstração.
   - **Em andamento:** compatibilidade Windows concluída (UTF-8 explícito, fonte DejaVu, eSpeak NG) com dependências gratuitas autorizadas e instaladas (gradio via pip; eSpeak NG 1.52.0 por usuário). Novo comando `doctor`; testes núcleo 9/9 e WAN 12/12 no Windows. Piloto ponta a ponta local OK com dados fictícios. Falta o marco comercial real (item 6 do README): fonte autorizada, produto real, divulgação permitida e conciliação oficial.
6. Registrar evidências, resultados e pendências, sem segredos.
   - **Feito nesta sessão:** este arquivo, `AI_EXECUTION_REPORT.md`, `PROJECT_CONTEXT.md`, `TEST_RESULTS.txt` e `wan_studio/test_results.txt`. A proposta de repositório privado e automação entre chats ainda não foi implementada; o pacote segue sem Git.

## V0.3 — Commercial Intelligence (9 de dezembro de 2026)

1. **V0.2 consolidada e preservada — feito:** `CHANGELOG.md`, título/README V0.2 e snapshot em `../affiliate_alpha_lab_v0_2_foundation_integration/` com manifesto SHA-256.
2. **Venv dedicada + impacto do hub — feito:** `.venv/` do projeto com dependências do WAN (`pip check` limpo); impacto global medido e documentado no relatório de execução.
3. **Adaptadores/importação das 5 fontes — feito (payloads oficiais/exportações):** Amazon, Mercado Livre, Shopee, Hotmart, Kiwify com proveniência real/demo e anti-invenção. **Pendente:** credenciais do usuário para fetch ao vivo (Amazon/Shopee/Hotmart/Kiwify) e acesso funcional ao endpoint do ML a partir desta máquina (`URLError` na tentativa de 2026-12-09).
4. **Ranking econômico + audiovisual + Top 5 + briefing + histórico — feito e testado** (18 testes novos; núcleo 9/9 e WAN 12/12 na venv).
5. **Marco comercial real — pendente (depende do usuário):** fornecer acesso/exportação oficial com produtos e comissões reais (ou confirmar acesso ao ML), premissas com custo real de produção; então gerar Top 5 real, briefings, campanhas e conciliar com extrato oficial de comissões. Não escalar com base em demonstrações.

## V0.4 — Commercial Content Factory (9 de dezembro de 2026)

1. **V0.3 consolidada/preservada — feito:** snapshot irmão `../affiliate_alpha_lab_v0_3_commercial_intelligence/` com manifesto SHA-256.
2. **Cadastro real por URL/manual + validação — feito:** `register-url` (só título/meta), `import-manual`, `validate` com bloqueantes (link/preço/comissão/benefício/evidência) e avisos.
3. **3 abordagens + roteiros 15/30/60 — feito:** derivados só de campos verificados, com divulgação; prova textual condicional à existência do dado.
4. **Gateway Agnes/NVIDIA via MCP — feito com trava:** cliente stdio próprio; geração liberada só com custo-zero confirmado (hoje bloqueado nos dois provedores → editor local assume). **Pendente do usuário:** confirmar custo zero e licença comercial nos painéis.
5. **Editor + página + tracking + exports — feito:** narração/legendas/fades/CTA, página responsiva rastreável, exports Shorts/Reels/TikTok/Facebook, IDs de campanha no Analytics existente.
6. **Campanha real pronta para divulgação — pendente de dados reais:** operador cadastra 1 produto real validado e roda `create` com render; o manifesto só libera `ready=true` fora de demo. Testes: 15 novos + regressão 54/54 na venv.

## Homologação de vídeo por IA — 9 de dezembro de 2026 (item 4 detalhado)

- **Diagnóstico concluído:** `safe_to_generate=false` porque o marcador humano de custo-zero não existe (Credential Manager/env) nos dois provedores; a elegibilidade da conta não é verificável pelas APIs oficiais (Agnes: console/fatura e tipo de chave Free/Default; NVIDIA: sem endpoint de cota na API reference e rota com 404 daqui). Chave Agnes autentica (`GET /v1/models` 200 com o modelo). Sem geração e sem custo; relatório em `HOMOLOGATION_AI_VIDEO.md`; mecanismo `media_homologation.py` entregue e testado (8 testes; total 62/62).
- **Pendente — intervenção humana (não automatizável sem violar a trava):** (1) conferir nos painéis Agnes/NVIDIA trial US$ 0, tipo de chave e, na NVIDIA, endpoint habilitado/créditos + Trial Terms; (2) rodar `configure_credentials.py` digitando `CONFIRM ZERO COST` só para o provedor confirmado; (3) corrigir a confiança TLS do Python local para o httpx do servidor; (4) reexecutar `diagnose` + `attempt` e validar o MP4 de 5 s (cafeteira espresso) com custo conferido na fatura.
- **Atualização pós-confirmação:** itens (1) Agnes, (2) e (3) concluídos pelo usuário/ambiente (marcador válido até 2027-01-08; nova chave no Credential Manager; TLS truststore). A tentativa única de geração retornou `blocked/sem job_id` em 1,92 s (resposta de criação sem `video_id` utilizável no código antigo; sem auditoria `pending`, sem arquivo; listagem de vídeos inexistente). Mapeamento/erro corrigidos sem nova geração. **Resta:** usuário conferir o histórico/Billing da Agnes no horário da tentativa — se existir tarefa, informar o `video_id` para conclusão por polling/download da mesma tarefa; senão, autorizar explicitamente uma nova tentativa única já corrigida. Não repetir automaticamente.
- **Nova tentativa autorizada (resultado):** HTTP **503 `video_queue_full`** em 2,17 s (mensagem original e request-id no relatório de homologação), sem arquivo e sem custo neste caminho; auditoria `agnes_http_503` com `safe_to_generate=true`. Nenhuma retentativa automática. Pendente: usuário conferir o Billing (ausência/US$ 0 esperado) e autorizar outra tentativa única em horário de menor carga, se quiser concluir o vídeo.
- **Desfecho do ciclo (5 tentativas):** todas HTTP 503 `video_queue_full` (esperas 60/120/300/600 s; total 1.093,97 s; prechecks de gratuidade/trava OK nas 5), sem arquivo nem custo. Nova rodada somente com nova autorização explícita, fora do horário de pico da fila.

## V0.5 — Desktop (9 de dezembro de 2026)

1. **GUI + Radar completo — feito:** `desktop_app/` (Tkinter/stdlib na venv) com Painel geral, sidebar dos seis módulos, Radar funcional completo (busca/importação/cadastro/filtros/histórico/conexões/exportação/envio ao Intelligence) sobre as funções reais; demais módulos como páginas informativas com contadores reais.
2. **Atalho + abertura — feito:** `Affiliate Alpha Lab.lnk` na Área de Trabalho (pythonw, sem terminal) e aplicativo aberto ao final da tarefa.
3. **Testes:** 7 novos do Desktop; total **73/73 aprovados** na venv (66 anteriores preservados). Próximas telas: Intelligence primeiro (já há prévia de Top 5 no Radar), depois Analytics/Pages/Distribution/WAN Studio.
5. **Web V0.6 (local) — feito:** interface web no navegador (Dashboard + Radar + Intelligence) sobre o mesmo backend/SQLite; atalho da Área de Trabalho abre o servidor web. Total **83/83 aprovados** e publicado no GitHub (`6d82c47`). Para preço automático: credencial oficial por fonte (ML token OAuth gratuito; demais conforme Conexões). Comissão: só via programa de afiliados (relatório/exportação ou declaração manual com evidência) — catálogos não a expõem.
4. **Affiliate Intelligence na GUI — feito:** premissas persistidas, ranking/Top 5/briefing funcionais sobre o SQLite real (homologado dirigindo os widgets; captura em `homologation/gui-intelligence-homologacao.png`). Total atualizado: **77/77 aprovados**. Próximas telas: Analytics, Pages, Distribution e WAN Studio, nessa ordem sugerida.

### Adendo Agnes (TLS/temporal/auditoria) — feito em 2026-12-09

- TLS do servidor MCP resolvido com truststore explícito (loja do Windows, validação preservada) na venv dedicada do plugin; `GET /v1/models` autenticado validado **pelo processo MCP** (HTTP 200). Marcador de custo-zero com validade temporal (legado = expirado), bloqueio de fallback pago e auditoria JSONL por geração implementados no servidor (backup em `backups/mcp-server-v0.4.1/`). Diagnóstico do projeto prefere a sonda MCP. **Resta apenas o passo (1)/(2) humano acima** — painel Agnes (chave Free/Default a US$ 0/s) + `CONFIRM ZERO COST` com prazo; depois, `attempt` e validação do MP4.
