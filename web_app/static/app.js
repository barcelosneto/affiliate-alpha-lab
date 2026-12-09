"use strict";
const $ = (s) => document.querySelector(s);
const SHORT = {amazon:"Amazon", mercadolivre:"Mercado Livre", shopee:"Shopee", hotmart:"Hotmart", kiwify:"Kiwify"};
const moneyFmt = new Intl.NumberFormat("pt-BR", {style:"currency", currency:"BRL"});
let currentProducts = [], searchRows = [], rankedRows = [], top5Candidates = [], selectedProduct = null;

function brl(cents){ return cents===null||cents===undefined ? "—" : moneyFmt.format(cents/100); }
function num(v){ return v===null||v===undefined ? "—" : String(v); }
function effCommission(o){
  if(o.commission_cents_brl!==null && o.commission_cents_brl!==undefined) return o.commission_cents_brl;
  if(o.commission_percent!==null && o.commission_percent!==undefined && o.price_cents_brl!==null && o.price_cents_brl!==undefined)
    return Math.round(o.commission_percent*o.price_cents_brl);
  return null;
}
function setStatus(msg, isError=false){
  const pill=$("#statusPill"), banner=$("#banner");
  pill.textContent=msg;
  banner.classList.toggle("hidden", !isError);
  if(isError) banner.textContent=msg;
}
async function api(path, opts={}){
  const res = await fetch(path, {headers:{"Content-Type":"application/json"}, ...opts});
  const text = await res.text();
  let data=null; try{ data=JSON.parse(text); }catch(e){}
  if(!res.ok) throw new Error((data&&data.error)||`HTTP ${res.status}`);
  return data;
}
function parseBrlToCents(text){
  text=(text||"").trim().replace(/\s/g,"").replace("R$","");
  if(!text) return null;
  if(text.includes(",")) text=text.replace(/\./g,"").replace(",",".");
  const v=parseFloat(text); if(Number.isNaN(v)) throw new Error(`Valor inválido: ${text}`);
  return Math.round(v*100);
}
function parseNum(text){ text=(text||"").trim(); return text ? parseFloat(text.replace(",",".")) : null; }
function parseIntOrNull(text){ text=(text||"").trim(); return text ? parseInt(text,10) : null; }

// ---------------- navegação ----------------
document.querySelectorAll("#nav button").forEach(btn=>{
  btn.addEventListener("click", ()=>{
    document.querySelectorAll("#nav button").forEach(b=>b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".page").forEach(p=>p.classList.add("hidden"));
    $("#page-"+btn.dataset.page).classList.remove("hidden");
    $("#pageTitle").textContent=btn.textContent.trim();
    if(btn.dataset.page==="intelligence"){ loadPremises(); calcRanking(); }
  });
});

