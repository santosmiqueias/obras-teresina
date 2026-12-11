/* Página do estado (index.html): mapa por município, ranking e busca. Depende de assets/comum.js. */
let EST = null, MUNS = [], mapa, camada, indicador = "alertas_10mil", rSortK = "alertas", rSortDir = -1, rTodos = false;

// escala sequencial validada (azul, 5 faixas); no tema escuro, valores maiores ficam mais claros
const RAMPA_CLARA = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0e3d7e"];
const RAMPA_ESCURA = ["#1757ac", "#2370cd", "#338ced", "#6aabf1", "#b6d5f8"];
const SEM_DADO = { claro: "#e4e2dc", escuro: "#2c2d32" };

const INDICADORES = {
  alertas_10mil: { rotulo: "Alertas por habitante", titulo: "Obras com alerta por 10 mil habitantes", desc: "Obras paralisadas, inacabadas ou com prazo vencido, proporcionais à população. Cinza: nenhuma obra com alerta.", fmt: v => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }), zeroSemDado: true },
  pct_rep: { rotulo: "% repassado", titulo: "% já repassado nos convênios em andamento", desc: "Quanto a União já transferiu do valor acordado nos convênios ainda em andamento no município. Cinza: sem convênio em andamento.", fmt: v => `${Math.round(v)}%` },
  obras_10mil: { rotulo: "Obras por habitante", titulo: "Obras federais por 10 mil habitantes", desc: "Quantidade de obras com recursos federais no município, proporcional à população.", fmt: v => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) },
  previsto_hab: { rotulo: "R$ por habitante", titulo: "Investimento federal previsto por habitante", desc: "Soma do valor previsto das obras do município dividida pela população (exclui valores simbólicos de R$ 0,01).", fmt: v => brl.format(v) },
};

function derivados(m) {
  const pop = m.populacao || 0;
  return {
    ...m,
    alertas_10mil: pop ? m.alertas / pop * 1e4 : null,
    obras_10mil: pop ? m.obras / pop * 1e4 : null,
    previsto_hab: pop ? m.previsto / pop : null,
    pct_rep: m.andamento_acordado > 0 ? Math.min(100, m.andamento_repassado / m.andamento_acordado * 100) : null,
  };
}

function valorInd(m) {
  const v = m[indicador];
  if (v == null) return null;
  if (INDICADORES[indicador].zeroSemDado && v === 0) return null;
  return v;
}

/** Limites por quantis (5 faixas) dos valores existentes. */
function faixas() {
  const vals = MUNS.map(valorInd).filter(v => v != null).sort((a, b) => a - b);
  if (!vals.length) return [];
  const q = p => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  return [q(0.2), q(0.4), q(0.6), q(0.8)];
}
function corDe(v, lim) {
  const r = isDark() ? RAMPA_ESCURA : RAMPA_CLARA;
  if (v == null) return isDark() ? SEM_DADO.escuro : SEM_DADO.claro;
  let i = 0; while (i < lim.length && v > lim[i]) i++;
  return r[i];
}

function renderLegenda(lim) {
  const ind = INDICADORES[indicador], r = isDark() ? RAMPA_ESCURA : RAMPA_CLARA;
  const vals = MUNS.map(valorInd).filter(v => v != null);
  const min = Math.min(...vals), max = Math.max(...vals);
  const limites = [min, ...lim, max];
  $("ind-titulo").textContent = ind.titulo;
  $("ind-desc").textContent = ind.desc;
  $("legenda").innerHTML = r.map((c, i) => `<div class="leg-faixa"><i style="background:${c}"></i><span>${ind.fmt(limites[i])} – ${ind.fmt(limites[i + 1])}</span></div>`).join("") +
    `<div class="leg-faixa"><i style="background:${isDark() ? SEM_DADO.escuro : SEM_DADO.claro}"></i><span>sem dado</span></div>`;
  const top = MUNS.filter(m => valorInd(m) != null).sort((a, b) => valorInd(b) - valorInd(a)).slice(0, 5);
  $("top-lista").innerHTML = top.map(m => `<li><a href="${paginaMunicipio(m.ibge)}">${esc(m.nome)}</a><span class="tabular">${ind.fmt(valorInd(m))}</span></li>`).join("");
}

