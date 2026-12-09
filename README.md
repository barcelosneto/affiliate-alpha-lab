# Affiliate Alpha Lab V0.6 — Web local (sobre a V0.5 Desktop preservada)

Objetivo: medir e aumentar o lucro líquido de campanhas de afiliados, sem confundir projeção com comissão realizada. A versão integra seis módulos em um fluxo CLI, com SQLite e arquivos portáveis. Não é um serviço publicado nem uma operação comercial em produção.

## Instalação e execução
Python 3.10+ para o núcleo. Para vídeo: Linux com FFmpeg/FFprobe, eSpeak, fontes DejaVu e `pip install -r wan_studio/requirements.txt`. A base WAN Studio 1.1 original está em `wan_studio/`, preservada. Para interface WAN, siga o README dessa pasta. O custo de inferência não está atualizado neste pacote e nenhuma API paga é chamada pelo CLI.

```bash
python -m unittest -v test_affiliate
python affiliate.py --db piloto.sqlite import demo_products.csv
python affiliate.py --db piloto.sqlite rank
python affiliate.py --db piloto.sqlite campaign compressor campanha-01 --out meu_piloto
python affiliate.py --db piloto.sqlite render-demo meu_piloto/campanha-01
python affiliate.py --db piloto.sqlite event v1 campanha-01 view
python affiliate.py --db piloto.sqlite event c1 campanha-01 click
python affiliate.py --db piloto.sqlite event s1 campanha-01 approved_commission 18
python affiliate.py --db piloto.sqlite event custo1 campanha-01 cost 8
python affiliate.py --db piloto.sqlite analytics
```

No Windows, o código usa UTF-8 explícito (sem exigir `PYTHONUTF8=1`); para narração é preciso `ffmpeg`/`ffprobe` no PATH e eSpeak ou eSpeak NG (no Windows, o motor resolve `espeak-ng` e o `ESPEAK_DATA_PATH` ao lado do executável). Diagnóstico rápido do ambiente: `python affiliate.py --db piloto.sqlite doctor`. Este projeto inclui um `opencode.json` mínimo (gerado por `opencode mcp add`) que aponta para o servidor MCP Affiliate Media Studio já instalado neste usuário (`~/.codex/plugins/affiliate-media-studio/server.py`, venv própria): nenhuma configuração do Codex/Antigravity ou global é alterada, nenhuma credencial fica no arquivo e as ferramentas de geração recusam uso enquanto o provedor não tiver custo zero confirmado na conta. Em outra máquina, recrie com `opencode mcp add affiliate-media-studio -- <python-da-venv> <server.py>`.
O CSV de exemplo usa dados FICTÍCIOS de 09/12/2026; após sete dias, a seleção bloqueia esses registros. Para repetir apenas o teste sintético, atualize `observed_at` para o instante UTC atual; não faça isso em dados reais sem uma nova observação. `demo` não permite link ativo. Para uma campanha real, use arquivo separado e `mode=real`, fonte rastreável, horário da observação com fuso, benefícios comprovados, comissão unitária em BRL, URL HTTPS de afiliado autorizada e premissas fundamentadas. O sistema valida formato, não autenticidade ou elegibilidade do programa. Use IDs únicos por evento; não reutilize ID para correções. Registre estornos com novos IDs e reconcilie com o extrato oficial. Os eventos manuais não constituem comprovante de pagamento.

