"use strict";

const LEAGUES = { SP1: "LaLiga", E0: "Premier League" };
const SOURCES = [...Object.keys(LEAGUES), "NBA"];
const VIEWS = [...SOURCES, "perf"];
const SIDE_TEXT = { home: "local", away: "visitante" };
const OUTCOME_LABEL = { home: "1", draw: "X", away: "2" };
const OUTCOME_TEXT = { home: "victoria local", draw: "empate", away: "victoria visitante" };

const state = { data: {}, summary: null, perfScope: "ALL", chart: null };

// ------------------------------------------------------------------ utilidades

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const pct = (p, digits = 0) => (p == null ? "–" : `${(p * 100).toFixed(digits).replace(".", ",")} %`);
const pp = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(1).replace(".", ",")} pp`);
const num = (v, d = 4) => (v == null ? "–" : v.toFixed(d).replace(".", ","));
const seasonLabel = (s) => (typeof s === "number" ? `${s}/${String(s + 1).slice(2)}` : `20${s.slice(0, 2)}/${s.slice(2)}`);
const signed = (v, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d).replace(".", ",")}`);

function formatTipoff(iso) {
  const d = new Date(iso);
  return d.toLocaleString("es-ES", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function formatDate(iso, time) {
  const d = new Date(`${iso}T00:00:00`);
  const txt = d.toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short" });
  return time ? `${txt} · ${time}` : txt;
}

async function fetchJSON(path) {
  const res = await fetch(path, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

// ------------------------------------------------------------------ partidos

function bar(p) {
  const seg = (cls, v) => {
    const w = Math.max(0, v * 100);
    return `<span class="${cls}" style="width:${w}%">${w >= 12 ? Math.round(w) : ""}</span>`;
  };
  return `<div class="bar" role="img" aria-label="1 ${pct(p.home)}, X ${pct(p.draw)}, 2 ${pct(p.away)}">` +
    seg("h", p.home) + seg("d", p.draw) + seg("a", p.away) + "</div>";
}

function matchCard(m) {
  const flag = m.flag;
  const fair = m.bet365?.fair_prob;
  const badge = flag
    ? `<span class="badge" title="El modelo da ${pp(m.value[flag])} más que Bet365 sin margen">Diferencia en ${OUTCOME_LABEL[flag]}: ${pp(m.value[flag])}</span>`
    : "";
  const values = m.value
    ? `<div class="values">Modelo − Bet365: ` +
      ["home", "draw", "away"].map((k) =>
        `${OUTCOME_LABEL[k]} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      `</div>`
    : `<div class="values">Sin cuotas de Bet365 para este partido.</div>`;
  return `
    <article class="card${flag ? " flagged" : ""}">
      <div class="card-top"><span class="muted small">${esc(formatDate(m.date, m.time))}</span>${badge}</div>
      <div class="teams">${esc(m.home)}<span class="vs">vs</span>${esc(m.away)}</div>
      <div class="prob-row"><span class="label">Modelo</span>${bar(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Bet365*</span>${bar(fair)}</div>` : ""}
      <div class="facts">
        <div>Goles esp.<b>${num(m.model.xg_home, 2)} – ${num(m.model.xg_away, 2)}</b></div>
        <div>Marcador<b>${esc(m.model.top_score)}</b></div>
        <div>Más de 2,5<b>${pct(m.model.over25)}</b>${fair?.over25 != null ? `<span class="muted">B365 ${pct(fair.over25)}</span>` : ""}</div>
      </div>
      ${values}
    </article>`;
}

function recentTable(rows) {
  if (!rows.length) return `<p class="empty">Todavía no hay partidos de esta temporada evaluados.</p>`;
  const body = rows.map((m) => {
    const o = m.result.outcome;
    const pm = m.model[o];
    const pb = m.bet365?.fair_prob?.[o];
    const better = pb == null ? "" : pm > pb ? "modelo" : "bet365";
    return `<tr>
      <td>${esc(formatDate(m.date))}</td>
      <td>${esc(m.home)} – ${esc(m.away)}</td>
      <td class="num"><b>${m.result.home_goals}-${m.result.away_goals}</b></td>
      <td class="num ${better === "modelo" ? "better" : ""}">${pct(pm)}</td>
      <td class="num ${better === "bet365" ? "better" : ""}">${pct(pb)}</td>
      <td class="num">${esc(m.model.top_score)}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>Fecha</th><th>Partido</th><th class="num">Resultado</th>
      <th class="num">P. modelo</th><th class="num">P. Bet365*</th><th class="num">Marcador previsto</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <p class="muted small">P. = probabilidad que cada uno daba al resultado que se produjo (en verde, quien le daba más).
    Predicciones hechas solo con datos anteriores a cada jornada.</p>`;
}

function renderLeague(code) {
  const el = document.getElementById(`view-${code}`);
  const d = state.data[code];
  if (!d) { el.innerHTML = `<p class="empty">No se han podido cargar los datos de ${LEAGUES[code]}.</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `<div class="cards">${d.matches.map(matchCard).join("")}</div>`
    : `<p class="empty">No hay próximos partidos publicados todavía. football-data.co.uk publica cada jornada
       con unos días de antelación; la web se actualiza automáticamente.</p>`;
  el.innerHTML = `
    <h2>Próximos partidos · ${esc(d.name)}</h2>
    <div class="legend">
      <span><i style="background:var(--home)"></i>1 local</span>
      <span><i style="background:var(--draw)"></i>X empate</span>
      <span><i style="background:var(--away)"></i>2 visitante</span>
      <span>* Bet365 sin margen</span>
    </div>
    ${cards}
    <p class="muted small">Se marcan los partidos en los que el modelo da a un resultado más de
    ${Math.round(threshold * 100)} puntos por encima de Bet365. En el backtest, apostar a esas diferencias
    ha dado pérdidas: casi siempre acierta la casa (ver <a href="#perf">Rendimiento</a>).</p>
    <h2>Últimos resultados</h2>
    ${recentTable(d.recent)}`;
}

// ------------------------------------------------------------------ NBA

function bar2(p) {
  const seg = (cls, v) => {
    const w = Math.max(0, v * 100);
    return `<span class="${cls}" style="width:${w}%">${w >= 12 ? Math.round(w) : ""}</span>`;
  };
  return `<div class="bar" role="img" aria-label="Local ${pct(p.home)}, visitante ${pct(p.away)}">` +
    seg("h", p.home) + seg("a", p.away) + "</div>";
}

function spreadText(spread, home, away) {
  if (spread == null) return "–";
  const fav = spread >= 0 ? home : away;
  return `${esc(fav.split(" ").slice(-1)[0])} +${Math.abs(spread).toFixed(1).replace(".", ",")}`;
}

function nbaCard(m) {
  const flag = m.flag;
  const fair = m.pinnacle?.fair_prob;
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date);
  const badge = flag
    ? `<span class="badge" title="El Elo da ${pp(m.value[flag])} más que Pinnacle sin margen">Diferencia ${SIDE_TEXT[flag]}: ${pp(m.value[flag])}</span>`
    : "";
  const values = m.value
    ? `<div class="values">Elo − Pinnacle: ` +
      ["home", "away"].map((k) =>
        `${SIDE_TEXT[k]} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      ` <span class="muted">(cuotas ${num(m.pinnacle.odds.home, 2)} / ${num(m.pinnacle.odds.away, 2)})</span></div>`
    : `<div class="values">Sin cuotas de Pinnacle para este partido todavía.</div>`;
  const b2b = [m.model.b2b_home && "local", m.model.b2b_away && "visitante"].filter(Boolean);
  return `
    <article class="card${flag ? " flagged" : ""}">
      <div class="card-top"><span class="muted small">${esc(when)}${m.postseason ? " · playoffs" : ""}</span>${badge}</div>
      <div class="teams">${esc(m.home)}<span class="vs">vs</span>${esc(m.away)}</div>
      <div class="prob-row"><span class="label">Elo</span>${bar2(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Pinnacle*</span>${bar2(fair)}</div>` : ""}
      <div class="facts">
        <div title="Diferencia de puntos esperada">Dif. esperada<b>${spreadText(m.model.spread, m.home, m.away)}</b></div>
        <div title="Elo local – visitante">Elo<b>${Math.round(m.model.elo_home)}–${Math.round(m.model.elo_away)}</b></div>
        <div title="Equipos que jugaron el día anterior">Back-to-back<b>${b2b.length ? esc(b2b.join(" y ")) : "no"}</b></div>
      </div>
      ${values}
    </article>`;
}

function nbaRecentTable(rows) {
  if (!rows.length) return `<p class="empty">Todavía no hay partidos de esta temporada.</p>`;
  const body = rows.map((m) => {
    const o = m.result.outcome;
    const pm = m.model[o];
    const pb = m.pinnacle?.fair_prob?.[o];
    const better = pb == null ? "" : pm > pb ? "modelo" : "casa";
    return `<tr>
      <td>${esc(formatDate(m.date))}</td>
      <td>${esc(m.home)} – ${esc(m.away)}</td>
      <td class="num"><b>${m.result.home_score}-${m.result.away_score}</b></td>
      <td class="num ${better === "modelo" ? "better" : ""}">${pct(pm)}</td>
      <td class="num ${better === "casa" ? "better" : ""}">${pct(pb)}</td>
      <td class="num">${signed(m.model.spread)}</td>
      <td class="num">${signed(m.result.home_score - m.result.away_score, 0)}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>Fecha</th><th>Partido</th><th class="num">Resultado</th>
      <th class="num">P. Elo</th><th class="num">P. Pinnacle*</th>
      <th class="num">Dif. prevista</th><th class="num">Dif. real</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <p class="muted small">P. = probabilidad que cada uno daba al ganador (en verde, quien le daba más).
    Diferencias de puntos desde el punto de vista del local. El Elo de cada partido se calcula solo con los
    resultados anteriores.</p>`;
}

function oddsSinceText(d) {
  return d ? `desde el ${new Date(`${d}T00:00:00`).toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" })}` : "a partir de ahora";
}

function renderNBA() {
  const el = document.getElementById("view-NBA");
  const d = state.data.NBA;
  if (!d) { el.innerHTML = `<p class="empty">No se han podido cargar los datos de la NBA.</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `<div class="cards">${d.matches.map(nbaCard).join("")}</div>`
    : `<p class="empty">No hay partidos de la NBA en los próximos días.</p>`;
  el.innerHTML = `
    <h2>Próximos partidos · NBA</h2>
    <p class="nota small">La referencia es <b>Pinnacle</b> sin margen: Bet365 no está disponible para la NBA en
      The Odds API. No hay cuotas históricas gratuitas, así que la comparación con Pinnacle solo cubre los
      partidos con cuotas guardadas ${oddsSinceText(d.odds_since)}.</p>
    <div class="legend">
      <span><i style="background:var(--home)"></i>Local</span>
      <span><i style="background:var(--away)"></i>Visitante</span>
      <span>* Pinnacle sin margen</span>
      <span>Horas en tu zona horaria</span>
    </div>
    ${cards}
    <p class="muted small">Se marcan los partidos en los que el Elo da a un equipo más de
    ${Math.round(threshold * 100)} puntos por encima de Pinnacle. Pinnacle es de las casas más afinadas: lo
    normal es que la diferencia sea un error del modelo (lesiones, descansos, rotaciones), no una oportunidad.
    <b>Dif. esperada</b>: puntos por los que se espera que gane el favorito. <b>Back-to-back</b>: equipo que jugó
    el día anterior (el Elo le resta ${d.model_params?.b2b_penalty ?? 0} puntos).</p>
    <h2>Últimos resultados</h2>
    ${nbaRecentTable(d.recent)}`;
}

// ------------------------------------------------------------------ rendimiento

function renderPerf() {
  const el = document.getElementById("view-perf");
  const s = state.summary;
  if (!s) { el.innerHTML = `<p class="empty">No se ha podido cargar el resumen del backtest.</p>`; return; }
  if (state.perfScope === "NBA" && s.nba) { renderPerfNBA(el, s.nba); return; }
  if (state.perfScope === "NBA") state.perfScope = "ALL";
  const scope = s.leagues[state.perfScope];
  const m = scope.model, bo = scope.bet365_open, bc = scope.bet365_close, u = scope.baseline_uniform;
  const roi = m.roi_value_bets;
  const seasons = s.seasons.map(seasonLabel);

  el.innerHTML = `
    <h2>Rendimiento del modelo (backtest)</h2>
    <p class="muted prose">Temporadas ${seasons[0]} a ${seasons[seasons.length - 1]} (la última, en curso).
      Cada semana el modelo se entrena solo con los partidos anteriores y predice los de esa semana.
      ${scope.matches.toLocaleString("es-ES")} partidos evaluados.</p>
    ${scopeButtons(s)}
    <div class="kpis">
      <div class="kpi"><div class="muted small">Log loss 1X2 (menor es mejor)</div>
        <div class="big">${num(m.log_loss)}</div>
        <div class="cmp">Bet365 ${num(bo.log_loss)} · cierre ${num(bc.log_loss)} · azar ${num(u.log_loss)}</div></div>
      <div class="kpi"><div class="muted small">Brier 1X2 (menor es mejor)</div>
        <div class="big">${num(m.brier)}</div>
        <div class="cmp">Bet365 ${num(bo.brier)} · cierre ${num(bc.brier)} · azar ${num(u.brier)}</div></div>
      <div class="kpi"><div class="muted small">Log loss más/menos 2,5</div>
        <div class="big">${num(m.log_loss_over25)}</div>
        <div class="cmp">Bet365 ${num(bo.log_loss_over25)}</div></div>
      <div class="kpi"><div class="muted small">ROI simulado (solo informativo)</div>
        <div class="big">${pct(roi.roi, 1)}</div>
        <div class="cmp">${roi.bets} apuestas de 1 unidad · ${num(roi.profit, 1)} u.</div></div>
    </div>

    <h2>Calibración</h2>
    <p class="muted small prose">Si el modelo está bien calibrado, de los resultados a los que da un 40 %
      se cumple aproximadamente el 40 %: los puntos deberían caer sobre la diagonal.</p>
    <div class="chart-box"><canvas id="calib" aria-label="Curva de calibración"></canvas></div>

    <h2>Por temporada</h2>
    <div class="table-scroll"><table>
      <thead><tr><th>Temporada</th><th class="num">Partidos</th><th class="num">Log loss modelo</th>
        <th class="num">Log loss Bet365</th><th class="num">Brier modelo</th><th class="num">Brier Bet365</th></tr></thead>
      <tbody>${scope.by_season.map((r) => `<tr><td>${seasonLabel(r.season)}</td><td class="num">${r.matches}</td>
        <td class="num">${num(r.model_log_loss)}</td><td class="num">${num(r.bet365_log_loss)}</td>
        <td class="num">${num(r.model_brier)}</td><td class="num">${num(r.bet365_brier)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h2>Cómo leer esto</h2>
    <ul class="prose">
      <li><b>Log loss</b> penaliza dar poca probabilidad a lo que ocurre; <b>Brier</b> es el error cuadrático de las
        probabilidades. En ambos, menor es mejor. Repartir 1/3 a cada resultado da ${num(u.log_loss)} de log loss.</li>
      <li><b>Bet365</b> se compara sin margen (normalización proporcional) con las cuotas disponibles antes del partido
        y con las de cierre.</li>
      <li>El modelo queda <b>por detrás de Bet365</b>, como era de esperar: la casa incorpora lesiones, alineaciones y
        mucha más información. El objetivo es acercarse, no superarla.</li>
      <li>El <b>ROI</b> apuesta 1 unidad a cada resultado en el que el modelo supera a Bet365 en más de
        ${Math.round(s.model.value_threshold * 100)} puntos. Es negativo: esas diferencias suelen ser errores del modelo.</li>
      <li>Parámetros: ${esc(s.model.type)}, decaimiento ξ = ${String(s.model.time_decay_xi).replace(".", ",")}/día,
        ventana de ${s.model.train_window_days} días. Se eligieron con este mismo backtest, así que las cifras son
        algo optimistas.</li>
    </ul>`;

  bindScopes(el);
  drawCalibration([["Modelo", scope.model.calibration, "--home"], ["Bet365", scope.bet365_open.calibration, "--away"]]);
}

function scopeButtons(s) {
  const scopes = [["ALL", "Fútbol"], ["SP1", "LaLiga"], ["E0", "Premier"]];
  if (s.nba) scopes.push(["NBA", "NBA"]);
  return `<div class="segmented" role="group" aria-label="Competición">
      ${scopes.map(([k, l]) => `<button data-scope="${k}" aria-pressed="${k === state.perfScope}">${l}</button>`).join("")}
    </div>`;
}

function bindScopes(el) {
  el.querySelectorAll("[data-scope]").forEach((b) =>
    b.addEventListener("click", () => { state.perfScope = b.dataset.scope; renderPerf(); }));
}

function renderPerfNBA(el, n) {
  const m = n.model, base = n.baseline_home_rate, coin = n.baseline_coin, vp = n.vs_pinnacle;
  const seasons = n.seasons.map(seasonLabel);
  const p = n.params;
  const pinnacleBlock = vp
    ? `<div class="kpis">
        <div class="kpi"><div class="muted small">Log loss en partidos con cuotas</div>
          <div class="big">${num(vp.model.log_loss)}</div>
          <div class="cmp">Pinnacle ${num(vp.pinnacle.log_loss)} · ${vp.games} partidos</div></div>
        <div class="kpi"><div class="muted small">Brier en partidos con cuotas</div>
          <div class="big">${num(vp.model.brier)}</div>
          <div class="cmp">Pinnacle ${num(vp.pinnacle.brier)}</div></div>
        <div class="kpi"><div class="muted small">ROI simulado (solo informativo)</div>
          <div class="big">${pct(vp.roi_value_bets.roi, 1)}</div>
          <div class="cmp">${vp.roi_value_bets.bets} apuestas de 1 unidad · ${num(vp.roi_value_bets.profit, 1)} u.</div></div>
      </div>
      <p class="muted small prose">Muestra todavía pequeña: con pocos cientos de partidos las diferencias no son
        concluyentes.</p>`
    : `<p class="empty">Aún no hay partidos terminados con cuotas de Pinnacle guardadas. Las cuotas se guardan
        ${oddsSinceText(n.odds_since)} en cada actualización; esta comparación irá apareciendo con el tiempo.</p>`;

  el.innerHTML = `
    <h2>Rendimiento del Elo NBA (backtest)</h2>
    <p class="muted prose">Temporadas ${seasons[0]} a ${seasons[seasons.length - 1]} (la última, en curso).
      El Elo se actualiza partido a partido, así que cada predicción usa solo resultados anteriores.
      ${m.games.toLocaleString("es-ES")} partidos evaluados.</p>
    ${scopeButtons(state.summary)}
    <div class="kpis">
      <div class="kpi"><div class="muted small">Log loss (menor es mejor)</div>
        <div class="big">${num(m.log_loss)}</div>
        <div class="cmp">Tasa local histórica ${num(base.log_loss)} · azar ${num(coin.log_loss)}</div></div>
      <div class="kpi"><div class="muted small">Brier (menor es mejor)</div>
        <div class="big">${num(m.brier)}</div>
        <div class="cmp">Tasa local histórica ${num(base.brier)} · azar ${num(coin.brier)}</div></div>
      <div class="kpi"><div class="muted small">Aciertos del favorito</div>
        <div class="big">${pct(m.accuracy, 1)}</div>
        <div class="cmp">Siempre el local ${pct(base.accuracy, 1)}</div></div>
    </div>

    <h2>Frente a Pinnacle</h2>
    <p class="muted small prose">Solo partidos con cuotas guardadas ${oddsSinceText(n.odds_since)}
      (The Odds API no da cuotas históricas gratis; Bet365 no está disponible para la NBA, por eso se usa Pinnacle).</p>
    ${pinnacleBlock}

    <h2>Calibración</h2>
    <p class="muted small prose">Probabilidad de victoria local prevista frente a la frecuencia real.</p>
    <div class="chart-box"><canvas id="calib" aria-label="Curva de calibración"></canvas></div>

    <h2>Por temporada</h2>
    <div class="table-scroll"><table>
      <thead><tr><th>Temporada</th><th class="num">Partidos</th><th class="num">Log loss</th>
        <th class="num">Brier</th><th class="num">Aciertos</th></tr></thead>
      <tbody>${n.by_season.map((r) => `<tr><td>${seasonLabel(r.season)}</td><td class="num">${r.games}</td>
        <td class="num">${num(r.model_log_loss)}</td><td class="num">${num(r.model_brier)}</td>
        <td class="num">${pct(r.accuracy, 1)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h2>Cómo leer esto</h2>
    <ul class="prose">
      <li>La <b>tasa local histórica</b> da a cada local la proporción de victorias locales de las temporadas
        anteriores: es lo mínimo que hay que mejorar. El <b>azar</b> (50 %) da ${num(coin.log_loss)} de log loss.</li>
      <li>Parámetros: K = ${String(p.k).replace(".", ",")}, ventaja de campo ${p.home_adv} puntos Elo,
        se conserva el ${Math.round(p.carryover * 100)} % del Elo entre temporadas, penalización por jugar el
        segundo día seguido ${p.b2b_penalty} puntos, ${p.points_per_elo} puntos Elo ≈ 1 punto de diferencia.
        Se eligieron con este mismo backtest, así que las cifras son algo optimistas.</li>
      <li>El Elo solo sabe de resultados: no conoce lesiones, descansos ni traspasos. Las casas sí.</li>
    </ul>`;
  bindScopes(el);
  const series = [["Elo", m.calibration, "--home"]];
  if (vp) series.push(["Pinnacle", vp.pinnacle.calibration, "--away"]);
  drawCalibration(series);
}

function drawCalibration(series) {
  const canvas = document.getElementById("calib");
  if (!canvas || typeof Chart === "undefined") {
    if (canvas) canvas.parentElement.innerHTML = `<p class="muted">No se ha podido cargar la librería de gráficos.</p>`;
    return;
  }
  const css = getComputedStyle(document.documentElement);
  const color = (v) => css.getPropertyValue(v).trim();
  const pts = (cal) => cal.map((r) => ({ x: r.mean_pred * 100, y: r.freq * 100, n: r.n }));
  if (state.chart) state.chart.destroy();
  state.chart = new Chart(canvas, {
    type: "scatter",
    data: {
      datasets: [
        ...series.map(([label, cal, c]) => ({ label, data: pts(cal), showLine: true,
          borderColor: color(c), backgroundColor: color(c), pointRadius: 4 })),
        { label: "Calibración perfecta", data: [{ x: 0, y: 0 }, { x: 100, y: 100 }], showLine: true,
          borderColor: color("--draw"), borderDash: [5, 5], pointRadius: 0 },
      ],
    },
    options: {
      maintainAspectRatio: false,
      scales: {
        x: { min: 0, max: 100, title: { display: true, text: "Probabilidad prevista (%)", color: color("--muted") },
             ticks: { color: color("--muted") }, grid: { color: color("--border") } },
        y: { min: 0, max: 100, title: { display: true, text: "Frecuencia real (%)", color: color("--muted") },
             ticks: { color: color("--muted") }, grid: { color: color("--border") } },
      },
      plugins: {
        legend: { labels: { color: color("--text") } },
        tooltip: { callbacks: { label: (c) => c.raw.n != null
          ? `${c.dataset.label}: prevista ${c.raw.x.toFixed(1)} %, real ${c.raw.y.toFixed(1)} % (${c.raw.n})`
          : c.dataset.label } },
      },
    },
  });
}

// ------------------------------------------------------------------ navegación

function show(view) {
  if (!VIEWS.includes(view)) view = "SP1";
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.view === view)));
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${view}`; });
  if (view === "perf") renderPerf();
}

function route() { show(location.hash.slice(1) || "SP1"); }

async function init() {
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.addEventListener("click", () => { location.hash = b.dataset.view; }));
  window.addEventListener("hashchange", route);

  const results = await Promise.allSettled([
    ...SOURCES.map((c) => fetchJSON(`data/predictions_${c}.json`)),
    fetchJSON("data/backtest_summary.json"),
  ]);
  SOURCES.forEach((c, i) => {
    if (results[i].status === "fulfilled") state.data[c] = results[i].value;
    else console.error(results[i].reason);
  });
  const last = results[results.length - 1];
  if (last.status === "fulfilled") state.summary = last.value; else console.error(last.reason);

  Object.keys(LEAGUES).forEach(renderLeague);
  renderNBA();
  const gen = Object.values(state.data)[0]?.generated_at;
  if (gen) {
    document.getElementById("updated").textContent =
      `Actualizado: ${new Date(gen).toLocaleString("es-ES", { dateStyle: "long", timeStyle: "short" })}`;
  }
  route();
}

init();