// ---------------- dashboard ----------------
function drawChart(bySource){
  const canvas=$("#chart"), ctx=canvas.getContext("2d");
  const W=canvas.width, H=canvas.height;
  ctx.clearRect(0,0,W,H);
  const sources=Object.keys(SHORT);
  const maxv=Math.max(1,...sources.map(s=>((bySource[s]||{}).real||0)+((bySource[s]||{}).demo||0)));
  const baseY=H-38, slot=W/sources.length;
  ctx.strokeStyle="#c6d2df"; ctx.beginPath(); ctx.moveTo(10,baseY); ctx.lineTo(W-10,baseY); ctx.stroke();
  sources.forEach((s,i)=>{
    const c=bySource[s]||{real:0,demo:0};
    const x=i*slot+slot*0.16, bw=slot*0.26;
    const rh=(H-80)*c.real/maxv, dh=(H-80)*c.demo/maxv;
    ctx.fillStyle="#14957f"; ctx.fillRect(x,baseY-rh,bw,rh);
    ctx.fillStyle="#9db2c8"; ctx.fillRect(x+bw+4,baseY-dh,bw,dh);
    ctx.fillStyle="#0b6e5e"; ctx.font="bold 13px sans-serif"; ctx.textAlign="center";
    ctx.fillText(String(c.real), x+bw/2, baseY-rh-6);
    ctx.fillStyle="#66788c"; ctx.fillText(String(c.demo), x+bw+4+bw/2, baseY-dh-6);
    ctx.fillStyle="#33475e"; ctx.fillText(SHORT[s], x+bw+2, baseY+18);
  });
}
async function loadDashboard(){
  const d=await api("/api/dashboard");
  $("#cardReal").textContent=d.real_count;
  $("#cardDemo").textContent=d.demo_count;
  $("#cardSources").textContent=`${d.configured_sources}/${d.sources_total}`;
  $("#cardBest").textContent=brl(d.best_commission_cents);
  $("#cardBestName").textContent=d.best_commission_product||"sem comissão real observada";
  const lines=[
    `Última coleta: ${d.last_collected_at?d.last_collected_at.slice(0,10):"—"}`,
    `Candidatos elegíveis (reais): ${d.eligible_real_count}`,
    `Premissas (premissas.json): ${d.assumptions_file_used?"em uso":"não encontradas — lucro projetado indisponível"}`,
    `Campanhas no núcleo: ${d.core_campaigns} | Eventos: ${d.core_events}`,"","Fontes:",
    ...Object.keys(SHORT).map(s=>`• ${SHORT[s]}: ${(d.by_source[s]||{}).real||0} real(is), ${(d.by_source[s]||{}).demo||0} demo`)
  ];
  $("#dashInfo").textContent=lines.join("\n");
  drawChart(d.by_source);
  const a=$("#metricAnalytics"); if(a) a.textContent=`Campanhas registradas: ${d.core_campaigns} | Eventos: ${d.core_events}`;
}
async function refreshPanel(){
  await loadDashboard(); await loadProducts();
  const d=await api("/api/dashboard");
  setStatus(`Painel atualizado às ${new Date().toLocaleTimeString("pt-BR")} — ${d.real_count} produto(s) real(is), ${d.demo_count} demonstrativo(s).`);
}

// ---------------- radar: listagem ----------------
function currentFilters(){
  return {
    source: $("#fSource").value||null,
    kind: $("#fKind").value||null,
    data_kind: $("#fData").value||null,
    q: $("#fQuery").value.trim(),
    min_price: parseBrlToCents($("#fMinPrice").value),
    max_price: parseBrlToCents($("#fMaxPrice").value),
    min_demand: parseIntOrNull($("#fMinDemand").value),
    min_commission: parseBrlToCents($("#fMinCommission").value),
  };
}
async function loadProducts(){
  selectedProduct=null; $("#btnSetCommission").disabled=true;
  const f=currentFilters();
  const qs=new URLSearchParams();
  Object.entries(f).forEach(([k,v])=>{ if(v!==null&&v!==""&&v!==undefined) qs.set(k,String(v)); });
  currentProducts=await api(`/api/products?${qs}`);
  const body=$("#productRows"); body.innerHTML="";
  currentProducts.forEach((o,i)=>{
    const tr=document.createElement("tr"); tr.dataset.idx=i;
    const thumb=o.image_url?`<img class="thumb" src="${o.image_url}" alt="" loading="lazy" onerror="this.style.display='none'">`:"—";
    const rating=o.rating===null||o.rating===undefined?"—":(o.reviews_count===null||o.reviews_count===undefined?`${o.rating}`:`${o.rating} (${o.reviews_count})`);
    tr.innerHTML=`<td><input type="checkbox" class="row-check" data-idx="${i}"></td><td>${SHORT[o.source]||o.source}</td>
      <td>${thumb} ${escapeHtml(o.name)}</td><td>${o.product_kind==="physical"?"Físico":o.product_kind==="digital"?"Digital":"—"}</td>
      <td>${brl(o.price_cents_brl)}</td><td>${brl(effCommission(o))}</td><td>${rating}</td>
      <td>${num(o.demand_signal)}</td><td>${num(o.sold_quantity)}</td>
      <td>${o.available===true?"sim":o.available===false?"não":"—"}</td><td>${(o.collected_at||"").slice(0,10)}</td>
      <td><span class="badge ${o.data_kind}">${o.data_kind==="real"?"Real":"Demonstrativo"}</span></td>
      <td>${(o.affiliate_url_generated||o.affiliate_url||o.url)?`<a href="${o.affiliate_url_generated||o.affiliate_url||o.url}" target="_blank" rel="noopener sponsored">Abrir${o.affiliate_url_generated?" (afiliado)":""}</a>`:"—"}</td>`;
    body.appendChild(tr);
  });
  $("#productsCount").textContent=`${currentProducts.length} produto(s) exibido(s).`;
}
function escapeHtml(s){ const d=document.createElement("div"); d.textContent=s??""; return d.innerHTML; }