## Seis módulos
- Radar: importa catálogo CSV com evidência, data, demanda e estimativas; não descobre produtos sozinho.
- Intelligence: estima cliques, vendas aprovadas, lucro, conversão de equilíbrio; exige dado observado há até sete dias, demanda positiva e lucro positivo quando a receita cai 50%. Valores são hipóteses, não previsão calibrada. Ranking por lucro no cenário de estresse; não usa popularidade como substituto do lucro.
- WAN Studio: gera entrada de três cenas, roteiro, legenda e MP4 demonstrativo com narração e cartões estáticos. A geração real permanece no app WAN original, dependente de credenciais, consentimento de custo e validação de imagem real autorizada. Não é inferência generativa no piloto.
- Pages: HTML responsivo com link afiliado real somente quando fornecido; aviso publicitário e sem promessas inventadas. Arquivo local, sem publicação ou tracking automático.
- Distribution: manifesto para quatro canais, texto de publicação e estrutura textual do carrossel, todos como rascunhos; postagem manual, não há OAuth ou publicação automática.
- Analytics: contabiliza comissões aprovadas, estornos e custos em centavos, deduplica eventos, estima ROI e indica revisão ou continuidade de teste. Sem eventos observados, não recomenda escalar. Não automatiza decisões de orçamento; amostras pequenas não provam lucratividade.

## Resultado de validação
No Windows (9 de dezembro de 2026), núcleo com 9 testes aprovados sem `PYTHONUTF8` e WAN Studio com 12 testes aprovados após instalar gradio/eSpeak NG gratuitos (autorizado); detalhes e baseline em `TEST_RESULTS.txt`, `wan_studio/test_results.txt` e `AI_EXECUTION_REPORT.md`. Handshake MCP direto validou as seis ferramentas do Affiliate Media Studio, com geração bloqueada por custo zero não confirmado. Na evidência original do pacote: seis testes unitários aprovados, duas campanhas sintéticas geradas, uma renderização MP4 local concluída. `ranking_demo.json` e `analytics_demo.json` são resultados fictícios. O banco de exemplo foi separado para impedir mistura acidental com dados reais. O vídeo é storyboard demonstrativo, não anúncio final. Não houve vendas reais, integração autenticada, publicação social ou validação em produção. Não há commit GitHub neste pacote.

## Commercial Intelligence (V0.3)

Módulo `commercial_intelligence.py` (stdlib, sem scraping e sem chamadas pagas) para encontrar produtos reais físicos/digitais a partir de fontes autorizadas — Amazon, Mercado Livre, Shopee, Hotmart e Kiwify — sem inventar dados: campo ausente vira `null`, itens inválidos são rejeitados com erro, e a proveniência distingue **real**, **estimativa** (premissas do operador) e **demonstrativo** (`examples/commercial_demo/`). O histórico fica em SQLite append-only (`commercial.sqlite`): snapshots com fonte e data de coleta, evolução de preço/comissão/avaliação/disponibilidade.

```bash
# Interpretador canônico do projeto (venv dedicada; ver CHANGELOG):
.venv/Scripts/python commercial_intelligence.py sources
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite import examples/commercial_demo/hotmart_demo.json
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite fetch mercadolivre MLB123456789
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite rank --assumptions premissas.json
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite top5 --assumptions premissas.json
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite briefing --top5 --out briefings --assumptions premissas.json
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite history hotmart demo-curso-1
.venv/Scripts/python commercial_intelligence.py --db commercial.sqlite export-products produtos.csv --assumptions premissas.json
.venv/Scripts/python -m unittest -v test_commercial_intelligence test_affiliate
```

Premissas (estimativas do operador, nunca dados da fonte) em JSON por chave `fonte:id` ou `default`:
`{"default": {"expected_views": 10000, "ctr": 0.02, "cvr": 0.05, "approval": 0.8, "production_cost_brl": 30}}`.
Lucro esperado/estresse só é calculado com comissão conhecida + premissas completas; o Top 5 exclui demonstrações havendo candidatos reais. APIs de catálogo geralmente não expõem comissão — ela fica ausente até vir de exportação/painel autorizado. Fetch ao vivo hoje só para item do Mercado Livre; demais fontes exigem suas credenciais (o comando `sources` lista apenas nomes de variáveis). A trava financeira do MCP/WAN live permanece intacta.

## Commercial Content Factory (V0.4)

