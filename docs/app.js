"use strict";

const LEAGUES = { SP1: "LaLiga", E0: "Premier League" };
const SOURCES = [...Object.keys(LEAGUES), "NBA"];
const VIEWS = ["hoy", ...SOURCES, "vm", "perf"];
const DEFAULT_VIEW = "hoy";
const SIDE_TEXT = { home: "local", away: "visitante" };
const OUTCOME_LABEL = { home: "1", draw: "X", away: "2" };
const OUTCOME_TEXT = { home: "victoria local", draw: "empate", away: "victoria visitante" };

const state = { data: {}, summary: null, vm: null, perfScope: "ALL", chart: null,
  todayHours: Number(readPref("todayHours")) || 48, todayOnlyHighlights: readPref("todayOnlyHighlights") === "1" };

// localStorage puede no existir o estar bloqueado (modo privado): las preferencias son opcionales.
function readPref(key) { try { return localStorage.getItem(key); } catch { return null; } }
function savePref(key, value) { try { localStorage.setItem(key, value); } catch { /* sin persistencia */ } }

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
      ${rawModelLine(m)}
      <div class="facts">
        <div>Goles esp.<b>${num(m.model.xg_home, 2)} – ${num(m.model.xg_away, 2)}</b></div>
        <div>Marcador<b>${esc(m.model.top_score)}</b></div>
        <div>Más de 2,5<b>${pct(m.model.over25)}</b>${fair?.over25 != null ? `<span class="muted">B365 ${pct(fair.over25)}</span>` : ""}</div>
      </div>
      ${values}
      ${formBlock(m)}
      ${injuriesBlock(m, false, goalImpact)}
    </article>`;
}

// Parte de los goles esperados que resta una baja (fútbol); solo se muestra desde 0,5 %.
function goalImpact(v) {
  return v >= 0.005
    ? ` <span class="impact" title="Parte de los goles esperados del equipo que el modelo resta por esta baja">−${pct(v, 1)} goles</span>`
    : "";
}

// Modelo sin bajas y lo que resta cada equipo (solo si el partido viene ajustado por bajas).
function rawModelLine(m) {
  const r = m.model_raw, adj = m.injury_adjustment;
  if (!r) return "";
  const lost = ["home", "away"].filter((k) => adj?.[k] >= 0.005)
    .map((k) => `−${pct(adj[k], 1)} ${esc(m[k])}`);
  return `<div class="values raw-model">Sin bajas: 1 ${pct(r.home)} · X ${pct(r.draw)} · 2 ${pct(r.away)} ·
    goles ${num(r.xg_home, 2)} – ${num(r.xg_away, 2)} · ${lost.length
      ? `bajas: ${lost.join(", ")} de los goles esperados` : "sin bajas que cuenten"}</div>`;
}

// ------------------------------------------------------------------ forma reciente (fútbol)

const RESULT_LETTER = { W: "V", D: "E", L: "D" };
const RESULT_TEXT = { W: "victoria", D: "empate", L: "derrota" };
const dec1 = (v) => (v == null ? "–" : v.toFixed(1).replace(".", ",").replace(",0", ""));

function formPill(g) {
  const stats = [
    g.possession != null && `posesión ${dec1(g.possession)} %`,
    g.shots != null && `tiros ${g.shots}${g.shots_on_target != null ? ` (${g.shots_on_target} a puerta)` : ""}`,
    g.corners != null && `córners ${g.corners}`,
  ].filter(Boolean).join(" · ");
  const title = `${formatDate(g.date)} · ${g.venue === "H" ? "en casa" : "fuera"} vs ${g.opponent}: ` +
    `${g.goals_for}-${g.goals_against} (${RESULT_TEXT[g.result]})${stats ? ` · ${stats}` : ""}`;
  return `<span class="pill r${g.result}" title="${esc(title)}">${RESULT_LETTER[g.result]}</span>`;
}

// Últimos partidos de cada equipo (V/E/D, del más reciente al más antiguo) y sus medias.
function formBlock(m) {
  if (!m.form || (!m.form.home && !m.form.away)) return "";
  const f = { home: m.form.home, away: m.form.away };
  const n = Math.max(f.home?.matches.length ?? 0, f.away?.matches.length ?? 0);
  const pills = (k, team) => `<div class="form-line"><span class="muted">${esc(team)}</span>` +
    (f[k] ? `<span class="pills">${f[k].matches.map(formPill).join("")}</span>` : ` <span class="muted">sin datos</span>`) + "</div>";
  const rows = [
    ["Posesión", "possession", (v) => (v == null ? "–" : `${dec1(v)} %`)],
    ["Tiros", "shots", dec1],
    ["A puerta", "shots_on_target", dec1],
    ["Tiros recibidos", "shots_against", dec1],
    ["Córners", "corners", dec1],
    ["Goles a favor", "goals_for", dec1],
    ["Goles en contra", "goals_against", dec1],
  ].map(([label, key, fmt]) =>
    `<tr><td>${label}</td><td class="num">${fmt(f.home?.avg[key])}</td><td class="num">${fmt(f.away?.avg[key])}</td></tr>`).join("");
  return `<div class="form">
    <b>Últimos ${n} partidos</b>
    ${pills("home", m.home)}${pills("away", m.away)}
    <table class="form-avg"><thead><tr><th>Media por partido</th><th class="num">Local</th><th class="num">Visit.</th></tr></thead>
      <tbody>${rows}</tbody></table>
  </div>`;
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
    <h2>Próximos partidos de ${esc(d.name)}</h2>
    <div class="legend">
      <span><i style="background:var(--home)"></i>1 local</span>
      <span><i style="background:var(--draw)"></i>X empate</span>
      <span><i style="background:var(--away)"></i>2 visitante</span>
      <span>* Bet365 sin margen</span>
    </div>
    ${cards}
    <p class="muted small">Se marcan los partidos en los que el modelo da a un resultado más de
    ${Math.round(threshold * 100)} puntos por encima de Bet365. En el backtest, apostar a esas diferencias
    ha dado pérdidas: casi siempre acierta la casa (ver <a href="#perf">Rendimiento</a>).
    ${d.injuries_ok
      ? `<b>Bajas</b>: lesionados, sancionados y dudosos (con su probabilidad de jugar) según
        ${esc(d.injuries_source)}. Pasa el ratón (o mantén pulsado) sobre un jugador para ver el detalle.
        ${footballAdjText(d)}`
      : d.injuries_source ? "No se han podido descargar las bajas en esta actualización: el modelo va sin ajustar."
      : "Las bajas solo están disponibles para la Premier: no hay fuente gratuita para esta liga."}
    ${d.form_ok
      ? `<b>Últimos partidos</b>: resultados (V/E/D, el más reciente a la izquierda) y medias de posesión,
        tiros y córners en los partidos de liga, según ${esc(d.form_source)}. Pasa el ratón (o mantén
        pulsado) sobre cada letra para ver el partido. Son informativos: el modelo no los usa.`
      : d.form_source ? "No se han podido descargar los últimos partidos en esta actualización." : ""}</p>
    <h2>Últimos resultados</h2>
    ${recentTable(d.recent)}`;
}

function footballAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return "Son informativas: el modelo no las tiene en cuenta en esta actualización.";
  const g = a.market_gap;
  return `<b>Modelo</b> = Dixon-Coles ajustado por bajas: cada baja resta a los goles esperados de su equipo
    ${String(a.scale).replace(".", ",")} × su parte de los xG + xA del equipo en la temporada (que ya pesa los minutos
    jugados: si apenas ha jugado, su ausencia ya está en el modelo) × la probabilidad de que no juegue${a.keep_total
      ? ". Se conserva el total de goles del partido: las bajas cambian quién domina, no cuántos goles hay" : ""}.
    Porteros y defensas cuentan solo por su aporte en ataque. Es una aproximación: no sabe de rotaciones ni de
    quién sustituye a quién.${g ? ` Hoy, en ${g.matches} partido${g.matches === 1 ? "" : "s"} con cuota, el modelo con
    bajas queda a ${dec(g.model_injuries * 100, 1)} pp de media de Bet365 (1X2), frente a ${dec(g.model * 100, 1)} pp
    sin bajas.` : ""} Los parámetros se eligieron acercándose al mercado, no a resultados; si mejora de verdad se
    verá en <a href="#perf">Rendimiento</a>.`;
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

const INJURY_STATUS = { "Out": "baja", "Suspended": "sancionado", "Day-To-Day": "en duda", "Doubtful": "dudoso", "Questionable": "en duda" };

const pointsImpact = (v) => (v >= 0.05
  ? ` <span class="impact" title="Puntos que el modelo resta al equipo por esta baja">−${dec1(v)} pts</span>` : "");

function injuryItem(p, fmtImpact = pointsImpact) {
  const st = (INJURY_STATUS[p.status] ?? p.status) + (p.chance != null ? ` (${Math.round(p.chance)} %)` : "");
  const extra = [p.position, p.injury].filter(Boolean).join(", ");
  const title = [p.comment, p.return_date && `Vuelta estimada: ${formatDate(p.return_date)}`].filter(Boolean).join(" · ");
  const impact = p.impact != null ? fmtImpact(p.impact) : "";
  return `<li class="${p.status === "Out" || p.status === "Suspended" ? "out" : "doubt"}"${title ? ` title="${esc(title)}"` : ""}>` +
    `${esc(p.player)}${extra ? ` <span class="muted">(${esc(extra)})</span>` : ""} · ${esc(st)}${impact}</li>`;
}

// shortName: en la NBA basta el apodo ("Celtics"); en fútbol se muestra el nombre entero.
function injuriesBlock(m, shortName = true, fmtImpact = pointsImpact) {
  if (!m.injuries) return "";
  const side = (k, team) => {
    const list = m.injuries[k] || [];
    return `<div><span class="muted">${esc(shortName ? team.split(" ").slice(-1)[0] : team)}</span>` +
      (list.length ? `<ul>${list.map((p) => injuryItem(p, fmtImpact)).join("")}</ul>` : ` <span class="muted">sin bajas</span>`) + "</div>";
  };
  return `<div class="injuries"><b>Bajas</b>${side("home", m.home)}${side("away", m.away)}</div>`;
}