async function selectProduct(o){
  selectedProduct=o;
  $("#btnSetCommission").disabled=false;
  document.querySelectorAll("#productRows tr").forEach(tr=>tr.classList.toggle("selected", currentProducts[+tr.dataset.idx]===o));
  const img=$("#detailImg");
  img.onerror=()=>img.classList.add("hidden");
  if(o.image_url){ img.src=o.image_url; img.classList.remove("hidden"); } else img.classList.add("hidden");
  $("#detailEmpty").classList.toggle("hidden", !!o.url);
  const comm=effCommission(o);
  $("#detailInfo").innerHTML=`
    <p><strong>${escapeHtml(o.name)}</strong><br>
    Fonte: ${SHORT[o.source]||o.source} (${escapeHtml(o.source_product_id)}) · ${o.data_kind==="real"?"Real":"Demonstrativo"}<br>
    Preço: ${brl(o.price_cents_brl)}<br>
    Comissão disponível: ${brl(comm)}<br>
    Avaliação: ${num(o.rating)} (${num(o.reviews_count)} avaliações) · Vendidos: ${num(o.sold_quantity)} · Demanda: ${num(o.demand_signal)}<br>
    Disponível: ${o.available===true?"sim":o.available===false?"não":"não informada"}<br>
    ${o.benefit?`Benefício informado: ${escapeHtml(o.benefit)}<br>`:""}
    Link original: ${o.url?`<a href="${o.url}" target="_blank" rel="noopener">${escapeHtml(o.url)}</a>`:"não informado"}
    ${o.commission_evidence?`<br>Evidência da comissão: ${escapeHtml(o.commission_evidence)}`:""}
    ${o.affiliate_url_generated?`<br>Seu link de afiliado Amazon: <a href="${o.affiliate_url_generated}" target="_blank" rel="noopener sponsored">${escapeHtml(o.affiliate_url_generated)}</a>`:""}</p>`;
  try{
    const h=await api(`/api/products/${encodeURIComponent(o.source)}/${encodeURIComponent(o.source_product_id)}/history`);
    $("#historyRows").innerHTML=h.history.map(x=>`<tr><td>${(x.collected_at||"").slice(0,10)}</td><td>${brl(x.price_cents_brl)}</td><td>${brl(effCommission(x))}</td><td>${num(x.rating)}</td><td>${x.available===true?"sim":x.available===false?"não":"—"}</td></tr>`).join("");
    const ev=h.evolution;
    $("#evoInfo").textContent=`Snapshots: ${ev.snapshots} | Preço: ${brl(ev.price_cents_brl.first)} → ${brl(ev.price_cents_brl.last)} | Comissão: ${brl(ev.commission_cents_brl.first)} → ${brl(ev.commission_cents_brl.last)} | Mudanças de disponibilidade: ${ev.available_transitions}`;
  }catch(e){ setStatus(`Erro no histórico: ${e.message}`, true); }
}

