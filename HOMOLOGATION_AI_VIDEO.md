# Homologação de geração de vídeo por IA — Agnes Video 2.5 Flash × NVIDIA Cosmos 3 Nano

Data (ambiente): 9 de dezembro de 2026 · Servidor: MCP Affiliate Media Studio (já integrado, via `MediaGateway` do projeto e via ferramentas MCP do OpenCode) · Versões preservadas: snapshot V0.4 em `../affiliate_alpha_lab_v0_4_commercial_content_factory/`.

## Veredito

**O vídeo experimental de 5 s (cafeteira espresso) NÃO foi gerado — por desenho, não por falha técnica de mídia.**
Nenhum MP4 foi produzido, nenhum custo foi incorrido e nada foi substituído por imagem estática. A trava financeira funcionou exatamente como projetada nos dois provedores. O impedimento é único e preciso: **falta a atestação humana de custo-zero** (marcador no Credential Manager), que só o titular da conta pode fazer após conferir o painel do provedor. Há ainda um impedimento ambiental secundário (TLS do Python nesta máquina, abaixo) a corrigir para a geração via MCP funcionar depois do desbloqueio.

## Por que `safe_to_generate` permanece `false` (causa-raiz no código do servidor)

No servidor MCP (`~/.codex/plugins/affiliate-media-studio/server.py`):

- `check_generation_cost` monta `_safe_cost(provider, media, seconds)` e define `safe_to_generate = _zero_cost_confirmed(provider)` — **sem consultar a API do provedor**.
- `_zero_cost_confirmed` lê apenas: (a) credencial `AffiliateMediaStudio/<provider>/zero-cost == "yes"` no Windows Credential Manager, ou (b) env `AFFILIATE_MEDIA_<PROVIDER>_ZERO_COST_CONFIRMED=yes`.
- `_key` aceita env `NVIDIA_API_KEY`/`AGNES_API_KEY` ou Credential Manager.
- O único caminho legítimo de criar o marcador é o helper interativo `configure_credentials.py` do plugin: prompt mascarado para a chave e, separadamente, digitar exatamente `CONFIRM ZERO COST` **após conferir o dashboard**; qualquer outra resposta grava/apaga o marcador como ausente (linhas 44–47).

Estado medido nesta máquina (somente booleanos; nenhum valor exposto):

| Verificação | Agnes | NVIDIA |
|---|---|---|
| Chave presente (env do processo) | sim | sim |
| Chave no Credential Manager | não | não |
| Marcador zero-cost (credencial ou env) | **ausente** | **ausente** |
| `check_generation_cost` (vídeo 5 s) | lista US$ 0,125; trial publicado US$ 0; `safe_to_generate=false` | trial publicado US$ 0; `safe_to_generate=false` |
| Sonda oficial somente-leitura | `GET /v1/models` com chave → **HTTP 200**, inclui `agnes-video-2.5-flash`; sem chave → 401 | Rota documentada responde 404 a GET e ao POST inválido (com/sem chave): alcance confirmado, **auth/cota não verificáveis** |

Ou seja: as chaves existem e a da Agnes autentica, mas **existência de chave ≠ elegibilidade** — exatamente o princípio do desenho do servidor.

## Documentação oficial consultada (9 de dez. de 2026)

### Agnes AI — Video 2.5 Flash
- Docs: `wiki.agnes-ai.com/en/docs/agnes-video-25-flash.md`, `pricing.md`, `overview.md`, `tokenplan.md`, `code.md`.
- Endpoint: `POST https://apihub.agnes-ai.com/v1/videos` (Bearer), modelo `agnes-video-2.5-flash`, `seconds` string 4–12, `size` deve ser exatamente `"720P"`, `aspect_ratio` inclui `9:16` → 720×1280; polling `GET /agnesapi?video_id=…&model_name=agnes-video-2.5-flash` até `status=completed`, URL no campo `url`. Validações Flash inválidas retornam 400 **antes** de billing/inferência.
- Preço: lista **US$ 0,025/s**; **Angel User Trial Price US$ 0/s** — mas o trial vale **somente para usuários default**; Agent Plan é cobrado pela lista (convertido em créditos) e “sua fatura é a fonte da verdade”. Tipos de chave (Free/Default, Enterprise, Token Plan) têm pools separados; limites RPM da conta default são dinâmicos e exibidos no console; não há página de API de billing/elegibilidade no índice oficial (28 páginas). Erros 402 (saldo/cota) e 429 (RPM) só aparecem em chamadas reais.
- Licença/uso: os Termos (seção 8.1) dizem que você “pode” deter o Output conforme a lei; exigem divulgação clara de conteúdo gerado por IA (§6.1) e identificadores quando exigidos (§6.3).