function renderMapa() {
  const lim = faixas();
  renderLegenda(lim);
  if (!camada) return;
  camada.setStyle(f => {
    const m = EST._porIbge[f.properties.ibge];
    return { fillColor: corDe(m ? valorInd(m) : null, lim), fillOpacity: 1, color: css("--surface-1"), weight: 1 };
  });
}

function tooltipMun(m) {
  const ind = INDICADORES[indicador], v = valorInd(m);
  return `<b>${esc(m.nome)}</b><span class="muted">${ind.titulo}: <b>${v == null ? "sem dado" : ind.fmt(v)}</b><br>
    ${int.format(m.obras)} obras · ${int.format(m.alertas)} com alerta<br>
    ${m.andamento ? `${int.format(m.andamento)} convênios em andamento · ${pct(m.pct_rep)} repassado` : "sem convênio em andamento"}<br>
    ${int.format(m.populacao)} habitantes</span>`;
}

function iniciarMapa(geo) {
  mapa = L.map("mapa-pi", { zoomSnap: 0.25, scrollWheelZoom: false, attributionControl: true, zoomControl: true });
  mapa.attributionControl.setPrefix(false).addAttribution("Contornos: IBGE");
  mapa.on("click focus", () => mapa.scrollWheelZoom.enable());
  mapa.on("mouseout", () => mapa.scrollWheelZoom.disable());
  camada = L.geoJSON(geo, {
    onEachFeature: (f, layer) => {
      const m = EST._porIbge[f.properties.ibge];
      if (!m) return;
      layer.on({
        mouseover: e => { e.target.setStyle({ weight: 2.5, color: css("--text-primary") }); e.target.bringToFront(); },
        mousemove: e => showTip(e.originalEvent, tooltipMun(m)),
        mouseout: e => { renderMapa(); hideTip(); },
        click: () => { location.href = paginaMunicipio(m.ibge); },
      });
    },
  }).addTo(mapa);
  mapa.fitBounds(camada.getBounds(), { padding: [8, 8] });
  addEventListener("resize", () => { mapa.invalidateSize(); mapa.fitBounds(camada.getBounds(), { padding: [8, 8] }); });
  renderMapa();
}

function renderIndicadores() {
  $("indicadores").innerHTML = Object.entries(INDICADORES).map(([k, v]) =>
    `<button type="button" data-ind="${k}" aria-pressed="${k === indicador}">${v.rotulo}</button>`).join("");
  $("indicadores").querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
    indicador = b.dataset.ind;
    $("indicadores").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
    renderMapa();
  }));
}