// ---------------- radar: busca ----------------
async function doSearch(){
  const term=$("#searchTerm").value.trim();
  if(!term){ setStatus("Digite um termo de busca.", true); return; }
  const source=$("#fSource").value||"mercadolivre";
  const rows=await api("/api/products/search",{method:"POST",body:JSON.stringify({source,query:term,limit:20})});
  searchRows=[...rows].sort((a,b)=>((b.sold_quantity??-1)-(a.sold_quantity??-1)));
  $("#searchPanel").classList.remove("hidden");
  $("#searchMeta").textContent=`— ${searchRows.length} resultado(s) de ${SHORT[source]||source}, ordenados por vendidos`;
  $("#searchRows").innerHTML=searchRows.map((o,i)=>`<tr data-idx="${i}">
    <td><input type="checkbox" class="search-check" data-idx="${i}"></td>
    <td>${o.image_url?`<img class="thumb" src="${o.image_url}" loading="lazy" onerror="this.style.display='none'"> `:""}${escapeHtml(o.name)}</td>
    <td>${brl(o.price_cents_brl)}</td><td>${num(o.sold_quantity)}</td>
    <td>${o.rating===null||o.rating===undefined?"—":(o.reviews_count===null||o.reviews_count===undefined?`${o.rating}`:`${o.rating} (${o.reviews_count})`)}</td>
    <td>${brl(effCommission(o))}</td>
    <td>${o.url?`<a href="${o.url}" target="_blank" rel="noopener">Abrir</a>`:"—"}</td></tr>`).join("");
  setStatus(`${searchRows.length} resultado(s) encontrado(s). Selecione e salve no banco.`);
}
async function saveSearchSelected(){
  const picked=[...document.querySelectorAll(".search-check:checked")].map(c=>searchRows[+c.dataset.idx]);
  if(!picked.length){ setStatus("Selecione ao menos um resultado para salvar.", true); return; }
  const r=await api("/api/products/save-search",{method:"POST",body:JSON.stringify({observations:picked})});
  setStatus(`Salvos no banco: ${r.saved} produto(s).`);
  await loadProducts(); await loadDashboard();
}
async function fetchMlId(){
  const id=$("#mlId").value.trim();
  if(!id){ setStatus("Informe o ID do Mercado Livre.", true); return; }
  const o=await api("/api/products/fetch-ml",{method:"POST",body:JSON.stringify({item_id:id})});
  setStatus(`Produto importado: ${o.name}`);
  await loadProducts(); await loadDashboard();
}

// ---------------- radar: importar/exportar ----------------
async function importJsonFile(ev){
  const file=ev.target.files[0]; if(!file) return;
  const payload=JSON.parse(await file.text());
  const source=$("#fSource").value||null;
  const r=await api("/api/import-json",{method:"POST",body:JSON.stringify({payload,source})});
  let msg=`Importados: ${r.imported} (fonte ${r.source}).`;
  if(r.errors&&r.errors.length) msg+=" Erros: "+r.errors.join("; ");
  setStatus(msg, r.imported===0);
  await loadProducts(); await loadDashboard();
}
async function importCsvFile(ev){
  const file=ev.target.files[0]; if(!file) return;
  const content=await file.text();
  const r=await api("/api/import-csv",{method:"POST",body:JSON.stringify({content})});
  setStatus(`CSV do núcleo importado: ${r.imported} produto(s).`);
  await loadDashboard();
}
function download(filename, text, mime="text/plain"){
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([text],{type:mime})); a.download=filename; a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href), 2000);
}
function exportCsv(){
  const head=["source","source_product_id","name","product_kind","data_kind","price_cents_brl","commission_cents_brl","commission_percent","rating","reviews_count","demand_signal","sold_quantity","available","url","collected_at"];
  const esc=v=>`"${String(v??"").replaceAll('"','""')}"`;
  const rows=[head.join(","),...currentProducts.map(o=>head.map(k=>esc(o[k])).join(","))];
  download("produtos-radar.csv", rows.join("\n"), "text/csv"); setStatus(`CSV exportado: ${currentProducts.length} produto(s).`);
}
function exportJson(){ download("produtos-radar.json", JSON.stringify(currentProducts,null,2), "application/json"); setStatus(`JSON exportado: ${currentProducts.length} produto(s).`); }

async function sendSelectedToIntelligence(){
  const picked=[...document.querySelectorAll(".row-check:checked")].map(c=>currentProducts[+c.dataset.idx]);
  if(!picked.length){ setStatus("Selecione ao menos um produto na lista.", true); return; }
  const r=await api("/api/intelligence/send-selection",{method:"POST",body:JSON.stringify({keys:picked.map(o=>[o.source,o.source_product_id])})});
  setStatus(`${r.count} produto(s) enviados ao Intelligence (${r.path}).`);
}