### NVIDIA — Cosmos 3 Nano (endpoint hospedado de trial)
- Docs: `build.nvidia.com/nvidia/cosmos3-nano` e `/apireference`.
- Endpoint único: `POST https://ai.api.nvidia.com/v1/cosmos/nvidia/cosmos3-nano` (`model_mode=text2video`, Bearer). Para 5 s a 24 fps: `num_frames=121` (faixa 25–297 no tier 480; 25–197 no 720); resoluções incluem `720_9_16`. Resposta: MP4 em `b64_video` (faixa **VP9** em container MP4), com **SynthID obrigatório** e screening de entrada; a referência OpenAPI não especifica autenticação nem há endpoint de conta/cota na lista.
- Licença: modelo sob **OpenMDW-1.1** — gratuita, sem restrições sobre outputs do modelo; porém o endpoint hospedado é regido pelos **NVIDIA API Trial Terms** (consulte o PDF oficial) — uso comercial de outputs do trial exige essa revisão separada. SynthID pode ser afetado por re-encoding.

## Mecanismo automatizado de verificação (implementado)

`media_homologation.py` (venv do projeto, sem novas dependências):
- `diagnose`: lê o status via MCP (`check_provider_availability`/`check_generation_cost`, somente leitura), sonda `GET /v1/models` da Agnes via curl/schannel quando disponível (a chave nunca aparece no resultado) e o alcance da rota NVIDIA; decompõe o veredito em razões (`KEY_MISSING`, `HUMAN_ZERO_COST_CONFIRMATION_MISSING`, `AUTH_OR_MODELS_PROBE_FAILED`, `ACCOUNT_ELIGIBILITY_CONSOLE_ONLY`, `AUTH_AND_QUOTA_NOT_API_VERIFIABLE`…).
- `attempt --provider …`: delega ao `MediaGateway`; só gera se o servidor confirmar `safe_to_generate`; valida o MP4 resultante com ffprobe (codec/largura/altura/duração) e registra custo efetivo.
- Oficialmente **não há como provar elegibilidade de conta só pela API** nos dois provedores (Agnes: console/fatura; NVIDIA: nenhum endpoint de cota). Por isso o mecanismo nunca cria o marcador — ele apenas aponta o que falta. 8 testes novos cobrem diagnóstico, sonda sem vazar chave e trava nos dois sentidos (bloqueado não chama `generate_*`; liberado copia e valida).

## Tentativa experimental registrada (sem geração)

Prompt: cafeteira espresso em cozinha moderna, 5 s, vertical.
- Chamada direta à ferramenta MCP `generate_video` (Agnes, 5 s): retornou `blocked` — “zero-cost account eligibility not explicitly confirmed”, preço de lista US$ 0,125; **nenhum arquivo criado**.
- `media_homologation.py attempt` (Agnes e NVIDIA): idem, `status=blocked`, `cost_effective_usd=null`, validação `exists=false`.
- Integridade/resolução/duração/custo do vídeo: **não aplicável** — seria invenção afirmar qualquer valor sem o arquivo.

## Impedimentos que dependem de intervenção humana (precisos)

1. **Atestação de custo-zero (principal, os dois provedores):** no console de cada provedor, confirmar que *esta* conta/chave gera a US$ 0 sem fallback pago — na Agnes, especificamente que a chave é **Free/Default** (chave Agent Plan/Token Plan perde o trial e paga a lista). Só então rodar o `configure_credentials.py` do plugin e digitar `CONFIRM ZERO COST` para o provedor confirmado (atenção: o fluxo pergunta os dois provedores e Enter apaga o marcador daquele provedor).
2. **NVIDIA — endpoint/cota:** confirmar no build.nvidia.com créditos do trial e se o `cosmos3-nano` está habilitado para a chave (a rota documentada respondeu 404 daqui) e revisar os Trial Terms para uso comercial.
3. **Licenciamento comercial:** Agnes — verificar nos Termos/fatura os direitos do Output para anúncios; NVIDIA — Trial Terms do endpoint hospedado (além do OpenMDW do modelo), preservando o SynthID.
4. **TLS do Python nesta máquina (secundário):** `httpx`/`urllib` falham com `CERTIFICATE_VERIFY_FAILED` (a CA customizada está no repositório do Windows, fora do bundle certifi), enquanto o curl/schannel funciona. Depois do desbloqueio, a geração via servidor MCP (httpx) precisará que o ambiente Python confie nessa CA (bundle/OS store) — correção de ambiente do usuário/admin, não contorno aplicado aqui.