function nbaCard(m) {
  const flag = m.flag;
  const fair = m.pinnacle?.fair_prob;
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date);
  const badge = flag
    ? `<span class="badge" title="El Elo da ${pp(m.value[flag])} más que Pinnacle sin margen">Diferencia ${SIDE_TEXT[flag]}: ${pp(m.value[flag])}</span>`
    : "";
  const values = m.value
    ? `<div class="values">${m.model.elo_only ? "Modelo" : "Elo"} − Pinnacle: ` +
      ["home", "away"].map((k) =>
        `${SIDE_TEXT[k]} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      ` <span class="muted">(cuotas ${num(m.pinnacle.odds.home, 2)} / ${num(m.pinnacle.odds.away, 2)})</span></div>`
    : `<div class="values">Sin cuotas de Pinnacle para este partido todavía.</div>`;
  const b2b = [m.model.b2b_home && "local", m.model.b2b_away && "visitante"].filter(Boolean);
  const ip = m.injury_points;
  const lost = ip ? ["home", "away"].filter((k) => ip[k] >= 0.05)
    .map((k) => `−${dec1(ip[k])} pts ${esc(nick("NBA", m[k]))}`) : [];
  const adjusted = m.model.elo_only
    ? `<div class="values">Elo sin bajas: local ${pct(m.model.elo_only.home)} · ${lost.length
        ? `bajas: ${lost.join(", ")}` : "sin bajas que cuenten"}</div>`
    : "";
  return `
    <article class="card${flag ? " flagged" : ""}">
      <div class="card-top"><span class="muted small">${esc(when)}${m.postseason ? " · playoffs" : ""}</span>${badge}</div>
      <div class="teams">${esc(m.home)}<span class="vs">vs</span>${esc(m.away)}</div>
      <div class="prob-row"><span class="label">${m.model.elo_only ? "Modelo" : "Elo"}</span>${bar2(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Pinnacle*</span>${bar2(fair)}</div>` : ""}
      <div class="facts">
        <div title="Diferencia de puntos esperada">Dif. esperada<b>${spreadText(m.model.spread, m.home, m.away)}</b></div>
        <div title="Elo local – visitante">Elo<b>${Math.round(m.model.elo_home)}–${Math.round(m.model.elo_away)}</b></div>
        <div title="Equipos que jugaron el día anterior">Back-to-back<b>${b2b.length ? esc(b2b.join(" y ")) : "no"}</b></div>
      </div>
      ${values}
      ${adjusted}
      ${injuriesBlock(m)}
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

function injuryAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return d.injuries_source ? "El Elo no se ha podido ajustar por bajas en esta actualización." : "";
  const g = a.market_gap;
  return `<b>Modelo</b> = Elo ajustado por bajas: cada jugador de baja resta
    ${dec(a.points_per_game_score, 1)} puntos por cada punto de Game Score (estadísticas de ${esc(a.source)}) por
    encima de un suplente (${dec1(a.replacement_game_score)}), según la probabilidad de que no juegue y la parte de la
    temporada que ha jugado: si apenas ha jugado, su ausencia ya está en el Elo. Es una aproximación: no sabe de
    rotaciones ni de quién sustituye a quién.${g ? ` Hoy, en ${g.games} partidos con cuota, el ajuste deja al modelo
    a ${dec(g.elo_injuries * 100, 1)} pp de media de Pinnacle, frente a ${dec(g.elo * 100, 1)} pp del Elo solo.` : ""}
    Esos parámetros se eligieron acercándose al mercado; si mejoran de verdad se verá en
    <a href="#perf">Rendimiento</a> cuando haya partidos jugados con bajas registradas.`;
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
    <h2>Próximos partidos de la NBA</h2>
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
    el día anterior (el Elo le resta ${d.model_params?.b2b_penalty ?? 0} puntos).
    ${d.injuries_source
      ? `<b>Bajas</b>: lesionados y descansos según ${esc(d.injuries_source)}${d.injuries_updated
        ? ` (actualizado ${esc(formatTipoff(d.injuries_updated))})` : ""}. Pasa el ratón (o mantén pulsado) sobre
        un jugador para ver el detalle.`
      : "No se han podido descargar las bajas en esta actualización."}
    ${injuryAdjText(d)}</p>
    <h2>Últimos resultados</h2>
    ${nbaRecentTable(d.recent)}`;
}


// ------------------------------------------------------------------ matriz de valor

const STATUS_CLASS = { "VALOR": "st-value", "REVISAR": "st-review", "SIN VALOR": "st-none",
  "SIN DATOS": "st-na", "SIN CUOTA": "st-na" };
const SIDE_LABEL = { over: "Más de", under: "Menos de" };
const dec = (v, d = 2) => (v == null ? "–" : v.toFixed(d).replace(".", ","));
const evText = (v) => (v == null ? "–" : `${signed(v * 100, 1)} %`);

function statusBadge(s) {
  return `<span class="status ${STATUS_CLASS[s] || "st-na"}">${esc(s)}</span>`;
}

function matchCell(m) {
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date, m.time);
  return `<td class="match"><span class="muted small">${esc(when)}</span>
    <span class="t">${esc(m.home)}</span><span class="t">${esc(m.away)}</span></td>`;
}

function goalsTable(rows) {
  if (!rows.length) return `<p class="empty">No hay próximos partidos publicados todavía. football-data.co.uk
    publica cada jornada con unos días de antelación.</p>`;
  const body = rows.map((m) => {
    const side = m.pick;
    const pr = m.projection || {};
    const proj = `${dec(pr.model_total)} <span class="muted">/ ${dec(pr.xg_total)}</span>`;
    if (!side) {
      return `<tr>${matchCell(m)}<td>Más/menos</td><td class="num">2,5</td><td class="num">–</td>
        <td class="num">${proj}</td><td class="num">${pct(m.p_model?.over)} <span class="muted small">más</span></td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${SIDE_LABEL[side]}</td>
      <td class="num">2,5</td>
      <td class="num">${dec(m.odds[side])}<span class="sub">margen ${pct(m.margin, 1)}</span></td>
      <td class="num">${proj}</td>
      <td class="num">${pct(m.p_model[side], 1)}</td>
      <td class="num">${pct(m.p_fair[side], 1)}</td>
      <td class="num ${m.ev[side] > 0 ? "pos" : ""}">${evText(m.ev[side])}</td>
      <td>${statusBadge(m.status)}</td>
      <td class="num">${m.stake ? pct(m.stake, 1) : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>Partido</th><th>Mercado</th><th class="num">Línea</th><th class="num">Cuota (Bet365)</th>
      <th class="num">Proyección<span class="sub">modelo / xG</span></th><th class="num">P. modelo</th>
      <th class="num">P. justa mercado</th><th class="num">EV</th><th>Estado</th><th class="num">Stake</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function nbaSpread(m) {
  const sp = m.projection?.spread;
  if (sp == null) return "–";
  const fav = sp >= 0 ? m.home : m.away;
  const b2b = [m.projection.b2b_home && m.home, m.projection.b2b_away && m.away].filter(Boolean);
  return `${esc(fav)} ${dec(Math.abs(sp), 1)}${b2b.length
    ? `<span class="sub">2.º día seguido: ${esc(b2b.join(", "))}</span>` : ""}`;
}

function nbaVmTable(rows, bookmaker) {
  if (!rows.length) return `<p class="empty">No hay partidos de la NBA en los próximos días.</p>`;
  const body = rows.map((m) => {
    const side = m.pick;
    if (!side) {
      const fav = m.p_model?.home >= 0.5 ? "home" : "away";
      return `<tr>${matchCell(m)}<td class="muted">${esc(m[fav])} <span class="small">(favorito)</span></td>
        <td class="num">–</td><td class="num">${nbaSpread(m)}</td><td class="num">${pct(m.p_model?.[fav], 1)}</td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${esc(m[side])}</td>
      <td class="num">${dec(m.odds[side])}<span class="sub">margen ${pct(m.margin, 1)}</span></td>
      <td class="num">${nbaSpread(m)}</td>
      <td class="num">${pct(m.p_model[side], 1)}</td>
      <td class="num">${pct(m.p_fair[side], 1)}</td>
      <td class="num ${m.ev[side] > 0 ? "pos" : ""}">${evText(m.ev[side])}</td>
      <td>${statusBadge(m.status)}</td>
      <td class="num">${m.stake ? pct(m.stake, 1) : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>Partido</th><th>Ganador</th><th class="num">Cuota (${esc(bookmaker)})</th>
      <th class="num">Dif. esperada<span class="sub">favorito del Elo, puntos</span></th><th class="num">P. modelo</th>
      <th class="num">P. justa mercado</th><th class="num">EV</th><th>Estado</th><th class="num">Stake</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function nbaHistoryBlock(nba) {
  const h = nba?.history;
  if (!h || !h.matches) return "";
  const rows = ["VALOR", "SIN VALOR", "REVISAR"].map((s) => {
    const r = h.by_status[s];
    return `<tr><td>${statusBadge(s)}</td>
      <td class="num ${r.roi > 0 ? "pos" : r.roi < 0 ? "neg" : ""}"><b>${evText(r.roi)}</b></td>
      <td class="num">${r.picks}</td><td class="num">${r.hits}</td><td class="num">${pct(r.hit_rate, 1)}</td></tr>`;
  }).join("");
  return `
    <h3 class="sub-h">NBA · ganador frente a ${esc(nba.bookmaker)}</h3>
    <div class="table-scroll narrow"><table>
      <thead><tr><th>Estado</th><th class="num">ROI<span class="sub">plano</span></th><th class="num">Picks</th>
        <th class="num">Aciertos</th><th class="num">%</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="prose muted small">Solo ${h.matches} partidos terminados con cuotas guardadas${h.since
      ? ` (desde el ${esc(formatDate(h.since))})` : ""}: no hay cuotas históricas gratis de la NBA, así que este
      historial empieza cuando el proyecto empezó a guardarlas. Con tan pocos partidos las cifras son puro ruido y no
      dicen nada todavía sobre si las señales funcionan; irán ganando sentido con los meses.</p>`;
}

function cornersTable(rows) {
  if (!rows.length) return "";
  const body = rows.map((m) => (m.lines || []).map((l, i) => `<tr${i === 0 ? ' class="group-start"' : ""}>
      ${i === 0 ? matchCell(m).replace("<td", `<td rowspan="${m.lines.length}"`) : ""}
      <td class="num">${dec(l.line, 1)}</td>
      ${i === 0 ? `<td class="num" rowspan="${m.lines.length}">${dec(m.projection.total, 1)}
        <span class="sub">${dec(m.projection.home, 1)} + ${dec(m.projection.away, 1)}</span></td>` : ""}
      <td class="num">${pct(l.p_over)}</td>
      <td class="num">${pct(l.p_under)}</td>
      ${i === 0 ? `<td rowspan="${m.lines.length}">${statusBadge(m.status)}</td>` : ""}
    </tr>`).join("")).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>Partido</th><th class="num">Línea</th><th class="num">Proyección<span class="sub">local + visitante</span></th>
      <th class="num">P. más</th><th class="num">P. menos</th><th>Estado</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function whyBlock(leagues, nba) {
  const all = leagues.flatMap(([, e]) => (e.goals || []).map((g) => ({ ...g, league: e.name })))
    .concat((nba?.moneyline || []).map((g) => ({ ...g, league: "NBA" })));
  const value = all.filter((g) => g.status === "VALOR" && g.why);
  const review = all.filter((g) => g.status === "REVISAR" && g.why);
  const item = (g) => `<li><b>${esc(g.home)} – ${esc(g.away)}</b> <span class="muted">(${esc(g.league)},
    ${g.market === "moneyline" ? `gana ${esc(g[g.pick])}` : `${SIDE_LABEL[g.pick].toLowerCase()} 2,5`})</span>:
    ${esc(g.why)}</li>`;
  return `
    <h2>El porqué</h2>
    ${value.length ? `<ul class="prose why">${value.map(item).join("")}</ul>`
      : `<p class="muted">Ningún partido cumple ahora las condiciones de VALOR.</p>`}
    <h3>¿Qué significa REVISAR?</h3>
    <p class="prose">Cuando el modelo se separa del mercado más de 12 puntos, o da más de un 75 % a algo que el
      mercado deja por debajo del 65 %, lo más probable es que al modelo le falte información (bajas, rotaciones,
      motivación, el tiempo…) que la casa sí tiene. En la NBA pasa a menudo: el Elo no sabe quién está lesionado ni
      quién descansa. No se propone stake: hay que mirar qué pasa antes de fiarse.</p>
    ${review.length ? `<ul class="prose why">${review.map(item).join("")}</ul>` : ""}`;
}

function historyBlock(h) {
  if (!h) return `<h2>Historial</h2><p class="empty">Todavía no hay historial calculado.</p>`;
  const order = ["VALOR", "SIN VALOR", "REVISAR"];
  const rows = order.map((s) => {
    const r = h.by_status[s];
    return `<tr><td>${statusBadge(s)}</td>
      <td class="num ${r.roi > 0 ? "pos" : r.roi < 0 ? "neg" : ""}"><b>${evText(r.roi)}</b></td>
      <td class="num">${r.picks}</td><td class="num">${r.hits}</td><td class="num">${pct(r.hit_rate, 1)}</td></tr>`;
  }).join("");
  const seasons = (h.seasons || []).map(seasonLabel);
  const ll = h.ou_log_loss || {};
  const roi12 = h.roi_1x2_value;
  const v = h.by_status["VALOR"], rv = h.by_status["REVISAR"];
  return `
    <h2>Historial (backtest ${seasons.length ? `${seasons[0]} a ${seasons[seasons.length - 1]}` : ""})</h2>
    <div class="table-scroll narrow"><table>
      <thead><tr><th>Estado</th><th class="num">ROI<span class="sub">plano</span></th><th class="num">Picks</th>
        <th class="num">Aciertos</th><th class="num">%</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <div class="prose">
      <p>Cada partido del backtest de LaLiga y Premier con cuotas de más/menos 2,5 se ha clasificado con las mismas
        reglas que la tabla, con predicciones hechas solo con datos anteriores a cada jornada y apostando 1 unidad al
        lado elegido. Ningún grupo da beneficios fiables: los picks VALOR pierden un ${pct(Math.abs(v.roi ?? 0), 1)}
        por apuesta, prácticamente lo mismo que los SIN VALOR, es decir, aproximadamente el margen de la casa.
        ${rv.roi > 0 ? `Los REVISAR salen en positivo, pero son solo ${rv.picks} picks: con esa muestra el resultado es
        compatible con el azar y no conviene leer nada en él.` : ""}</p>
      <p>En el backtest el modelo queda algo por detrás de Bet365 en más/menos 2,5 (log loss ${num(ll.model, 3)} frente a
        ${num(ll.bet365, 3)}; más bajo es mejor), y las "valuebets" de 1X2 dieron un ROI de
        ${roi12 ? evText(roi12.roi) : "–"}${roi12 ? ` en ${roi12.bets} apuestas` : ""}. Que el modelo vea "valor" casi
        siempre significa que el modelo se equivoca, no la casa.</p>
    </div>`;
}

function cornersBacktestBlock(leagues) {
  const rows = leagues.filter(([, e]) => e.corners_backtest?.matches).map(([, e]) => {
    const b = e.corners_backtest;
    const best = b.log_loss_nb < b.log_loss_base;
    return `<tr><td>${esc(e.name)}</td><td class="num">${b.matches}</td>
      <td class="num ${best ? "better" : ""}">${num(b.log_loss_nb)}</td>
      <td class="num ${best ? "" : "better"}">${num(b.log_loss_base)}</td>
      <td class="num">${num(b.log_loss_poisson)}</td><td class="num">${dec(b.dispersion, 0)}</td>
      <td class="num">${pct(b.mean_pred, 1)} / ${pct(b.freq, 1)}</td></tr>`;
  }).join("");
  if (!rows) return "";
  const line = leagues.find(([, e]) => e.corners_backtest)?.[1].corners_backtest.line ?? 9.5;
  return `
    <h2>¿Funciona la proyección de córners?</h2>
    <div class="table-scroll narrow"><table>
      <thead><tr><th>Liga</th><th class="num">Partidos</th><th class="num">Log loss BN</th>
        <th class="num">Frecuencia base</th><th class="num">Poisson</th><th class="num">Dispersión r</th>
        <th class="num">Media prevista / real</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="prose muted small">Backtest walk-forward de P(más de ${dec(line, 1)} córners): cada semana se proyecta solo
      con partidos anteriores. Se compara con la frecuencia base (el porcentaje de partidos con más de ${dec(line, 1)} en
      temporadas anteriores) y con una Poisson de la misma media; más bajo es mejor. La mejora es pequeña o nula:
      la proyección apenas añade información a "lo normal en la liga". La dispersión r alta (varianza = μ + μ²/r)
      indica que los córners totales están cerca de una Poisson una vez se conoce la media. Para que la proyección
      no empeore a la frecuencia base hay que encoger mucho los factores de cada equipo hacia la media; esos
      parámetros se eligieron con este mismo backtest, así que las cifras son algo optimistas.
      No hay cuotas de córners en la fuente, así que aquí no se calcula valor (SIN CUOTA).</p>`;
}

function renderVM() {
  const el = document.getElementById("view-vm");
  const d = state.vm;
  if (!d) { el.innerHTML = `<p class="empty">No se ha podido cargar la matriz de valor.</p>`; return; }
  const r = d.rules;
  const leagues = Object.entries(d.leagues);
  const nba = d.nba;
  const nbaSection = nba ? `
    <h2>NBA · ganador del partido</h2>
    ${nbaVmTable(nba.moneyline || [], nba.bookmaker)}
    <p class="muted small">${esc(nba.bookmaker)} publica las cuotas de la NBA más o menos un día antes de cada
      partido; hasta entonces el partido aparece como SIN CUOTA y solo se muestra el favorito del Elo.</p>` : "";
  const sections = leagues.map(([, e]) => `
    <h2>${esc(e.name)} · más/menos 2,5 goles</h2>
    ${goalsTable(e.goals || [])}
    ${(e.corners || []).length ? `<h3 class="sub-h">${esc(e.name)} · córners (sin cuotas)</h3>${cornersTable(e.corners)}` : ""}`).join("");
  el.innerHTML = `
    <p class="nota small">Matriz calculada de forma automática y determinista a partir de los modelos y las cuotas sin
      margen de Bet365 (fútbol)${nba ? ` y ${esc(nba.bookmaker)} (NBA)` : ""}. <b>VALOR</b>: EV &gt; ${pct(r.ev_min)} y el modelo entre ${Math.round(r.edge_min * 100)} y
      ${Math.round(r.edge_max * 100)} puntos por encima del mercado. <b>REVISAR</b>: diferencia &gt; ${Math.round(r.edge_max * 100)}
      puntos, o modelo &gt; ${pct(r.review_model_min)} con mercado &lt; ${pct(r.review_market_max)}.
      <b>Stake</b>: 1/4 de Kelly con tope del ${pct(r.stake_cap)} del bankroll. No es asesoramiento de apuestas: en el
      backtest estas señales no han ganado dinero (ver el historial más abajo).</p>
    <div class="legend"><span>EV = P. modelo × cuota − 1</span><span>Proyección: goles esperados del modelo / por xG de la
      temporada (— si no hay xG)</span><span>Desliza la tabla en horizontal en el móvil</span></div>
    ${sections}
    ${nbaSection}
    ${whyBlock(leagues, nba)}
    ${historyBlock(d.history)}
    ${nbaHistoryBlock(nba)}
    ${cornersBacktestBlock(leagues)}`;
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

    ${state.perfScope === "E0" ? footballInjuryPerfBlock(scope) : ""}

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

function footballInjuryPerfBlock(scope) {
  const r = scope.injuries;
  if (!r) {
    return `<h2>Ajuste por bajas</h2>
      <p class="empty">El ajuste por bajas de cada partido se guarda antes de jugarse desde el 14 de diciembre de 2026.
        Cuando haya partidos terminados con el ajuste registrado, aquí se comparará el modelo con y sin bajas.</p>`;
  }
  const better = r.model_injuries.log_loss < r.model.log_loss;
  return `<h2>Ajuste por bajas</h2>
    <div class="kpis">
      <div class="kpi"><div class="muted small">Log loss 1X2 con bajas</div>
        <div class="big">${num(r.model_injuries.log_loss)}</div>
        <div class="cmp">Sin bajas ${num(r.model.log_loss)}${r.bet365 ? ` · Bet365 ${num(r.bet365.log_loss)}` : ""} ·
          ${r.matches} partidos</div></div>
      <div class="kpi"><div class="muted small">Brier 1X2 con bajas</div>
        <div class="big">${num(r.model_injuries.brier)}</div>
        <div class="cmp">Sin bajas ${num(r.model.brier)}${r.bet365 ? ` · Bet365 ${num(r.bet365.brier)}` : ""}</div></div>
    </div>
    <p class="muted small prose">Partidos de la Premier jugados con el ajuste guardado antes del inicio
      (${r.adjusted_matches} con alguna baja que cuente). ${better
      ? "Por ahora el ajuste mejora al modelo sin bajas" : "Por ahora el ajuste no mejora al modelo sin bajas"}; con pocos
      partidos la diferencia puede ser ruido.</p>`;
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

    ${injuryPerfBlock(n)}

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

function injuryPerfBlock(n) {
  const r = n.injuries;
  if (!r) {
    return `<h2>Ajuste por bajas</h2>
      <p class="empty">Las bajas de cada partido se guardan antes de jugarse desde el 14 de diciembre de 2026. Cuando
        haya partidos terminados con bajas registradas, aquí se comparará el Elo solo con el Elo ajustado por bajas.</p>`;
  }
  const w = r.with_odds;
  const better = r.elo_injuries.log_loss < r.elo.log_loss;
  return `<h2>Ajuste por bajas</h2>
    <div class="kpis">
      <div class="kpi"><div class="muted small">Log loss con bajas</div>
        <div class="big">${num(r.elo_injuries.log_loss)}</div>
        <div class="cmp">Elo solo ${num(r.elo.log_loss)} · ${r.games} partidos</div></div>
      <div class="kpi"><div class="muted small">Brier con bajas</div>
        <div class="big">${num(r.elo_injuries.brier)}</div>
        <div class="cmp">Elo solo ${num(r.elo.brier)}</div></div>
      ${w ? `<div class="kpi"><div class="muted small">Log loss con cuotas guardadas</div>
        <div class="big">${num(w.elo_injuries)}</div>
        <div class="cmp">Elo solo ${num(w.elo)} · Pinnacle ${num(w.pinnacle)} · ${w.games} partidos</div></div>` : ""}
    </div>
    <p class="muted small prose">Solo partidos con las bajas guardadas antes de jugarse. ${better
      ? "Por ahora el ajuste mejora al Elo solo" : "Por ahora el ajuste no mejora al Elo solo"}; con pocos
      partidos la diferencia puede ser ruido.</p>`;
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
  Chart.defaults.font.family = color("--body") || "sans-serif";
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

// ------------------------------------------------------------------ resumen de cabecera

function renderSummary() {
  const el = document.getElementById("resumen");
  const all = SOURCES.flatMap((c) => state.data[c]?.matches ?? []);
  if (!el || !all.length) return;
  const flagged = all.filter((m) => m.flag).length;
  const thr = Object.values(state.data).find((d) => d?.model_params?.value_threshold)?.model_params.value_threshold ?? 0.05;
  const per = SOURCES.filter((c) => state.data[c]?.matches?.length)
    .map((c) => `${state.data[c].matches.length} ${c === "NBA" ? "NBA" : LEAGUES[c]}`).join(", ");
  el.innerHTML = `
    <li><b>${all.length}</b> partidos por jugar <span class="small">(${esc(per)})</span></li>
    <li class="marcados"><b>${flagged}</b> con el modelo a más de ${Math.round(thr * 100)} puntos de la casa</li>`;
}

// ------------------------------------------------------------------ hoy

const COMP_SHORT = { SP1: "LaLiga", E0: "Premier", NBA: "NBA" };
const TODAY_WINDOWS = [[24, "24 h"], [48, "48 h"], [168, "7 días"]];
const IN_PLAY_MS = { SP1: 2 * 3600e3, E0: 2 * 3600e3, NBA: 2.5 * 3600e3 }; // tras el inicio sigue en la lista

// football-data da la hora del Reino Unido; se pasa a un instante real para ordenar y mostrarla en tu zona.
function londonToDate(date, time) {
  const [y, mo, d] = date.split("-").map(Number);
  const [h, mi] = (time || "12:00").split(":").map(Number);
  const guess = Date.UTC(y, mo - 1, d, h, mi);
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London", hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit" }).formatToParts(new Date(guess)).map((p) => [p.type, p.value]));
  const asLondon = Date.UTC(+parts.year, +parts.month - 1, +parts.day, +parts.hour, +parts.minute);
  return new Date(guess - (asLondon - guess));
}

function kickoff(code, m) {
  if (code === "NBA") {
    return { at: m.tipoff ? new Date(m.tipoff) : new Date(`${m.date}T19:00:00-05:00`), hasTime: !!m.tipoff };
  }
  return { at: londonToDate(m.date, m.time), hasTime: !!m.time };
}

// Fila de la matriz de valor (más/menos 2,5 en fútbol, ganador en la NBA) del mismo partido.
function vmEntry(code, m) {
  const rows = code === "NBA" ? state.vm?.nba?.moneyline : state.vm?.leagues?.[code]?.goals;
  return (rows || []).find((r) => r.date === m.date && r.home === m.home && r.away === m.away) ?? null;
}

const nick = (code, team) => (code === "NBA" ? team.split(" ").slice(-1)[0] : team);

function injuryCount(list) {
  const out = (list || []).filter((p) => p.status === "Out" || p.status === "Suspended").length;
  return { out, doubt: (list || []).length - out };
}

// Etiquetas de lo que merece la pena mirar en un partido. Si devuelve alguna "hot", el partido es destacado.
function todayTags(it) {
  const { code, m, vm } = it;
  const tags = [];
  if (m.flag) {
    const side = code === "NBA" ? nick(code, m[m.flag]) : OUTCOME_LABEL[m.flag];
    tags.push({ hot: false, html: `<span class="badge" title="El modelo se separa de la casa sin margen">Modelo ${pp(m.value[m.flag])} en ${esc(side)}</span>` });
  }
  if (vm && (vm.status === "VALOR" || vm.status === "REVISAR")) {
    const what = vm.market === "moneyline" || code === "NBA"
      ? `gana ${nick(code, m[vm.pick])}` : `${SIDE_LABEL[vm.pick].toLowerCase()} 2,5`;
    tags.push({ hot: true, html: `${statusBadge(vm.status)} <span class="small">${esc(what)}</span>` });
  }
  if (m.injuries) {
    const h = injuryCount(m.injuries.home), a = injuryCount(m.injuries.away);
    const out = h.out + a.out;
    // En la NBA casi todos los equipos tienen 3+ bajas (contratos dobles, lesiones largas): solo destaca en fútbol.
    const many = code !== "NBA" && Math.max(h.out, a.out) >= 3;
    if (out || h.doubt + a.doubt) {
      const title = `${m.home}: ${h.out} bajas, ${h.doubt} en duda · ${m.away}: ${a.out} bajas, ${a.doubt} en duda`;
      tags.push({ hot: many, html: `<span class="tag${many ? " tag-warn" : ""}" title="${esc(title)}">Bajas ${h.out}–${a.out}${
        h.doubt + a.doubt ? ` <span class="muted">(+${h.doubt + a.doubt} dudas)</span>` : ""}</span>` });
    }
  }
  if (code === "NBA") {
    const b2b = [m.model.b2b_home && m.home, m.model.b2b_away && m.away].filter(Boolean).map((t) => nick(code, t));
    if (b2b.length) tags.push({ hot: false, html: `<span class="tag" title="Jugó el día anterior">Back-to-back: ${esc(b2b.join(", "))}</span>` });
  } else if (m.model.over25 != null) {
    tags.push({ hot: false, html: `<span class="tag">+2,5 goles ${pct(m.model.over25)}</span>` });
  }
  return tags;
}

function todayRow(it) {
  const { code, m, at, hasTime, started, tags } = it;
  const hot = tags.some((t) => t.hot);
  const fair = code === "NBA" ? m.pinnacle?.fair_prob : m.bet365?.fair_prob;
  const house = code === "NBA" ? "Pinnacle*" : "Bet365*";
  const draw = code === "NBA" ? bar2 : bar;
  const time = hasTime ? at.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }) : "–";
  const form = (k) => m.form?.[k]?.matches?.length
    ? `<span class="pills">${m.form[k].matches.map(formPill).join("")}</span>` : "";
  const formLine = m.form && (m.form.home || m.form.away)
    ? `<div class="t-form"><span>${form("home")}</span><span class="muted small">forma</span><span>${form("away")}</span></div>` : "";
  return `
    <article class="t-row${hot ? " flagged" : ""}">
      <div class="t-when">
        <b>${esc(time)}</b>
        <span class="comp comp-${code}">${COMP_SHORT[code]}</span>
        ${started ? `<span class="live">Empezado</span>` : ""}
      </div>
      <div class="t-main">
        <div class="t-teams"><span>${esc(nick(code, m.home))}</span><span class="vs">vs</span><span>${esc(nick(code, m.away))}</span></div>
        <div class="prob-row"><span class="label">${code === "NBA" && !m.model.elo_only ? "Elo" : "Modelo"}</span>${draw(m.model)}</div>
        ${fair ? `<div class="prob-row"><span class="label">${house}</span>${draw(fair)}</div>` : ""}
        ${formLine}
        ${tags.length ? `<div class="t-tags">${tags.map((t) => t.html).join("")}</div>` : ""}
      </div>
      <a class="t-more" href="#${code}" aria-label="Ver ${esc(m.home)} – ${esc(m.away)} en ${COMP_SHORT[code]}">Detalle →</a>
    </article>`;
}

function dayLabel(d, now) {
  const key = (x) => x.toLocaleDateString("es-ES");
  const tomorrow = new Date(now); tomorrow.setDate(now.getDate() + 1);
  const txt = d.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" });
  if (key(d) === key(now)) return `Hoy · ${txt}`;
  if (key(d) === key(tomorrow)) return `Mañana · ${txt}`;
  return txt.charAt(0).toUpperCase() + txt.slice(1);
}

function renderToday() {
  const el = document.getElementById("view-hoy");
  const now = new Date();
  const missing = SOURCES.filter((c) => !state.data[c]);
  const all = SOURCES.flatMap((code) => (state.data[code]?.matches ?? []).map((m) => {
    const { at, hasTime } = kickoff(code, m);
    const it = { code, m, at, hasTime, vm: vmEntry(code, m), started: at <= now };
    it.tags = todayTags(it);
    return it;
  })).filter((it) => it.at.getTime() > now.getTime() - IN_PLAY_MS[it.code]).sort((a, b) => a.at - b.at);

  const limit = now.getTime() + state.todayHours * 3600e3;
  const inWindow = all.filter((it) => it.at.getTime() <= limit);
  const highlighted = inWindow.filter((it) => it.tags.some((t) => t.hot));
  const shown = state.todayOnlyHighlights ? highlighted : inWindow;

  const groups = [];
  shown.forEach((it) => {
    const label = dayLabel(it.at, now);
    if (groups.at(-1)?.label !== label) groups.push({ label, items: [] });
    groups.at(-1).items.push(it);
  });

  const next = all.find((it) => it.at.getTime() > limit);
  const empty = inWindow.length
    ? `<p class="empty">Ningún partido destacado en las próximas ${esc(windowLabel())}.
        <button class="link" data-today-all>Ver todos (${inWindow.length})</button></p>`
    : `<p class="empty">No hay partidos en las próximas ${esc(windowLabel())}.${next
        ? ` El siguiente: <b>${esc(next.m.home)} – ${esc(next.m.away)}</b> (${COMP_SHORT[next.code]}),
           ${esc(formatTipoff(next.at.toISOString()))}.` : ""}
        ${state.todayHours < 168 ? `<button class="link" data-hours="168">Ver los próximos 7 días</button>` : ""}</p>`;

  el.innerHTML = `
    <h2>Lo que se juega</h2>
    ${missing.length ? `<p class="nota small">No se han podido cargar los datos de ${esc(missing.map((c) => COMP_SHORT[c]).join(" y "))};
      se muestra el resto.</p>` : ""}
    <div class="t-controls">
      <div class="segmented" role="group" aria-label="Ventana de tiempo">
        ${TODAY_WINDOWS.map(([h, l]) => `<button data-hours="${h}" aria-pressed="${h === state.todayHours}">${l}</button>`).join("")}
      </div>
      <div class="segmented" role="group" aria-label="Qué partidos">
        <button data-only="0" aria-pressed="${!state.todayOnlyHighlights}">Todos <span class="n">${inWindow.length}</span></button>
        <button data-only="1" aria-pressed="${state.todayOnlyHighlights}">Destacados <span class="n">${highlighted.length}</span></button>
      </div>
    </div>
    <div class="legend">
      <span><i style="background:var(--home)"></i>Local</span>
      <span><i style="background:var(--draw)"></i>Empate</span>
      <span><i style="background:var(--away)"></i>Visitante</span>
      <span>* Casa sin margen</span>
      <span>Horas en tu zona horaria</span>
    </div>
    ${groups.length ? groups.map((g) => `<h3 class="t-day">${esc(g.label)}</h3>
      <div class="t-list">${g.items.map(todayRow).join("")}</div>`).join("") : empty}
    <p class="muted small"><b>Destacados</b>: la <a href="#vm">matriz de valor</a> marca VALOR o REVISAR, o en fútbol
      un equipo tiene 3 o más bajas. La etiqueta amarilla «Modelo +x pp» indica que el modelo se separa de la casa más
      del umbral. Recuerda que en el backtest esas diferencias casi siempre son
      errores del modelo, no oportunidades (ver <a href="#perf">Rendimiento</a>). <b>Forma</b>: últimos partidos de
      cada equipo, el más reciente a la izquierda.</p>`;

  el.querySelectorAll("[data-hours]").forEach((b) => b.addEventListener("click", () => {
    state.todayHours = Number(b.dataset.hours); savePref("todayHours", b.dataset.hours); renderToday();
  }));
  el.querySelectorAll("[data-only]").forEach((b) => b.addEventListener("click", () => {
    state.todayOnlyHighlights = b.dataset.only === "1"; savePref("todayOnlyHighlights", b.dataset.only); renderToday();
  }));
  el.querySelector("[data-today-all]")?.addEventListener("click", () => {
    state.todayOnlyHighlights = false; savePref("todayOnlyHighlights", "0"); renderToday();
  });
}

function windowLabel() {
  return state.todayHours >= 168 ? "7 días" : `${state.todayHours} horas`;
}

// ------------------------------------------------------------------ navegación

function show(view) {
  if (!VIEWS.includes(view)) view = DEFAULT_VIEW;
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.view === view)));
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${view}`; });
  if (view === "perf") renderPerf();
  if (view === "hoy") renderToday();
}

function route() { show(location.hash.slice(1) || DEFAULT_VIEW); }

async function init() {
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.addEventListener("click", () => { location.hash = b.dataset.view; }));
  window.addEventListener("hashchange", route);

  const results = await Promise.allSettled([
    ...SOURCES.map((c) => fetchJSON(`data/predictions_${c}.json`)),
    fetchJSON("data/backtest_summary.json"),
    fetchJSON("data/value_matrix.json"),
  ]);
  SOURCES.forEach((c, i) => {
    if (results[i].status === "fulfilled") state.data[c] = results[i].value;
    else console.error(results[i].reason);
  });
  const [sum, vmRes] = results.slice(SOURCES.length);
  if (sum.status === "fulfilled") state.summary = sum.value; else console.error(sum.reason);
  if (vmRes.status === "fulfilled") state.vm = vmRes.value; else console.error(vmRes.reason);

  Object.keys(LEAGUES).forEach(renderLeague);
  renderNBA();
  renderVM();
  renderSummary();
  const gen = Object.values(state.data)[0]?.generated_at;
  if (gen) {
    document.getElementById("updated").textContent =
      `Actualizado: ${new Date(gen).toLocaleString("es-ES", { dateStyle: "long", timeStyle: "short" })}`;
  }
  route();
  // La ventana "próximas N horas" se mueve con el reloj: se recalcula cada 5 minutos si la pestaña está a la vista.
  setInterval(() => { if (!document.getElementById("view-hoy").hidden) renderToday(); }, 5 * 60e3);
}

init();