// ---------------- radar: cadastro manual ----------------
function collectManualForm(){
  return {
    source: $("#mSource").value, source_product_id: $("#mId").value.trim(), name: $("#mName").value.trim(),
    product_kind: $("#mKind").value, data_kind: $("#mDataKind").value,
    benefit: $("#mBenefit").value.trim(), url: $("#mUrl").value.trim()||null,
    affiliate_url: $("#mAffiliate").value.trim()||null, image_url: $("#mImage").value.trim()||null,
    available: $("#mAvailable").checked,
    price_brl: parseNum($("#mPrice").value), commission_brl: parseNum($("#mCommissionBrl").value),
    commission_percent: parseNum($("#mCommissionPct").value), rating: parseNum($("#mRating").value),
    reviews_count: parseIntOrNull($("#mReviews").value), demand_signal: parseIntOrNull($("#mDemand").value),
  };
}

// ---------------- comissão do produto ----------------
$("#btnSetCommission").addEventListener("click", ()=>{
  if(!selectedProduct) return;
  $("#commissionProduct").textContent=`${selectedProduct.name} (${selectedProduct.source}:${selectedProduct.source_product_id})`;
  $("#cFixed").value=""; $("#cPercent").value=""; $("#cEvidence").value="";
  $("#commissionDialog").showModal();
});
$("#cCancel").addEventListener("click", ()=>$("#commissionDialog").close());
$("#commissionForm").addEventListener("submit", async ev=>{
  ev.preventDefault();
  const fixed=parseNum($("#cFixed").value), percent=parseNum($("#cPercent").value);
  if((fixed===null)===(percent===null)){ setStatus("Informe exatamente um valor: comissão fixa (R$) ou percentual (%).", true); return; }
  try{
    const o=await api("/api/products/commission",{method:"POST",body:JSON.stringify({
      source:selectedProduct.source, product_id:selectedProduct.source_product_id,
      commission_brl:fixed, commission_percent:percent, evidence:$("#cEvidence").value.trim()})});
    $("#commissionDialog").close();
    setStatus(`Comissão registrada para ${o.name}: ${brl(effCommission(o))} por venda.`);
    await loadProducts(); await loadDashboard();
    const again=currentProducts.find(x=>x.source===o.source&&x.source_product_id===o.source_product_id);
    if(again) await selectProduct(again);
  }catch(e){ setStatus(`Erro: ${e.message}`,true); }
});

// ---------------- conexões ----------------
async function openConnections(){
  const rows=await api("/api/sources");
  try{ const cfg=await api("/api/config/amazon-tag"); $("#amazonTag").value=cfg.tag||""; }catch(e){}
  $("#connRows").innerHTML=rows.map(s=>`<tr><td>${SHORT[s.source]||s.source}</td><td>${s.configured?"Sim":"Não"}</td>
    <td>${s.env_present.join(", ")||"—"}</td><td>${s.env_missing.join(", ")||"—"}</td><td>${s.live_fetch}</td></tr>`).join("");
  $("#connGuidance").textContent=rows.map(s=>`${SHORT[s.source]||s.source}: ${s.notes}`).join("\n")+
    "\nMercado Livre: crie um app gratuito em developers.mercadolibre.com.br e configure o token pela variável MERCADOLIBRE_ACCESS_TOKEN ou rodando configure_ml_token.py na pasta do projeto (Credential Manager, entrada mascarada). Sem token, busca/item retornam 403.";
  $("#connDialog").showModal();
}