## Depois do desbloqueio (sem mudar código)

```text
python media_homologation.py diagnose
python media_homologation.py attempt --provider agnes --out espresso-agnes-5s.mp4
```
Esperado: `completed`, MP4 validado por ffprobe (Agnes: 720P, 5 s; servidor MCP usa `aspect_ratio=16:9` fixo — para vertical 9:16 seria preciso ajustar esse parâmetro no servidor do plugin, fora do escopo desta homologação), custo efetivo US$ 0 conferido na fatura da Agnes.

## Adendo (mesmo dia) — TLS resolvido, validade temporal, fallback pago e auditoria

Com a investigação da NVIDIA suspensa e foco na Agnes, o impedimento ambiental de TLS foi resolvido **sem** `verify=False` e sem mudar política alguma:

- Instalado `truststore` 0.10.5 na venv dedicada do servidor MCP (`~/.codex/plugins/affiliate-media-studio/.venv`) e aplicado o padrão oficial das duas documentações (truststore + HTTPX/SSL): todos os clientes `httpx.AsyncClient` do servidor agora recebem `verify=_ssl_context()`, com `_ssl_context() = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` (loja de certificados do Windows; fallback certifi validado se o truststore faltar). Prova direta no processo MCP: a nova ferramenta somente-leitura `list_agnes_models` executou `GET /v1/models` autenticado pelo servidor → **HTTP 200**, 14 modelos, `agnes-video-2.5-flash` presente — o mesmo `CERTIFICATE_VERIFY_FAILED` de antes desapareceu mantendo a validação.
- **Validade temporal:** o marcador de custo-zero passou a exigir prazo (`yes|<expiração ISO-8601 UTC>`), gravado pelo `configure_credentials.py` com TTL padrão de 30 dias (`AFFILIATE_MEDIA_ZERO_COST_TTL_DAYS`, 1–90). Marcador legado `yes` sem data é tratado como expirado. O `diagnose` do projeto expõe `marker_temporal_valid`/`zero_cost_expires_at` e a razão `TEMPORAL_VALIDITY_NOT_ESTABLISHED`.
- **Bloqueio de fallback pago:** `safe_to_generate` agora exige marcador válido **e** preço de trial publicado igual a zero no momento da chamada (`_free_only_ok` + `paid_fallback_blocked=true` nas respostas); se a promoção acabar, o marcador sozinho não libera.
- **Auditoria por geração:** toda tentativa que chega ao servidor (bloqueada, pendente, concluída ou download) é acrescentada a `outputs/audit_generation.jsonl` no plugin — timestamp, provedor, mídia, segundos, status, preços, expiração do marcador, job/arquivo e apenas o hash curto do prompt (nunca o prompt nem credenciais). Evidência real: a tentativa bloqueada da cafeteira gerou a linha `status=blocked`, `reason=zero_cost_not_confirmed_or_paid_fallback_risk`, `prompt_chars=219`, sem texto do prompt no arquivo.
- O diagnóstico do projeto (`media_homologation.py diagnose`) passou a preferir a sonda executada pelo processo MCP (transporte `mcp_server_httpx_truststore`), mantendo o `GET /v1/models` via curl como fallback. Veredito inalterado: **bloqueado apenas pela confirmação humana de elegibilidade** — a trava segue íntegra.
- Backup do código do servidor anterior à mudança preservado em `backups/mcp-server-v0.4.1/` neste projeto.

## Resultado da tentativa única (após a confirmação humana)

O usuário concluiu a confirmação pessoal no terminal: marcador temporal válido (`zero_cost_expires_at` 2027-01-08) e nova chave no Credential Manager; o `diagnose` (com env limpo, só a chave nova) retornou `eligible_by_human_marker_and_probes` com sonda MCP HTTP 200. Foi então executada **uma única** tentativa de geração (Agnes Flash, 5 s, 720P, 9:16, cafeteira preta na cozinha moderna):