Transforma um produto real em campanha completa pronta para divulgação. Enquanto as APIs de marketplace não estão acessíveis, o cadastro é manual ou por URL (a URL só busca título/meta tags — preço/comissão/benefício vêm do operador, com evidência):

```bash
.venv/Scripts/python content_factory.py register-url "https://www.mercadolivre.com.br/p/MLB123" --out produto.json
.venv/Scripts/python content_factory.py import-manual meu-produto.json --out produto.json
.venv/Scripts/python content_factory.py validate produto.json
.venv/Scripts/python content_factory.py approaches produto.json
.venv/Scripts/python content_factory.py media-status
.venv/Scripts/python content_factory.py create produto.json --out campaigns_factory --durations 15,30,60
```

A validação bloqueia campanha sem link de afiliado HTTPS, preço, comissão, benefício ou evidência. Para cada produto são geradas 3 abordagens e roteiros de 15/30/60 s (com divulgação sempre), página responsiva rastreável (`alpha_campaign=<id>`, integrada ao Analytics existente) e exports para YouTube Shorts, Instagram Reels, TikTok e Facebook. A mídia por IA (Agnes Image/Video, NVIDIA Cosmos via MCP já integrado) **só é gerada com custo-zero confirmado no provedor**; sem isso, o manifesto registra `blocked` e o editor local gratuito (narração, legendas, transições fade, endcard de CTA) produz o vídeo — nenhuma trava é contornada e licenças pendentes ficam explícitas no manifesto. O diagnóstico automatizado dessa trava (Agnes/NVIDIA, sem gerar nada) roda com `.venv/Scripts/python media_homologation.py diagnose`; o relatório completo da homologação — causa-raiz do `safe_to_generate=false`, docs oficiais e passos humanos exatos — está em `HOMOLOGATION_AI_VIDEO.md`. O servidor MCP usa contexto TLS explícito via truststore (loja do Windows, validação preservada), marcador de custo-zero com validade temporal, bloqueio de fallback pago e auditoria JSONL por geração.

## Web V0.6 (ambiente local no navegador)

App web local em português (`web_app/server.py`, stdlib `http.server` na venv do projeto, bind `127.0.0.1:8765`). O atalho **“Affiliate Alpha Lab”** da Área de Trabalho agora abre o servidor e o navegador — sem terminal, Codex ou OpenCode. A interface web (Dashboard + Affiliate Radar completos, Affiliate Intelligence funcional) fala com o mesmo backend/SQLite das versões anteriores via API JSON (`/api/...`): seleção de marketplace, pesquisa por termo (Mercado Livre oficial, token opcional) e por ID, cadastro manual, importação JSON/CSV, listagem com imagem/preço/comissão/avaliação/demanda/vendidos/link, filtros, histórico/evolução, conexões sem expor credenciais, exportação e envio ao Intelligence. Dados demonstrativos continuam separados e rotulados; nada é inventado. A interface Tk da V0.5 permanece no repositório (`desktop_app/`) como alternativa legada, mas o caminho suportado é a web. Para encerrar, use o botão **Encerrar servidor** no topo da página. Na tela Conexões (Radar) você pode salvar localmente seu **Partner Tag Amazon** (`affiliate_config.json`, fora do Git): os produtos Amazon passam a gerar automaticamente seu link de afiliado com `?tag=`. A tag sozinha não destrava preço via API — para isso a Creators API exige ainda Credential ID/Secret/Version de conta Associates aceita (com vendas qualificadas), conforme a doc oficial; e a comissão em R$ vem dos relatórios do Associates, não do catálogo.

## Próximo marco
Conectar uma fonte comercial autorizada e obter dados reais de produto/comissão; selecionar um produto, revisar criativo e divulgar via link rastreável permitido pelo programa; importar resultados oficiais e calcular lucro líquido após custos. Antes de escalar, validar atribuição, políticas de cada canal, autorização de imagens e claims, conciliação de estornos, orçamento e janela de conversão. Não pagar por geração até comprovar necessidade e orçamento.