// ---------------- intelligence ----------------
async function loadPremises(){
  const raw=await api("/api/intelligence/premissas");
  const d=raw.default||{};
  const set=(sel,v)=>{ $(sel).value=v===undefined||v===null?"":String(v); };
  set("#pViews", d.expected_views??"");
  const pct=v=>v===undefined||v===null?"":String(Math.round((v<=1?v*100:v)*100)/100).replace(".",",");
  set("#pCtr", pct(d.ctr)); set("#pCvr", pct(d.cvr)); set("#pApproval", pct(d.approval));
  set("#pCost", d.production_cost_brl??"");
}
async function savePremisesAndCalc(){
  const pctVal=s=>{ const v=parseNum(s); return v===null?null:v/100; };
  const body={default:{}};
  const views=parseIntOrNull($("#pViews").value); if(views!==null) body.default.expected_views=views;
  const ctr=pctVal($("#pCtr").value); if(ctr!==null) body.default.ctr=ctr;
  const cvr=pctVal($("#pCvr").value); if(cvr!==null) body.default.cvr=cvr;
  const ap=pctVal($("#pApproval").value); if(ap!==null) body.default.approval=ap;
  const cost=parseNum($("#pCost").value); if(cost!==null) body.default.production_cost_brl=cost;
  await api("/api/intelligence/premissas",{method:"POST",body:JSON.stringify(body)});
  setStatus("Premissas salvas em premissas.json (estimativas do operador).");
  await calcRanking();
}
async function calcRanking(){
  const include=$("#intelIncludeDemo").checked;
  rankedRows=await api(`/api/intelligence/ranking?include_demo=${include?1:0}`);
  const q=$("#intelQuery").value.trim().toLowerCase();
  const shown=rankedRows.filter(r=>(!$("#intelOnlyEligible").checked||r.eligible)&&(!q||r.name.toLowerCase().includes(q)));
  $("#rankingRows").innerHTML=shown.map(r=>`<tr data-key="${r.key}"><td>${r.position}</td><td>${escapeHtml(r.name)}</td>
    <td>${SHORT[r.source]||r.source}</td><td><span class="badge ${r.data_kind}">${r.data_kind==="real"?"Real":"Demonstrativo"}</span></td>
    <td>${brl(r.gross_commission_per_sale_cents)}</td><td>${brl(r.expected_net_cents)}</td><td>${brl(r.stress_net_cents)}</td>
    <td>${r.audiovisual.score}</td><td>${r.eligible?"sim":"não"}</td></tr>`).join("");
  const top5=await api("/api/intelligence/top5");
  top5Candidates=top5.candidates||[];
  $("#top5Rows").innerHTML=top5Candidates.map((c,i)=>`<tr><td>${i+1}</td><td>${escapeHtml(c.name)}</td>
    <td>${brl(c.gross_commission_per_sale_cents)}</td><td>${brl(c.stress_net_cents)}</td><td>${c.audiovisual.score}</td></tr>`).join("");
  const eligible=rankedRows.filter(r=>r.eligible).length;
  $("#intelSummary").textContent=`Produtos ranqueados: ${rankedRows.length} | Elegíveis: ${eligible} | Exibidos: ${shown.length} | Premissas: ${Object.keys(await api("/api/intelligence/premissas")).length?"premissas.json em uso":"não definidas (lucro projetado indisponível)"}`;
  setStatus(`Ranking calculado: ${shown.length} produto(s) exibido(s).`);
}
function intelSelected(){
  const tr=document.querySelector("#rankingRows tr.selected");
  return tr?rankedRows.find(r=>r.key===tr.dataset.key):null;
}
async function generateBrief(){
  const r=intelSelected();
  if(!r){ setStatus("Selecione um produto no ranking primeiro.", true); return; }
  const d=await api("/api/intelligence/brief",{method:"POST",body:JSON.stringify({source:r.source,product_id:r.source_product_id})});
  download(`briefing-${r.key.replace(":","-")}.md`, d.markdown, "text/markdown");
  setStatus("Briefing gerado e baixado.");
}
async function saveTop5(){
  if(!top5Candidates.length){ setStatus("Calcule o ranking primeiro — nenhum candidato disponível.", true); return; }
  const r=await api("/api/intelligence/send-selection",{method:"POST",body:JSON.stringify({keys:top5Candidates.map(c=>[c.source,c.source_product_id])})});
  setStatus(`${r.count} candidato(s) do Top 5 salvos (${r.path}).`);
}