- Resultado em **1,92 s**: `blocked` / “sem job_id”, nenhum arquivo criado, `cost_effective_usd=null` neste caminho.
- A auditoria do servidor **não** registrou `pending` para esta tentativa e não há MP4 nos outputs do plugin: a resposta ao `POST /v1/videos` não chegou ao ponto de haver `video_id` utilizável. Pela doc oficial, uma criação bem-sucedida devolve `id`, `task_id` **e** `video_id`; o código antigo exigia só `video_id` e chamava `raise_for_status()`, de modo que um eventual erro HTTP (ex.: 400/402/403) virava texto de exceção do MCP que o gateway antigo descartava (“sem job_id”), sem auditoria. Não é possível distinguir retroativamente erro HTTP de resposta sem `video_id` — essa perda de evidência é do código antigo, registrada aqui sem invenção.
- Correção aplicada **sem repetir a geração**: o servidor agora aceita `video_id|id|task_id`, retorna/audita erros HTTP da Agnes com código e detalhe sanitizado, e o gateway projeta esse detalhe; teste novo cobre o erro HTTP. A listagem `GET /v1/videos` retorna 404 (endpoint inexistente), logo não há como recuperar um eventual `video_id` perdido por listagem.
- **Nenhuma nova tentativa foi feita** (instrução de tentativa única).

## Homologação funcional do Radar pela GUI (Desktop V0.5)

Conduzida acionando os widgets reais da interface (instância do app dirigida por automação Tk, com diálogos de arquivo/mensagem controlados), sobre o banco operacional do projeto:

- **Selecionar marketplace/pesquisar:** com Mercado Livre selecionado, a busca por termo retornou erro HTTP 403 apresentado na interface (API oficial exige token; sem dados inventados). Com Amazon selecionada, a busca ao vivo apresentou a orientação de credenciais oficiais — comportamento correto para fonte não configurada.
- **Produto real:** importação pela interface de payload observado na busca oficial da Amazon Brasil (`homologation/amazon_cafeteiras_observadas_2026-12-09.json`: 5 cafeteiras com ASIN, preço, avaliação e imagem públicas) salvou 5 observações reais rotuladas como tais (comissão ausente = “não informada”, sem invenção).
- **Filtros/ordenação/seleção:** filtro de preço mínimo (R$ 1.000) reduziu a lista aos 2 itens acima do valor; ordenação por preço colocou a Oster em primeiro; a seleção exibiu imagem real do produto, preço, comissão disponível, avaliação (4,5 · 642), vendidos/demanda quando presentes e o link original (`/dp/<ASIN>`).
- **Persistência:** após fechar a instância e reabrir o aplicativo, os 5 produtos permaneceram listados a partir do SQLite.
- **Defeitos encontrados e corrigidos nesta homologação:** ausência de busca por termo no ML (agora oficial com token opcional), campo `sold_quantity` não mapeado (agora coletado/exibido como “Vendidos”), ordenação lexicográfica de valores monetários (agora numérica), colunas cortadas sem scroll horizontal e botões cortados em 1280 px (larguras ajustadas + scroll horizontal + toolbar em duas linhas). Captura da janela em `homologation/gui-radar-homologacao.png`.
- **Impedimentos externos restantes (apresentados na interface):** busca/item ao vivo do Mercado Livre exige token de app gratuito (`MERCADOLIBRE_ACCESS_TOKEN`, ver Conexões); Amazon/Shopee/Hotmart/Kiwify ao vivo exigem credenciais oficiais de cada programa. Importação manual/oficial e cadastro manual funcionam sem essas credenciais. Para concluir o vídeo, resta uma destas vias, ambas dependentes de nova autorização/ação sua: (a) conferir no console da Agnes o histórico/billing no horário da tentativa — se houver uma tarefa criada, informe o `video_id` (não é segredo) e eu faço apenas polling/download **dessa mesma tarefa**, sem novo POST; ou (b) autorizar explicitamente **uma nova** tentativa única já com o mapeamento corrigido.
- **Custo efetivo:** nenhum lançamento é esperado desta tentativa (nenhum `video_id` obtido, nenhum arquivo); confira no Billing/console da Agnes uma entrada para `agnes-video-2.5-flash` por volta da tentativa — deve estar ausente ou a US$ 0. Se aparecer uma tarefa, ela é a mesma desta tentativa.

## Ciclo autorizado de até 5 tentativas — resultado (503 em todas)

Com autorização explícita para até cinco novas tentativas (revalidação de gratuidade/trava antes de cada uma, esperas progressivas sem header `Retry-After` nas respostas), o ciclo executou as 5 submissões entre 17:25 e 17:43 UTC (total de 1.093,97 s, incluindo esperas de 60/120/300/600 s):