// ---------- ranking ----------
function renderRanking() {
  const q = normaliza($("filtro-ranking").value);
  let rows = MUNS.filter(m => !q || normaliza(m.nome).includes(q));
  rows = [...rows].sort((a, b) => {
    const va = a[rSortK], vb = b[rSortK];
    if (va == null && vb == null) return 0; if (va == null) return 1; if (vb == null) return -1;
    return (typeof va === "number" ? va - vb : String(va).localeCompare(String(vb), "pt-BR")) * rSortDir;
  });
  linhasRanking = rows;
  document.querySelectorAll("#ranking th[data-k]").forEach(th => th.setAttribute("aria-sort", th.dataset.k === rSortK ? (rSortDir > 0 ? "ascending" : "descending") : "none"));
  const lim = rTodos || q ? rows.length : 25;
  $("r-tbody").innerHTML = rows.slice(0, lim).map(m => `
    <tr class="row" data-ibge="${m.ibge}" tabindex="0">
      <td class="nome"><div class="n"><a href="${paginaMunicipio(m.ibge)}">${esc(m.nome)}</a></div></td>
      <td class="num" data-label="População">${int.format(m.populacao)}</td>
      <td class="num" data-label="Obras">${int.format(m.obras)}</td>
      <td class="num" data-label="Com alerta">${m.alertas ? `<span class="pill ${m.paradas ? "bad" : "warn"}">${int.format(m.alertas)}</span>` : '<span class="nodata">0</span>'}</td>
      <td class="num" data-label="Alerta / 10 mil hab.">${m.alertas ? m.alertas_10mil.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) : '<span class="nodata">–</span>'}</td>
      <td class="num" data-label="Previsto">${m.previsto ? brlC.format(m.previsto) : '<span class="nodata">–</span>'}</td>
      <td class="num" data-label="Convênios">${m.acordado ? brlC.format(m.acordado) : '<span class="nodata">–</span>'}</td>
      <td data-label="Repassado (em andamento)">${m.pct_rep != null ? `<span class="bar-mini"><span class="meter"><i style="width:${m.pct_rep}%"></i></span><span class="tabular">${pct(m.pct_rep)}</span></span>` : '<span class="nodata">sem convênio em andamento</span>'}</td>
    </tr>`).join("");
  $("r-foot").hidden = rows.length <= lim;
  $("r-more").textContent = `Mostrar todos (${int.format(rows.length)})`;
  $("r-tbody").querySelectorAll("tr.row").forEach(tr => {
    const ir = () => { location.href = paginaMunicipio(tr.dataset.ibge); };
    tr.addEventListener("click", e => { if (!e.target.closest("a")) ir(); });
    tr.addEventListener("keydown", e => { if (e.key === "Enter") ir(); });
  });
}
let linhasRanking = [];
const COLS_RANKING = [["cod_ibge", m => m.ibge], ["municipio", m => m.nome], ["populacao_2022", m => m.populacao], ["obras", m => m.obras],
  ["em_execucao", m => m.em_execucao], ["concluidas", m => m.concluidas], ["paralisadas_ou_inacabadas", m => m.paradas], ["prazo_vencido", m => m.prazo_vencido],
  ["com_alerta", m => m.alertas], ["alertas_por_10mil_hab", m => m.alertas_10mil && +m.alertas_10mil.toFixed(2)], ["valor_previsto", m => m.previsto],
  ["valor_pago", m => m.pago], ["convenios_validos", m => m.convenios], ["convenios_acordado", m => m.acordado], ["convenios_repassado", m => m.repassado],
  ["convenios_em_andamento", m => m.andamento], ["pct_repassado_em_andamento", m => m.pct_rep && +m.pct_rep.toFixed(1)], ["em_andamento_sem_repasse", m => m.sem_repasse],
  ["pagina", m => new URL(paginaMunicipio(m.ibge), location.href).href]];