// ---------------- ligações ----------------
$("#btnDashRefresh").addEventListener("click", ()=>refreshPanel().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnSearch").addEventListener("click", ()=>doSearch().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnFetchMl").addEventListener("click", ()=>fetchMlId().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnSaveSearch").addEventListener("click", ()=>saveSearchSelected().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnCloseSearch").addEventListener("click", ()=>$("#searchPanel").classList.add("hidden"));
$("#btnRefreshRadar").addEventListener("click", ()=>loadProducts().then(()=>setStatus(`Lista atualizada: ${currentProducts.length} produto(s).`)).catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnClearFilters").addEventListener("click", ()=>{
  ["#fSource","#fKind","#fData"].forEach(s=>$(s).value="");
  ["#fQuery","#fMinPrice","#fMaxPrice","#fMinDemand","#fMinCommission","#mlId","#searchTerm"].forEach(s=>$(s).value="");
  loadProducts().catch(e=>setStatus(`Erro: ${e.message}`,true));
});
["#fSource","#fKind","#fData","#fQuery"].forEach(s=>$(s).addEventListener("change", ()=>loadProducts().catch(e=>setStatus(`Erro: ${e.message}`,true))));
$("#fileJson").addEventListener("change", ev=>importJsonFile(ev).catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#fileCsv").addEventListener("change", ev=>importCsvFile(ev).catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnExportCsv").addEventListener("click", exportCsv);
$("#btnExportJson").addEventListener("click", exportJson);
$("#btnSendIntel").addEventListener("click", ()=>sendSelectedToIntelligence().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnConnections").addEventListener("click", ()=>openConnections().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#connClose").addEventListener("click", ()=>$("#connDialog").close());
$("#btnSaveTag").addEventListener("click", async ()=>{
  try{
    const r=await api("/api/config/amazon-tag",{method:"POST",body:JSON.stringify({tag:$("#amazonTag").value.trim()})});
    setStatus(`Partner Tag Amazon salvo: ${r.tag}. Links de afiliado serão gerados nos produtos Amazon.`);
    await loadProducts();
  }catch(e){ setStatus(`Erro: ${e.message}`,true); }
});
$("#btnManual").addEventListener("click", ()=>$("#manualDialog").showModal());
$("#mCancel").addEventListener("click", ()=>$("#manualDialog").close());
$("#manualForm").addEventListener("submit", async ev=>{
  ev.preventDefault();
  try{
    const o=await api("/api/products/manual",{method:"POST",body:JSON.stringify({form:collectManualForm()})});
    $("#manualDialog").close();
    setStatus(`Produto cadastrado: ${o.name}`);
    await loadProducts(); await loadDashboard();
  }catch(e){ setStatus(`Erro: ${e.message}`,true); }
});
$("#productRows").addEventListener("click", ev=>{
  if(ev.target.closest("a,input")) return;
  const tr=ev.target.closest("tr[data-idx]"); if(!tr) return;
  selectProduct(currentProducts[+tr.dataset.idx]).catch(e=>setStatus(`Erro: ${e.message}`,true));
});
$("#btnSavePremises").addEventListener("click", ()=>savePremisesAndCalc().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnCalcRanking").addEventListener("click", ()=>calcRanking().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#intelOnlyEligible").addEventListener("change", ()=>calcRanking().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#intelIncludeDemo").addEventListener("change", ()=>calcRanking().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#rankingRows").addEventListener("click", ev=>{
  const tr=ev.target.closest("tr[data-key]"); if(!tr) return;
  document.querySelectorAll("#rankingRows tr").forEach(x=>x.classList.remove("selected"));
  tr.classList.add("selected");
  const r=rankedRows.find(x=>x.key===tr.dataset.key); if(!r) return;
  $("#intelDetails").textContent=`${r.name} (${r.key})\nComissão/venda: ${brl(r.gross_commission_per_sale_cents)} | Esperado: ${brl(r.expected_net_cents)} | Estresse: ${brl(r.stress_net_cents)}\nAudiovisual: ${r.audiovisual.score} (confiança ${r.audiovisual.confidence}, forte: ${r.audiovisual.strong?"sim":"não"})\nComponentes: ${JSON.stringify(r.audiovisual.components)}\nMotivos/lacunas: ${r.reasons.length?r.reasons.join("; "):"nenhum"}`;
});
$("#btnBrief").addEventListener("click", ()=>generateBrief().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnSaveTop5").addEventListener("click", ()=>saveTop5().catch(e=>setStatus(`Erro: ${e.message}`,true)));
$("#btnShutdown").addEventListener("click", async ()=>{
  if(!confirm("Encerrar o servidor local do Affiliate Alpha Lab?")) return;
  try{ await api("/api/shutdown",{method:"POST",body:"{}"}); }catch(e){}
  setStatus("Servidor encerrando… você já pode fechar esta aba.");
});

loadDashboard().then(loadProducts).then(()=>setStatus("Pronto.")).catch(e=>setStatus(`Erro: ${e.message}`,true));