- **5/5 HTTP 503 `video_queue_full`** — cada uma com request id próprio registrado na auditoria do servidor (`agnes_http_503`, `safe_to_generate=true`, marcador válido até 2027-01-08), tempos de processamento de 0,40–0,49 s por tentativa.
- **Nenhum `video_id` emitido, nenhum MP4, nenhum custo** neste caminho; nenhuma tentativa além das cinco autorizadas foi feita.
- Conclusão: o bloqueio atual da geração é a **fila cheia do provedor** (condição transitória externa), não payload, autenticação, TLS nem elegibilidade — todos validados e revalidados a cada ciclo. Uma nova rodada só deve ocorrer com nova autorização explícita, preferencialmente em horário de menor carga, já com captura/mapeamento corrigidos.

## Verificações pré-nova-tentativa (antes de pedir autorização)

- **Documentação do endpoint reconferida** (`agnes-video-25-flash.md` + base `agnes-video-25.md`): `POST /v1/videos`, Bearer, resposta de criação com `id`/`task_id` (identificam a tarefa, formato `task_…`) e `video_id` (formato `video_…`, usado na recuperação). O polling correto é `GET /agnesapi?video_id=<video_id>&model_name=agnes-video-2.5-flash` — usando o valor de `video_id`, nunca o `task_id`. O servidor resolve nessa ordem (`video_id` → `id` → `task_id`) e agora devolve os três campos + `create_response` para auditoria; o gateway os propaga no resultado.
- **Payload validado campo a campo** contra a doc: `model=agnes-video-2.5-flash`; `prompt` textual com sujeito/cenário/ação/câmera/estilo (sem campos de mídia em `mode=text`); `seconds="5"` (string, 4–12); `size="720P"` (único aceito no Flash; validação inválida retorna 400 antes de billing/inferência); `aspect_ratio="9:16"` (suportado → 720×1280); `n=1`. Nenhum parâmetro fora da lista documentada é enviado.
- **Tarefa anterior recuperável? Não pela API.** Auditoria do plugin segue com apenas a linha antiga de bloqueio (nenhum `pending`), nenhum MP4 nos outputs e `GET /v1/videos` retorna 404 `Invalid URL` (endpoint de listagem não existe na doc). Se a tentativa anterior tiver criado tarefa, ela só é visível no console — e o `video_id` dela, se o usuário o informar, permite concluir por polling/download **sem novo POST**.
- **Elegibilidade reconfirmada:** marcador temporal válido (expira 2027-01-08), sonda MCP autenticada HTTP 200 com a chave nova do Credential Manager, preço de trial publicado US$ 0/s e `paid_fallback_blocked=true` (a geração exige as duas condições no momento da chamada). Saldo US$ 0/painel conforme atestação do usuário.
- **Captura integral preparada:** em caso de erro HTTP, o servidor devolve código + corpo sanitizado (até 2000 caracteres, Bearer redigido) e audita `agnes_http_<code>`; em sucesso, devolve os três IDs e o `create_response` essencial. Nenhuma geração foi executada nesta etapa; aguarda-se autorização explícita para uma nova tentativa única.

## Nova tentativa única autorizada — resultado (503 video_queue_full)

Com autorização explícita do usuário, executada **uma** tentativa nas condições validadas acima (Flash, 5 s, 720P, 9:16, prompt da cafeteira preta):

- **HTTP 503** da Agnes, corpo integral sanitizado: `{"code":"video_queue_full","message":"video queue is full, please retry later (request id: 20261209171933764944209FQdj0SUy)","data":null}`.
- Tempo de processamento da chamada: **2,17 s**. **Nenhum arquivo gerado**, nenhum `video_id` emitido (rejeição na criação/fila, antes de tarefa utilizável), custo efetivo **não incorrido** neste caminho (`cost_effective_usd=null`).
- Auditoria do servidor registrou a tentativa: `status=error`, `reason=agnes_http_503`, `safe_to_generate=true`, marcador válido até 2027-01-08, preços lista/trial registrados — a trava funcionou e o erro ficou evidenciado.
- **Nenhuma nova tentativa foi feita automaticamente**, conforme instruído: fila cheia é condição transitória do provedor; uma nova submissão só deve ocorrer com nova autorização explícita do usuário (idealmente em momento de menor carga), já com captura/mapeamento corrigidos.
- Para conferir o custo no Billing: console da Agnes → Billing/Uso, filtrando por `agnes-video-2.5-flash` e pelo horário da tentativa (2026-12-09 ~14:19 BRT / 17:19 UTC) e pelo request id acima — o esperado é **ausência de lançamento** (ou US$ 0). A fatura da conta é a fonte da verdade, conforme a documentação de preços.