function baixarCSV(nome, colunas, linhas) {
  const cel = v => { if (v == null) return ""; const t = typeof v === "number" ? String(v).replace(".", ",") : String(v); return /[;"\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
  const csv = "﻿" + [colunas.map(c => c[0]).join(";"), ...linhas.map(l => colunas.map(c => cel(c[1](l))).join(";"))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  a.download = nome; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ---------- busca de cidade ----------
function iniciarBusca() {
  $("lista-cidades").innerHTML = MUNS.map(m => `<option value="${esc(m.nome)}">`).join("");
  const maiores = [...MUNS].sort((a, b) => b.populacao - a.populacao).slice(0, 6);
  $("atalhos").innerHTML = '<span>Maiores cidades:</span>' + maiores.map(m => `<a href="${paginaMunicipio(m.ibge)}">${esc(m.nome)}</a>`).join("");
  const ir = () => {
    const q = normaliza($("busca-cidade").value);
    if (!q) return;
    const exato = MUNS.find(m => normaliza(m.nome) === q);
    const parecidos = MUNS.filter(m => normaliza(m.nome).includes(q));
    const alvo = exato || (parecidos.length === 1 ? parecidos[0] : null);
    if (alvo) { location.href = paginaMunicipio(alvo.ibge); return; }
    $("busca-msg").innerHTML = parecidos.length
      ? `Você quis dizer: ${parecidos.slice(0, 6).map(m => `<a href="${paginaMunicipio(m.ibge)}">${esc(m.nome)}</a>`).join(", ")}?`
      : "Nenhum município do Piauí com esse nome.";
  };
  $("busca-form").addEventListener("submit", e => { e.preventDefault(); ir(); });
  $("busca-cidade").addEventListener("change", () => { if (MUNS.some(m => normaliza(m.nome) === normaliza($("busca-cidade").value))) ir(); });
}

// ---------- início ----------
Promise.all([fetch("dados/estado.json").then(r => r.json()), fetch("geo/municipios_pi.json").then(r => r.json())]).then(([e, geo]) => {
  EST = e;
  MUNS = e.municipios.map(derivados);
  EST._porIbge = Object.fromEntries(MUNS.map(m => [m.ibge, m]));
  const t = e.totais, est = derivados(e.estadual);
  document.querySelectorAll(".skeleton").forEach(x => x.classList.remove("skeleton"));
  $("headline").innerHTML = `<em>${int.format(t.alertas)} obras federais</em> no Piauí estão paradas ou com o prazo vencido`;
  $("lede").innerHTML = `Juntas, somam <b>${brlC.format(t.previsto_alerta)}</b> em investimento previsto. O painel acompanha <b>${int.format(t.obras)} obras</b> com recursos federais nos <b>224 municípios</b> e <b>${brlC.format(t.acordado)}</b> em convênios da União, dos quais ${pct(t.acordado ? t.repassado / t.acordado * 100 : 0)} já foram repassados.`;
  const atual = `Obrasgov.br atualizado em ${dataBR(e.data_atualizacao_base)} · Portal da Transparência: arquivo de ${dataBR((e.arquivo_portal || "").replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3"))}`;
  $("meta").innerHTML = `<span>${atual}</span><a href="#metodologia">Como ler estes dados</a>`;
  $("foot-meta").textContent = atual;

  $("t-obras").textContent = int.format(t.obras);
  $("t-obras-n").textContent = `${int.format(t.em_execucao)} em execução · ${int.format(t.concluidas)} concluídas`;
  $("t-prev").textContent = brlC.format(t.previsto);
  $("t-prev-n").textContent = "soma das obras com valor informado";
  $("t-rep").textContent = brlC.format(t.repassado);
  $("t-rep-m").style.width = `${t.acordado ? t.repassado / t.acordado * 100 : 0}%`;
  $("t-rep-n").textContent = `${pct(t.acordado ? t.repassado / t.acordado * 100 : 0)} de ${brlC.format(t.acordado)} acordados · ${int.format(t.sem_repasse)} convênios em andamento ainda sem repasse`;
  $("t-alerta").textContent = int.format(t.alertas);

  $("estadual-nums").innerHTML = `<div><b class="tabular">${int.format(est.obras)}</b><span>obras</span></div><div><b class="tabular">${int.format(est.alertas)}</b><span>com alerta</span></div>
    <div><b class="tabular">${brlC.format(est.acordado)}</b><span>em convênios</span></div><div><b class="tabular">${pct(est.acordado ? est.repassado / est.acordado * 100 : 0)}</b><span>repassado</span></div>`;

  renderIndicadores();
  iniciarBusca();
  if (window.L) iniciarMapa(geo); else $("mapa-pi").innerHTML = '<p class="empty">Não foi possível carregar o mapa.</p>';
  renderRanking();
  $("filtro-ranking").addEventListener("input", renderRanking);
  document.querySelectorAll("#ranking th[data-k]").forEach(th => th.addEventListener("click", () => {
    if (rSortK === th.dataset.k) rSortDir *= -1; else { rSortK = th.dataset.k; rSortDir = th.dataset.k === "nome" ? 1 : -1; }
    renderRanking();
  }));
  $("r-more").addEventListener("click", () => { rTodos = true; renderRanking(); });
  $("csv-ranking").addEventListener("click", () => baixarCSV("municipios-piaui.csv", COLS_RANKING, linhasRanking));
  $("theme").addEventListener("click", () => setTimeout(renderMapa, 0));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", renderMapa);
}).catch(err => { $("lede").textContent = "Erro ao carregar os dados: " + err.message; });
