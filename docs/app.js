"use strict";

// Los textos de la interfaz están en i18n.js (t, LANG, LOCALE, applyStaticTexts), que se carga antes.

const LEAGUES = { SP1: "LaLiga", E0: "Premier League", D1: "Bundesliga" };
const SOURCES = [...Object.keys(LEAGUES), "NBA"];
const VIEWS = ["hoy", ...SOURCES, "vm", "perf"];
const DEFAULT_VIEW = "hoy";
const OUTCOME_LABEL = { home: "1", draw: "X", away: "2" };
const sideText = (k) => t(`side.${k}`);

const state = { data: {}, summary: null, vm: null, status: null, live: null, perfScope: "ALL", chart: null, liveChart: null,
  todayHours: Number(readPref("todayHours")) || 48, todayOnlyHighlights: readPref("todayOnlyHighlights") === "1" };

// localStorage puede no existir o estar bloqueado (modo privado): las preferencias son opcionales.
function readPref(key) { try { return localStorage.getItem(key); } catch { return null; } }
function savePref(key, value) { try { localStorage.setItem(key, value); } catch { /* sin persistencia */ } }

// ------------------------------------------------------------------ utilidades (formatos según el idioma)

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Separador decimal: coma en español, punto en inglés. "%" con espacio en español ("45 %") y pegado en inglés.
const decSep = (s) => (LANG === "es" ? String(s).replace(".", ",") : String(s));
const PCT = () => (LANG === "es" ? " %" : "%");
const pct = (p, digits = 0) => (p == null ? "–" : `${decSep((p * 100).toFixed(digits))}${PCT()}`);
const pp = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${decSep((v * 100).toFixed(1))} pp`);
const num = (v, d = 4) => (v == null ? "–" : decSep(v.toFixed(d)));
const dec = (v, d = 2) => num(v, d);
const dec1 = (v) => (v == null ? "–" : decSep(v.toFixed(1)).replace(/[.,]0$/, ""));
const seasonLabel = (s) => (typeof s === "number" ? `${s}/${String(s + 1).slice(2)}` : `20${s.slice(0, 2)}/${s.slice(2)}`);
const signed = (v, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${decSep(Math.abs(v).toFixed(d))}`);
const int = (n) => n.toLocaleString(LOCALE());
const LINE25 = () => dec(2.5, 1);
const joinAnd = (list) => list.join(` ${t("and")} `);

function formatTipoff(iso) {
  const d = new Date(iso);
  return d.toLocaleString(LOCALE(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function formatDate(iso, time) {
  const d = new Date(`${iso}T00:00:00`);
  const txt = d.toLocaleDateString(LOCALE(), { weekday: "short", day: "numeric", month: "short" });
  return time ? `${txt} · ${time}` : txt;
}

const longDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(LOCALE(), { day: "numeric", month: "long", year: "numeric" });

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
    ? `<span class="badge" title="${esc(t("card.badgeTitle", pp(m.value[flag])))}">${t("card.badge", OUTCOME_LABEL[flag], pp(m.value[flag]))}</span>`
    : "";
  const values = m.value
    ? `<div class="values">${t("card.diff")} ` +
      ["home", "draw", "away"].map((k) =>
        `${OUTCOME_LABEL[k]} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      `</div>`
    : `<div class="values">${t("card.noOdds")}</div>`;
  return `
    <article class="card${flag ? " flagged" : ""}">
      <div class="card-top"><span class="muted small">${esc(formatDate(m.date, m.time))}</span>${badge}</div>
      <div class="teams">${esc(m.home)}<span class="vs">vs</span>${esc(m.away)}</div>
      <div class="prob-row"><span class="label">${t("model")}</span>${bar(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Bet365*</span>${bar(fair)}</div>` : ""}
      ${rawModelLine(m)}
      <div class="facts">
        <div>${t("card.xg")}<b>${num(m.model.xg_home, 2)} – ${num(m.model.xg_away, 2)}</b></div>
        <div>${t("card.topScore")}<b>${esc(m.model.top_score)}</b></div>
        <div>${t("card.over25", LINE25())}<b>${pct(m.model.over25)}</b>${fair?.over25 != null ? `<span class="muted">B365 ${pct(fair.over25)}</span>` : ""}</div>
      </div>
      ${values}
      ${formBlock(m)}
      ${injuriesBlock(m, false, goalImpact)}
    </article>`;
}

// Parte de los goles esperados que resta una baja (fútbol); solo se muestra desde 0,5 %.
function goalImpact(v) {
  return v >= 0.005
    ? ` <span class="impact" title="${esc(t("card.goalImpactTitle"))}">${t("card.goalImpact", pct(v, 1))}</span>`
    : "";
}

// Modelo sin bajas y lo que resta cada equipo (solo si el partido viene ajustado por bajas).
function rawModelLine(m) {
  const r = m.model_raw, adj = m.injury_adjustment;
  if (!r) return "";
  const lost = ["home", "away"].filter((k) => adj?.[k] >= 0.005)
    .map((k) => `−${pct(adj[k], 1)} ${esc(m[k])}`);
  return `<div class="values raw-model">${t("card.raw",
    `1 ${pct(r.home)} · X ${pct(r.draw)} · 2 ${pct(r.away)}`,
    `${num(r.xg_home, 2)} – ${num(r.xg_away, 2)}`,
    lost.length ? lost.join(", ") : null)}</div>`;
}

// ------------------------------------------------------------------ forma reciente (fútbol)

function formPill(g) {
  const stats = [
    g.possession != null && t("form.possession", `${dec1(g.possession)}${PCT()}`),
    g.shots != null && t("form.shots", g.shots, g.shots_on_target),
    g.corners != null && t("form.corners", g.corners),
  ].filter(Boolean).join(" · ");
  const title = `${formatDate(g.date)} · ${t("form.venue")[g.venue === "H" ? "H" : "A"]} vs ${g.opponent}: ` +
    `${g.goals_for}-${g.goals_against} (${t("form.result")[g.result]})${stats ? ` · ${stats}` : ""}`;
  return `<span class="pill r${g.result}" title="${esc(title)}">${t("form.letter")[g.result]}</span>`;
}

// Últimos partidos de cada equipo (V/E/D, del más reciente al más antiguo) y sus medias.
function formBlock(m) {
  if (!m.form || (!m.form.home && !m.form.away)) return "";
  const f = { home: m.form.home, away: m.form.away };
  const n = Math.max(f.home?.matches.length ?? 0, f.away?.matches.length ?? 0);
  const pills = (k, team) => `<div class="form-line"><span class="muted">${esc(team)}</span>` +
    (f[k] ? `<span class="pills">${f[k].matches.map(formPill).join("")}</span>` : ` <span class="muted">${t("form.noData")}</span>`) + "</div>";
  const pctFmt = (v) => (v == null ? "–" : `${dec1(v)}${PCT()}`);
  const keys = [["possession", pctFmt], ["shots", dec1], ["shots_on_target", dec1], ["shots_against", dec1],
    ["corners", dec1], ["goals_for", dec1], ["goals_against", dec1]];
  const labels = t("form.rows");
  const rows = keys.map(([key, fmt], i) =>
    `<tr><td>${labels[i]}</td><td class="num">${fmt(f.home?.avg[key])}</td><td class="num">${fmt(f.away?.avg[key])}</td></tr>`).join("");
  return `<div class="form">
    <b>${t("form.lastN", n)}</b>
    ${pills("home", m.home)}${pills("away", m.away)}
    <table class="form-avg"><thead><tr><th>${t("form.avg")}</th><th class="num">${t("form.home")}</th><th class="num">${t("form.away")}</th></tr></thead>
      <tbody>${rows}</tbody></table>
  </div>`;
}

function recentTable(rows) {
  if (!rows.length) return `<p class="empty">${t("recent.empty")}</p>`;
  const body = rows.map((m) => {
    const o = m.result.outcome;
    const pm = m.model[o];
    const pb = m.bet365?.fair_prob?.[o];
    const better = pb == null ? "" : pm > pb ? "modelo" : "bet365";
    return `<tr${m.provisional ? ` class="provisional"` : ""}>
      <td>${esc(formatDate(m.date))}</td>
      <td>${esc(m.home)} – ${esc(m.away)}</td>
      <td class="num"><b>${m.result.home_goals}-${m.result.away_goals}</b>${m.provisional
        ? ` <span class="tag prov" title="${esc(t("recent.provTitle"))}">${t("recent.prov")}</span>` : ""}</td>
      <td class="num ${better === "modelo" ? "better" : ""}">${pct(pm)}</td>
      <td class="num ${better === "bet365" ? "better" : ""}">${pct(pb)}</td>
      <td class="num">${esc(m.model.top_score)}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>${t("th.date")}</th><th>${t("th.match")}</th><th class="num">${t("th.result")}</th>
      <th class="num">${t("recent.pModel")}</th><th class="num">${t("recent.pBet365")}</th><th class="num">${t("recent.topScore")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <p class="muted small">${t("recent.note")}</p>`;
}

// Fecha del último resultado que ha publicado football-data.co.uk (va con unos días de retraso). Los
// provisionales (marcador de ESPN) no cuentan: se explican aparte.
function resultsUntil(rows) {
  const official = (rows ?? []).filter((m) => !m.provisional);
  const nProv = (rows ?? []).length - official.length;
  if (!official.length) return "";
  const last = official.reduce((max, m) => (m.date > max ? m.date : max), official[0].date);
  return `<p class="nota small">${nProv ? t("recent.untilProv", longDate(last), nProv) : t("recent.until", longDate(last))}</p>`;
}

function renderLeague(code) {
  const el = document.getElementById(`view-${code}`);
  const d = state.data[code];
  if (!d) { el.innerHTML = `<p class="empty">${t("loadError", LEAGUES[code])}</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `<div class="cards">${d.matches.map(matchCard).join("")}</div>`
    : `<p class="empty">${t("league.noMatches")}</p>`;
  el.innerHTML = `
    <h2>${t("league.title", esc(d.name))}</h2>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home1")}</span>
      <span><i style="background:var(--draw)"></i>${t("legend.drawX")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away2")}</span>
      <span>${t("legend.bet365")}</span>
    </div>
    ${cards}
    <p class="muted small">${t("league.flagged", Math.round(threshold * 100), d.model_params?.market_favorite_only)}
    ${d.injuries_ok
      ? `${t("league.injuries", esc(d.injuries_source))} ${footballAdjText(d)}`
      : d.injuries_source ? t("league.injuriesFailed") : t("league.injuriesNone")}
    ${d.form_ok ? t("league.form", esc(d.form_source)) : d.form_source ? t("league.formFailed") : ""}</p>
    <h2>${t("lastResults")}</h2>
    ${resultsUntil(d.recent)}
    ${recentTable(d.recent)}`;
}

function footballAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return t("league.adjNone");
  const g = a.market_gap;
  return t("league.adj", {
    scale: decSep(String(a.scale)), keepTotal: a.keep_total,
    gap: g ? { matches: g.matches, withInj: dec(g.model_injuries * 100, 1), without: dec(g.model * 100, 1) } : null,
  });
}

// ------------------------------------------------------------------ NBA

function bar2(p) {
  const seg = (cls, v) => {
    const w = Math.max(0, v * 100);
    return `<span class="${cls}" style="width:${w}%">${w >= 12 ? Math.round(w) : ""}</span>`;
  };
  return `<div class="bar" role="img" aria-label="${esc(t("nba.barLabel", pct(p.home), pct(p.away)))}">` +
    seg("h", p.home) + seg("a", p.away) + "</div>";
}

function spreadText(spread, home, away) {
  if (spread == null) return "–";
  const fav = spread >= 0 ? home : away;
  return `${esc(fav.split(" ").slice(-1)[0])} +${dec(Math.abs(spread), 1)}`;
}

const pointsImpact = (v) => (v >= 0.05
  ? ` <span class="impact" title="${esc(t("inj.pointsTitle"))}">${t("inj.points", dec1(v))}</span>` : "");

function injuryItem(p, fmtImpact = pointsImpact) {
  const st = (t("inj.status")[p.status] ?? p.status) + (p.chance != null ? ` (${Math.round(p.chance)}${PCT()})` : "");
  const extra = [p.position, p.injury].filter(Boolean).join(", ");
  const title = [p.comment, p.return_date && t("inj.return", formatDate(p.return_date))].filter(Boolean).join(" · ");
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
      (list.length ? `<ul>${list.map((p) => injuryItem(p, fmtImpact)).join("")}</ul>` : ` <span class="muted">${t("inj.none")}</span>`) + "</div>";
  };
  return `<div class="injuries"><b>${t("inj.title")}</b>${side("home", m.home)}${side("away", m.away)}</div>`;
}

function nbaCard(m) {
  const flag = m.flag;
  const fair = m.pinnacle?.fair_prob;
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date);
  const model = m.model.elo_only ? t("model") : "Elo";
  const badge = flag
    ? `<span class="badge" title="${esc(t("nba.badgeTitle", pp(m.value[flag])))}">${t("nba.badge", sideText(flag), pp(m.value[flag]))}</span>`
    : "";
  const values = m.value
    ? `<div class="values">${t("nba.diff", model)} ` +
      ["home", "away"].map((k) =>
        `${sideText(k)} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      ` <span class="muted">${t("nba.odds", num(m.pinnacle.odds.home, 2), num(m.pinnacle.odds.away, 2))}</span></div>`
    : `<div class="values">${t("nba.noOdds")}</div>`;
  const b2b = [m.model.b2b_home && sideText("home"), m.model.b2b_away && sideText("away")].filter(Boolean);
  const ip = m.injury_points;
  const lost = ip ? ["home", "away"].filter((k) => ip[k] >= 0.05)
    .map((k) => t("nba.lostPts", dec1(ip[k]), esc(nick("NBA", m[k])))) : [];
  const adjusted = m.model.elo_only
    ? `<div class="values">${t("nba.eloOnly", pct(m.model.elo_only.home), lost.length ? lost.join(", ") : null)}</div>`
    : "";
  return `
    <article class="card${flag ? " flagged" : ""}">
      <div class="card-top"><span class="muted small">${esc(when)}${m.postseason ? ` · ${t("nba.playoffs")}` : ""}</span>${badge}</div>
      <div class="teams">${esc(m.home)}<span class="vs">vs</span>${esc(m.away)}</div>
      <div class="prob-row"><span class="label">${model}</span>${bar2(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Pinnacle*</span>${bar2(fair)}</div>` : ""}
      <div class="facts">
        <div title="${esc(t("nba.spreadTitle"))}">${t("nba.spread")}<b>${spreadText(m.model.spread, m.home, m.away)}</b></div>
        <div title="${esc(t("nba.eloTitle"))}">Elo<b>${Math.round(m.model.elo_home)}–${Math.round(m.model.elo_away)}</b></div>
        <div title="${esc(t("nba.b2bTitle"))}">Back-to-back<b>${b2b.length ? esc(joinAnd(b2b)) : t("nba.no")}</b></div>
        ${pointsFacts(m)}
      </div>
      ${values}
      ${adjusted}
      ${injuriesBlock(m)}
    </article>`;
}

// Puntos esperados (modelo de puntos para el total, Elo para la diferencia), como los goles del fútbol.
function pointsFacts(m) {
  const p = m.points;
  if (!p) return "";
  const fair = m.pinnacle_total?.fair_prob;
  const over = p.line != null
    ? `<div title="${esc(t("nba.overTitle"))}">${t("nba.over", dec(p.line, 1))}<b>${pct(p.over)}</b>${fair
      ? `<span class="muted">Pin. ${pct(fair.over)}</span>` : ""}</div>`
    : `<div title="${esc(t("nba.overTitle"))}">${t("nba.line")}<b>–</b><span class="muted">${t("nba.noLine")}</span></div>`;
  return `<div title="${esc(t("nba.ptsTitle"))}">${t("nba.pts")}<b>${dec(p.home, 1)} – ${dec(p.away, 1)}</b></div>
    <div title="${esc(t("nba.totalTitle", dec(p.sd, 1)))}">${t("nba.total")}<b>${dec(p.total, 1)}</b>${
      p.total_no_injuries != null && p.total_no_injuries - p.total >= 0.05
        ? `<span class="muted">${t("nba.totalNoInj", dec(p.total_no_injuries, 1))}</span>` : ""}</div>
    ${over}`;
}

function nbaRecentTable(rows) {
  if (!rows.length) return `<p class="empty">${t("nba.recentEmpty")}</p>`;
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
      <td class="num">${m.points ? dec(m.points.total, 1) : "–"}</td>
      <td class="num">${m.result.home_score + m.result.away_score}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>${t("th.date")}</th><th>${t("th.match")}</th><th class="num">${t("th.result")}</th>
      <th class="num">${t("nba.pElo")}</th><th class="num">${t("nba.pPinnacle")}</th>
      <th class="num">${t("nba.spreadPred")}</th><th class="num">${t("nba.spreadReal")}</th>
      <th class="num">${t("nba.totalPred")}</th><th class="num">${t("nba.totalReal")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <p class="muted small">${t("nba.recentNote")}</p>`;
}

function injuryAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return d.injuries_source ? t("nba.adjFailed") : "";
  const g = a.market_gap;
  return t("nba.adj", {
    ppgs: dec(a.points_per_game_score, 1), source: esc(a.source), repl: dec1(a.replacement_game_score),
    offense: a.offense_share != null ? pct(a.offense_share) : null,
    gap: g ? { games: g.games, withInj: dec(g.elo_injuries * 100, 1), without: dec(g.elo * 100, 1) } : null,
  });
}

function oddsSinceText(d) {
  return d ? t("oddsSince", longDate(d)) : t("oddsFromNow");
}

function renderNBA() {
  const el = document.getElementById("view-NBA");
  const d = state.data.NBA;
  if (!d) { el.innerHTML = `<p class="empty">${t("loadError", t("theNBA"))}</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `<div class="cards">${d.matches.map(nbaCard).join("")}</div>`
    : `<p class="empty">${t("nba.noMatches")}</p>`;
  el.innerHTML = `
    <h2>${t("nba.title")}</h2>
    <p class="nota small">${t("nba.reference", oddsSinceText(d.odds_since))}</p>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away")}</span>
      <span>${t("legend.pinnacle")}</span>
      <span>${t("legend.localTime")}</span>
    </div>
    ${cards}
    <p class="muted small">${t("nba.flagged", Math.round(threshold * 100), d.model_params?.b2b_penalty ?? 0)}
    ${d.injuries_source
      ? t("nba.injuries", esc(d.injuries_source), d.injuries_updated ? esc(formatTipoff(d.injuries_updated)) : null)
      : t("nba.injuriesFailed")}
    ${injuryAdjText(d)}</p>
    ${d.matches.some((m) => m.points) ? `<p class="muted small">${t("nba.pointsNote", d.model_params?.points?.window_days)}</p>` : ""}
    <h2>${t("lastResults")}</h2>
    ${nbaRecentTable(d.recent)}`;
}


// ------------------------------------------------------------------ matriz de valor

// Los estados llegan del JSON en español (VALOR, REVISAR...): son la clave; t("status") da la etiqueta visible.
const STATUS_CLASS = { "VALOR": "st-value", "REVISAR": "st-review", "SIN VALOR": "st-none",
  "SIN DATOS": "st-na", "SIN CUOTA": "st-na" };
const evText = (v) => (v == null ? "–" : `${signed(v * 100, 1)}${PCT()}`);

function statusBadge(s) {
  return `<span class="status ${STATUS_CLASS[s] || "st-na"}">${esc(t("status")[s] ?? s)}</span>`;
}

function matchCell(m) {
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date, m.time);
  return `<td class="match"><span class="muted small">${esc(when)}</span>
    <span class="t">${esc(m.home)}</span><span class="t">${esc(m.away)}</span></td>`;
}

function goalsTable(rows) {
  if (!rows.length) return `<p class="empty">${t("vm.noMatches")}</p>`;
  const body = rows.map((m) => {
    const side = m.pick;
    const pr = m.projection || {};
    const proj = `${dec(pr.model_total)} <span class="muted">/ ${dec(pr.xg_total)}</span>`;
    if (!side) {
      return `<tr>${matchCell(m)}<td>${t("vm.overUnder")}</td><td class="num">${LINE25()}</td><td class="num">–</td>
        <td class="num">${proj}</td><td class="num">${pct(m.p_model?.over)} <span class="muted small">${t("vm.over")}</span></td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${t("vm.side")[side]}</td>
      <td class="num">${LINE25()}</td>
      <td class="num">${dec(m.odds[side])}<span class="sub">${t("vm.margin", pct(m.margin, 1))}</span></td>
      <td class="num">${proj}</td>
      <td class="num">${pct(m.p_model[side], 1)}</td>
      <td class="num">${pct(m.p_fair[side], 1)}</td>
      <td class="num ${m.ev[side] > 0 ? "pos" : ""}">${evText(m.ev[side])}</td>
      <td>${statusBadge(m.status)}</td>
      <td class="num">${m.stake ? pct(m.stake, 1) : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>${t("th.match")}</th><th>${t("vm.th.market")}</th><th class="num">${t("vm.th.line")}</th><th class="num">${t("vm.th.odds", "Bet365")}</th>
      <th class="num">${t("vm.th.projection")}<span class="sub">${t("vm.th.projSub")}</span></th><th class="num">${t("vm.th.pModel")}</th>
      <th class="num">${t("vm.th.pFair")}</th><th class="num">${t("vm.th.ev")}</th><th>${t("th.status")}</th><th class="num">${t("vm.th.stake")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function nbaSpread(m) {
  const sp = m.projection?.spread;
  if (sp == null) return "–";
  const fav = sp >= 0 ? m.home : m.away;
  const b2b = [m.projection.b2b_home && m.home, m.projection.b2b_away && m.away].filter(Boolean);
  return `${esc(fav)} ${dec(Math.abs(sp), 1)}${b2b.length
    ? `<span class="sub">${t("vm.b2b", esc(b2b.join(", ")))}</span>` : ""}`;
}

function nbaVmTable(rows, bookmaker) {
  if (!rows.length) return `<p class="empty">${t("nba.noMatches")}</p>`;
  const body = rows.map((m) => {
    const side = m.pick;
    if (!side) {
      const fav = m.p_model?.home >= 0.5 ? "home" : "away";
      return `<tr>${matchCell(m)}<td class="muted">${esc(m[fav])} <span class="small">(${t("vm.favourite")})</span></td>
        <td class="num">–</td><td class="num">${nbaSpread(m)}</td><td class="num">${pct(m.p_model?.[fav], 1)}</td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${esc(m[side])}</td>
      <td class="num">${dec(m.odds[side])}<span class="sub">${t("vm.margin", pct(m.margin, 1))}</span></td>
      <td class="num">${nbaSpread(m)}</td>
      <td class="num">${pct(m.p_model[side], 1)}</td>
      <td class="num">${pct(m.p_fair[side], 1)}</td>
      <td class="num ${m.ev[side] > 0 ? "pos" : ""}">${evText(m.ev[side])}</td>
      <td>${statusBadge(m.status)}</td>
      <td class="num">${m.stake ? pct(m.stake, 1) : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>${t("th.match")}</th><th>${t("vm.th.winner")}</th><th class="num">${t("vm.th.odds", esc(bookmaker))}</th>
      <th class="num">${t("vm.th.spread")}<span class="sub">${t("vm.th.spreadSub")}</span></th><th class="num">${t("vm.th.pModel")}</th>
      <th class="num">${t("vm.th.pFair")}</th><th class="num">${t("vm.th.ev")}</th><th>${t("th.status")}</th><th class="num">${t("vm.th.stake")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function nbaTotalsTable(rows, bookmaker) {
  if (!rows.length) return `<p class="empty">${t("nba.noMatches")}</p>`;
  const proj = (m) => {
    const pr = m.projection || {};
    return pr.total == null ? "–"
      : `${dec(pr.total, 1)}<span class="sub">${dec(pr.home, 1)} – ${dec(pr.away, 1)}</span>`;
  };
  const body = rows.map((m) => {
    const side = m.pick;
    if (!side) {
      return `<tr>${matchCell(m)}<td>${t("vm.overUnder")}</td><td class="num">${m.line != null ? dec(m.line, 1) : "–"}</td>
        <td class="num">–</td><td class="num">${proj(m)}</td><td class="num">–</td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${t("vm.side")[side]}</td>
      <td class="num">${dec(m.line, 1)}</td>
      <td class="num">${dec(m.odds[side])}<span class="sub">${t("vm.margin", pct(m.margin, 1))}</span></td>
      <td class="num">${proj(m)}</td>
      <td class="num">${pct(m.p_model[side], 1)}</td>
      <td class="num">${pct(m.p_fair[side], 1)}</td>
      <td class="num ${m.ev[side] > 0 ? "pos" : ""}">${evText(m.ev[side])}</td>
      <td>${statusBadge(m.status)}</td>
      <td class="num">${m.stake ? pct(m.stake, 1) : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table class="vm-table">
    <thead><tr><th>${t("th.match")}</th><th>${t("vm.th.market")}</th><th class="num">${t("vm.th.line")}</th><th class="num">${t("vm.th.odds", esc(bookmaker))}</th>
      <th class="num">${t("vm.th.projection")}<span class="sub">${t("vm.th.projPts")}</span></th><th class="num">${t("vm.th.pModel")}</th>
      <th class="num">${t("vm.th.pFair")}</th><th class="num">${t("vm.th.ev")}</th><th>${t("th.status")}</th><th class="num">${t("vm.th.stake")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function statusRows(h) {
  return ["VALOR", "SIN VALOR", "REVISAR"].map((s) => {
    const r = h.by_status[s];
    return `<tr><td>${statusBadge(s)}</td>
      <td class="num ${r.roi > 0 ? "pos" : r.roi < 0 ? "neg" : ""}"><b>${evText(r.roi)}</b></td>
      <td class="num">${r.picks}</td><td class="num">${r.hits}</td><td class="num">${pct(r.hit_rate, 1)}</td></tr>`;
  }).join("");
}

const statusHead = () => `<thead><tr><th>${t("th.status")}</th><th class="num">ROI<span class="sub">${t("th.flat")}</span></th>
  <th class="num">Picks</th><th class="num">${t("th.hits")}</th><th class="num">%</th></tr></thead>`;

function nbaHistoryBlock(nba, key = "history", title = "vm.nbaHistTitle") {
  const h = nba?.[key];
  if (!h || !h.matches) return "";
  return `
    <h3 class="sub-h">${t(title, esc(nba.bookmaker))}</h3>
    <div class="table-scroll narrow"><table>
      ${statusHead()}
      <tbody>${statusRows(h)}</tbody></table></div>
    <p class="prose muted small">${t("vm.nbaHistNote", h.matches, h.since ? esc(formatDate(h.since)) : null)}</p>`;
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
    <thead><tr><th>${t("th.match")}</th><th class="num">${t("vm.th.line")}</th><th class="num">${t("vm.th.projection")}<span class="sub">${t("vm.th.projCorners")}</span></th>
      <th class="num">${t("vm.th.pOver")}</th><th class="num">${t("vm.th.pUnder")}</th><th>${t("th.status")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

// "El porqué" de VALOR y REVISAR, montado a partir de los números de value_matrix.json (p_model, p_fair, odds,
// ev, stake, projection) y de sus reglas, para poder darlo en cada idioma. Es la misma frase que genera
// value_matrix.explain / explain_nba en Python (que se sigue guardando en español en el campo "why" del JSON).
function whyText(g, rules, bookmaker) {
  const side = g.pick;
  if (!side || (g.status !== "VALOR" && g.status !== "REVISAR")) return null;
  const pm = g.p_model[side], pf = g.p_fair[side];
  const proj = g.projection || {};
  let market, context;
  if (g.market === "moneyline") {
    market = t("why.nbaMarket", g[side]);
    const parts = [];
    if (proj.spread != null) {
      parts.push(t("why.nbaSpread", proj.spread >= 0 ? g.home : g.away, dec(Math.abs(proj.spread), 1)));
    }
    const b2b = ["home", "away"].filter((k) => proj[`b2b_${k}`]).map((k) => g[k]);
    if (b2b.length) parts.push(t("why.nbaB2b", joinAnd(b2b)));
    const lost = ["home", "away"].filter((k) => proj[`injury_${k}`] != null && proj[`injury_${k}`] >= 0.05)
      .map((k) => t("why.nbaInjury", dec(proj[`injury_${k}`], 1), g[k]));
    if (lost.length) parts.push(t("why.nbaInjuries", joinAnd(lost)));
    context = parts.join(" ");
  } else if (g.market === "total_points") {
    market = t("why.nbaTotalMarket", t("vm.side")[side].toLowerCase(), dec(g.line, 1));
    context = t("why.nbaTotalContext", dec(proj.total, 1), g.home, dec(proj.home, 1), g.away, dec(proj.away, 1));
    const lostTotal = proj.total_no_injuries != null ? proj.total_no_injuries - proj.total : 0;
    if (lostTotal >= 0.05) context += ` ${t("why.nbaTotalInjuries", dec(lostTotal, 1))}`;
  } else {
    market = t("why.goalsMarket", t("vm.side")[side].toLowerCase(), LINE25());
    context = t("why.goalsContext", dec(proj.model_total), proj.xg_total != null ? dec(proj.xg_total) : null);
  }
  const base = t("why.base", pct(pm), market, bookmaker, pct(pf), signed((pm - pf) * 100));
  const head = context ? `${base} ${context}` : base;
  if (g.status === "VALOR") {
    return `${head} ${t("why.value", dec(g.odds[side]), evText(g.ev[side]), pct(g.stake, 1), pct(rules.stake_cap))}`;
  }
  const reasons = [];
  if (pm - pf > rules.edge_max) reasons.push(t("why.reasonEdge", Math.round(rules.edge_max * 100)));
  if (pm > rules.review_model_min && pf < rules.review_market_max) {
    reasons.push(t("why.reasonExtreme", pct(rules.review_model_min), pct(rules.review_market_max)));
  }
  return `${head} ${t("why.review", joinAnd(reasons))}`;
}

function whyBlock(leagues, nba, rules) {
  const all = leagues.flatMap(([, e]) => (e.goals || []).map((g) => ({ ...g, league: e.name, book: "Bet365" })))
    .concat((nba?.moneyline || []).map((g) => ({ ...g, league: "NBA", book: nba.bookmaker })))
    .concat((nba?.totals || []).map((g) => ({ ...g, league: "NBA", book: nba.bookmaker })));
  const withWhy = all.map((g) => ({ ...g, text: whyText(g, rules, g.book) })).filter((g) => g.text);
  const value = withWhy.filter((g) => g.status === "VALOR");
  const review = withWhy.filter((g) => g.status === "REVISAR");
  const item = (g) => `<li><b>${esc(g.home)} – ${esc(g.away)}</b> <span class="muted">(${esc(g.league)},
    ${g.market === "moneyline" ? esc(t("vm.whyWins", g[g.pick]))
      : g.market === "total_points" ? t("vm.whyPoints", t("vm.side")[g.pick].toLowerCase(), dec(g.line, 1))
      : `${t("vm.side")[g.pick].toLowerCase()} ${LINE25()}`})</span>:
    ${esc(g.text)}</li>`;
  return `
    <h2>${t("vm.whyTitle")}</h2>
    ${value.length ? `<ul class="prose why">${value.map(item).join("")}</ul>`
      : `<p class="muted">${t("vm.whyNone")}</p>`}
    <h3>${t("vm.reviewTitle")}</h3>
    <p class="prose">${t("vm.reviewText")}</p>
    ${review.length ? `<ul class="prose why">${review.map(item).join("")}</ul>` : ""}`;
}

function historyBlock(h) {
  if (!h) return `<h2>${t("vm.historyTitle")}</h2><p class="empty">${t("vm.historyEmpty")}</p>`;
  const seasons = (h.seasons || []).map(seasonLabel);
  const ll = h.ou_log_loss || {};
  const roi12 = h.roi_1x2_value;
  const v = h.by_status["VALOR"], rv = h.by_status["REVISAR"];
  return `
    <h2>${t("vm.historyBacktest", seasons.length ? t("vm.range", seasons[0], seasons[seasons.length - 1]) : "")}</h2>
    <div class="table-scroll narrow"><table>
      ${statusHead()}
      <tbody>${statusRows(h)}</tbody></table></div>
    <div class="prose">
      <p>${t("vm.historyText1", pct(Math.abs(v.roi ?? 0), 1), rv.roi > 0 ? rv.picks : null)}</p>
      <p>${t("vm.historyText2", num(ll.model, 3), num(ll.bet365, 3), roi12 ? evText(roi12.roi) : "–", roi12 ? roi12.bets : null)}</p>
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
    <h2>${t("vm.cornersTitle")}</h2>
    <div class="table-scroll narrow"><table>
      <thead><tr><th>${t("vm.th.league")}</th><th class="num">${t("th.matches")}</th><th class="num">${t("vm.th.llNB")}</th>
        <th class="num">${t("vm.th.base")}</th><th class="num">Poisson</th><th class="num">${t("vm.th.dispersion")}</th>
        <th class="num">${t("vm.th.meanPred")}</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="prose muted small">${t("vm.cornersText", dec(line, 1))}</p>`;
}

function renderVM() {
  const el = document.getElementById("view-vm");
  const d = state.vm;
  if (!d) { el.innerHTML = `<p class="empty">${t("vm.loadError")}</p>`; return; }
  const r = d.rules;
  const leagues = Object.entries(d.leagues);
  const nba = d.nba;
  const nbaSection = nba ? `
    <h2>${t("vm.nbaTitle")}</h2>
    ${nbaVmTable(nba.moneyline || [], nba.bookmaker)}
    <p class="muted small">${t("vm.nbaNote", esc(nba.bookmaker))}</p>
    ${nba.totals ? `<h2>${t("vm.nbaTotalsTitle")}</h2>
    ${nbaTotalsTable(nba.totals, nba.bookmaker)}
    <p class="muted small">${t("vm.nbaTotalsNote", esc(nba.bookmaker))}</p>` : ""}` : "";
  const sections = leagues.map(([, e]) => `
    <h2>${t("vm.goalsTitle", esc(e.name), LINE25())}</h2>
    ${goalsTable(e.goals || [])}
    ${(e.corners || []).length ? `<h3 class="sub-h">${t("vm.cornersSub", esc(e.name))}</h3>${cornersTable(e.corners)}` : ""}`).join("");
  el.innerHTML = `
    <p class="nota small">${t("vm.intro", {
      nbaBook: nba ? esc(nba.bookmaker) : null, evMin: pct(r.ev_min),
      edgeMin: Math.round(r.edge_min * 100), edgeMax: Math.round(r.edge_max * 100),
      reviewModel: pct(r.review_model_min), reviewMarket: pct(r.review_market_max), cap: pct(r.stake_cap) })}</p>
    <div class="legend"><span>${t("vm.legendEv")}</span><span>${t("vm.legendProj")}</span><span>${t("vm.legendScroll")}</span></div>
    ${sections}
    ${nbaSection}
    ${whyBlock(leagues, nba, r)}
    ${historyBlock(d.history)}
    ${nbaHistoryBlock(nba)}
    ${nbaHistoryBlock(nba, "totals_history", "vm.nbaTotalsHistTitle")}
    ${cornersBacktestBlock(leagues)}`;
}

// ------------------------------------------------------------------ rendimiento

function kpi(label, big, cmp) {
  return `<div class="kpi"><div class="muted small">${label}</div><div class="big">${big}</div><div class="cmp">${cmp}</div></div>`;
}

function renderPerf() {
  const el = document.getElementById("view-perf");
  const s = state.summary;
  if (!s) { el.innerHTML = `<p class="empty">${t("perf.loadError")}</p>`; return; }
  if (state.perfScope === "NBA" && s.nba) { renderPerfNBA(el, s.nba); return; }
  if (state.perfScope === "NBA") state.perfScope = "ALL";
  if (!s.leagues[state.perfScope]) state.perfScope = "ALL";   // liga aún sin backtest publicado
  const scope = s.leagues[state.perfScope];
  const m = scope.model, bo = scope.bet365_open, bc = scope.bet365_close, u = scope.baseline_uniform;
  const roi = m.roi_value_bets;
  const seasons = s.seasons.map(seasonLabel);
  const close = t("perf.close"), rnd = t("random");

  el.innerHTML = `
    <h2>${t("perf.title")}</h2>
    ${scopeButtons(s)}
    ${liveBlock()}

    <h2>${t("perf.btTitle")}</h2>
    <p class="muted prose">${t("seasonsRange", seasons[0], seasons[seasons.length - 1])}
      ${t("perf.intro", int(scope.matches))}</p>
    <div class="kpis">
      ${kpi(t("perf.ll1x2"), num(m.log_loss), `Bet365 ${num(bo.log_loss)} · ${close} ${num(bc.log_loss)} · ${rnd} ${num(u.log_loss)}`)}
      ${kpi(t("perf.brier1x2"), num(m.brier), `Bet365 ${num(bo.brier)} · ${close} ${num(bc.brier)} · ${rnd} ${num(u.brier)}`)}
      ${kpi(t("perf.llOu", LINE25()), num(m.log_loss_over25), `Bet365 ${num(bo.log_loss_over25)}`)}
      ${kpi(t("perf.roi"), pct(roi.roi, 1), t("unitBets", roi.bets, num(roi.profit, 1)))}
    </div>

    ${state.perfScope === "E0" ? footballInjuryPerfBlock(scope) : ""}

    <h2>${t("perf.calibTitle")}</h2>
    <p class="muted small prose">${t("perf.calibText")}</p>
    <div class="chart-box"><canvas id="calib" aria-label="${esc(t("perf.calibLabel"))}"></canvas></div>

    <h2>${t("perf.bySeason")}</h2>
    <div class="table-scroll"><table>
      <thead><tr><th>${t("th.season")}</th><th class="num">${t("th.matches")}</th><th class="num">${t("perf.llModel")}</th>
        <th class="num">${t("perf.llBet365")}</th><th class="num">${t("perf.brierModel")}</th><th class="num">${t("perf.brierBet365")}</th></tr></thead>
      <tbody>${scope.by_season.map((r) => `<tr><td>${seasonLabel(r.season)}</td><td class="num">${r.matches}</td>
        <td class="num">${num(r.model_log_loss)}</td><td class="num">${num(r.bet365_log_loss)}</td>
        <td class="num">${num(r.model_brier)}</td><td class="num">${num(r.bet365_brier)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h2>${t("perf.howTo")}</h2>
    <ul class="prose">${t("perf.howItems", {
      uniform: num(u.log_loss), threshold: Math.round(s.model.value_threshold * 100), type: esc(s.model.type),
      xi: decSep(String(s.model.time_decay_xi)), window: s.model.train_window_days,
      fav: s.model.market_favorite_only, shots: s.model.shots_weight ? Math.round(s.model.shots_weight * 100) : 0,
      sharpen: decSep(String(s.model.sharpen ?? 1)), margin: s.model.margin_method,
    }).map((li) => `<li>${li}</li>`).join("")}</ul>`;

  bindScopes(el);
  drawCalibration([[t("model"), scope.model.calibration, "--home"], ["Bet365", scope.bet365_open.calibration, "--away"]]);
  drawLive();
}

function footballInjuryPerfBlock(scope) {
  const r = scope.injuries;
  if (!r) return `<h2>${t("perf.injTitle")}</h2><p class="empty">${t("perf.injEmptyFootball")}</p>`;
  const better = r.model_injuries.log_loss < r.model.log_loss;
  const without = t("perf.withoutInj");
  return `<h2>${t("perf.injTitle")}</h2>
    <div class="kpis">
      ${kpi(t("perf.llWithInj"), num(r.model_injuries.log_loss),
        `${without} ${num(r.model.log_loss)}${r.bet365 ? ` · Bet365 ${num(r.bet365.log_loss)}` : ""} · ${t("perf.nMatches", r.matches)}`)}
      ${kpi(t("perf.brierWithInj"), num(r.model_injuries.brier),
        `${without} ${num(r.model.brier)}${r.bet365 ? ` · Bet365 ${num(r.bet365.brier)}` : ""}`)}
    </div>
    <p class="muted small prose">${t("perf.injFootballNote", r.adjusted_matches, better)}</p>`;
}

function scopeButtons(s) {
  const scopes = [["ALL", t("perf.scopeFootball")],
    ...Object.keys(LEAGUES).filter((k) => s.leagues[k]).map((k) => [k, COMP_SHORT[k]])];
  if (s.nba) scopes.push(["NBA", "NBA"]);
  return `<div class="segmented" role="group" aria-label="${esc(t("perf.scopeLabel"))}">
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
  const home = t("perf.homeRate"), rnd = t("random");
  const pinnacleBlock = vp
    ? `<div class="kpis">
        ${kpi(t("perf.llWithOdds"), num(vp.model.log_loss), `Pinnacle ${num(vp.pinnacle.log_loss)} · ${t("perf.nGames", vp.games)}`)}
        ${kpi(t("perf.brierWithOdds"), num(vp.model.brier), `Pinnacle ${num(vp.pinnacle.brier)}`)}
        ${kpi(t("perf.roi"), pct(vp.roi_value_bets.roi, 1), t("unitBets", vp.roi_value_bets.bets, num(vp.roi_value_bets.profit, 1)))}
      </div>
      <p class="muted small prose">${t("perf.smallSample")}</p>`
    : `<p class="empty">${t("perf.noPinnacle", oddsSinceText(n.odds_since))}</p>`;

  el.innerHTML = `
    <h2>${t("perf.nbaTitle")}</h2>
    ${scopeButtons(state.summary)}
    ${liveBlock()}

    <h2>${t("perf.btTitle")}</h2>
    <p class="muted prose">${t("seasonsRange", seasons[0], seasons[seasons.length - 1])}
      ${t("perf.nbaIntro", int(m.games), winBlend(p, n))}</p>
    <div class="kpis">
      ${kpi(t("perf.ll"), num(m.log_loss), `${home} ${num(base.log_loss)} · ${rnd} ${num(coin.log_loss)}`)}
      ${kpi(t("perf.brier"), num(m.brier), `${home} ${num(base.brier)} · ${rnd} ${num(coin.brier)}`)}
      ${kpi(t("perf.favHits"), pct(m.accuracy, 1), `${t("perf.alwaysHome")} ${pct(base.accuracy, 1)}`)}
    </div>

    <h2>${t("perf.vsPinnacle")}</h2>
    <p class="muted small prose">${t("perf.vsPinnacleText", oddsSinceText(n.odds_since))}</p>
    ${pinnacleBlock}

    ${injuryPerfBlock(n)}

    ${pointsPerfBlock(n.points)}

    <h2>${t("perf.calibTitle")}</h2>
    <p class="muted small prose">${t("perf.nbaCalibText")}</p>
    <div class="chart-box"><canvas id="calib" aria-label="${esc(t("perf.calibLabel"))}"></canvas></div>

    <h2>${t("perf.bySeason")}</h2>
    <div class="table-scroll"><table>
      <thead><tr><th>${t("th.season")}</th><th class="num">${t("th.matches")}</th><th class="num">Log loss</th>
        <th class="num">Brier</th><th class="num">${t("th.hits")}</th></tr></thead>
      <tbody>${n.by_season.map((r) => `<tr><td>${seasonLabel(r.season)}</td><td class="num">${r.games}</td>
        <td class="num">${num(r.model_log_loss)}</td><td class="num">${num(r.model_brier)}</td>
        <td class="num">${pct(r.accuracy, 1)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h2>${t("perf.howTo")}</h2>
    <ul class="prose">${t("perf.nbaHowItems", {
      coin: num(coin.log_loss), k: decSep(String(p.k)), homeAdv: p.home_adv, carry: pct(p.carryover),
      b2b: p.b2b_penalty, ppe: p.points_per_elo,
    }).map((li) => `<li>${li}</li>`).join("")}</ul>`;
  bindScopes(el);
  const series = [[t("model"), m.calibration, "--home"]];
  if (vp) series.push(["Pinnacle", vp.pinnacle.calibration, "--away"]);
  drawCalibration(series);
  drawLive();
}

// Mezcla Elo + modelo de puntos de la probabilidad de victoria (null si el JSON es anterior).
function winBlend(p, n) {
  const w = p?.win;
  if (!w || w.elo_weight == null || w.elo_weight >= 1 || !n.elo_only) return null;
  return { elo: pct(w.elo_weight), points: pct(1 - w.elo_weight), eloLl: num(n.elo_only.log_loss) };
}

function pointsPerfBlock(r) {
  if (!r) return "";
  const vp = r.vs_pinnacle;
  const pin = vp
    ? `<div class="kpis">
        ${kpi(t("perf.ptsMaeLine"), dec(vp.mae_model, 1), `Pinnacle ${dec(vp.mae_line, 1)} · ${t("perf.nGames", vp.games)}`)}
        ${vp.log_loss_model != null ? kpi(t("perf.ptsLlOver"), num(vp.log_loss_model), `Pinnacle ${num(vp.log_loss_pinnacle)}`) : ""}
      </div>
      <p class="muted small prose">${t("perf.smallSample")}</p>`
    : `<p class="muted small prose">${t("perf.ptsNoPin")}</p>`;
  return `
    <h2>${t("perf.ptsTitle")}</h2>
    <p class="muted prose">${t("perf.ptsIntro", int(r.games))}</p>
    <div class="kpis">
      ${kpi(t("perf.ptsMae"), dec(r.total.mae, 1), `${t("perf.ptsBase")} ${dec(r.baseline_total.mae, 1)}`)}
      ${kpi(t("perf.ptsTeam"), dec(r.team.mae, 1), t("perf.ptsBias", signed(r.total.bias, 1)))}
      ${kpi(t("perf.ptsCoverage"), pct(r.coverage["80"], 1), t("perf.ptsCoverage50", pct(r.coverage["50"], 1)))}
    </div>
    <p class="muted small prose">${t("perf.ptsText", dec(r.sd, 1))}</p>
    ${pin}`;
}

function injuryPerfBlock(n) {
  const r = n.injuries;
  if (!r) return `<h2>${t("perf.injTitle")}</h2><p class="empty">${t("perf.injEmptyNBA")}</p>`;
  const w = r.with_odds;
  const better = r.elo_injuries.log_loss < r.elo.log_loss;
  const eloOnly = t("perf.eloOnly");
  return `<h2>${t("perf.injTitle")}</h2>
    <div class="kpis">
      ${kpi(t("perf.llInj"), num(r.elo_injuries.log_loss), `${eloOnly} ${num(r.elo.log_loss)} · ${t("perf.nGames", r.games)}`)}
      ${kpi(t("perf.brierInj"), num(r.elo_injuries.brier), `${eloOnly} ${num(r.elo.brier)}`)}
      ${w ? kpi(t("perf.llSavedOdds"), num(w.elo_injuries),
        `${eloOnly} ${num(w.elo)} · Pinnacle ${num(w.pinnacle)} · ${t("perf.nGames", w.games)}`) : ""}
    </div>
    <p class="muted small prose">${t("perf.injNBANote", better)}</p>`;
}

// ------------------------------------------------------------------ seguimiento en vivo

// Predicciones publicadas antes de cada partido frente al resultado real (docs/data/live_tracking.json).
const LIVE_SCOPE = { ALL: "FOOTBALL", SP1: "SP1", E0: "E0", D1: "D1", NBA: "NBA" };

function liveScope() {
  const leagues = state.live?.leagues ?? {};
  const code = LIVE_SCOPE[state.perfScope];
  // Sin el bloque conjunto (solo una liga de fútbol con partidos), el de esa liga.
  if (code === "FOOTBALL" && !leagues.FOOTBALL) return leagues.SP1 ?? leagues.E0 ?? leagues.D1 ?? null;
  return leagues[code] ?? null;
}

const liveMark = (hit) => (hit == null ? "" : hit
  ? `<span class="mark ok" title="${esc(t("live.hit"))}">✓</span>`
  : `<span class="mark ko" title="${esc(t("live.miss"))}">✗</span>`);

function livePick(r, pick, p, nba) {
  if (pick == null) return "–";
  const label = nba ? esc(nick("NBA", r[pick])) : OUTCOME_LABEL[pick];
  return `${label} · ${pct(p)}`;
}

function liveCmp(L, key, fmt) {
  const wb = L.with_book;
  if (!wb.book.matches) return t("live.noBook");
  const book = `${esc(L.book)} ${fmt(wb.book[key])}`;
  return wb.book.matches === L.model.matches
    ? book : `${book} · ${t("live.sameMatches", wb.book.matches, fmt(wb.model[key]))}`;
}

// Diferencia de log loss modelo − casa con su intervalo del 95 % (live_tracking.py: paired_diff).
function liveDiff(L) {
  const d = L.with_book?.diff;
  if (!d) return `<p class="muted small prose">${t("live.sample")}</p>`;
  const verdict = !d.significant ? "live.diffNoise" : d.log_loss < 0 ? "live.diffBetter" : "live.diffWorse";
  return `<p class="muted small prose">${t("live.diff", esc(L.book ?? t("live.book")), int(d.matches),
    signed(d.log_loss, 3), signed(d.low, 3), signed(d.high, 3))} ${t(verdict)}</p>`;
}

function liveBlock() {
  const head = `<h3 class="live-title">${t("live.title")}</h3>`;
  if (!state.live) return `${head}<p class="empty">${t("live.loadError")}</p>`;
  const L = liveScope();
  if (!L) return `${head}<p class="empty">${t("live.empty")}</p>`;
  const nba = state.perfScope === "NBA";
  const m = L.model;
  const rows = L.recent.map((r) => `<tr>
      <td>${esc(formatDate(r.date))}</td>
      <td>${esc(r.home)} – ${esc(r.away)}</td>
      <td class="num"><b>${esc(r.score)}</b>${r.provisional
        ? ` <span class="tag prov" title="${esc(t("recent.provTitle"))}">${t("recent.prov")}</span>` : ""}</td>
      <td class="num">${livePick(r, r.pick, r.p, nba)} ${liveMark(r.hit)}</td>
      <td class="num">${livePick(r, r.book_pick, r.book_p, nba)} ${liveMark(r.book_hit)}</td>
    </tr>`).join("");
  return `${head}
    <p class="muted prose">${t("live.intro", int(m.matches), longDate(L.since), esc(L.book ?? ""))}</p>
    <div class="kpis">
      ${kpi(t("perf.ll"), num(m.log_loss), liveCmp(L, "log_loss", (v) => num(v)))}
      ${kpi(t("perf.brier"), num(m.brier), liveCmp(L, "brier", (v) => num(v)))}
      ${kpi(t("perf.favHits"), pct(m.accuracy, 1), liveCmp(L, "accuracy", (v) => pct(v, 1)))}
    </div>
    ${liveDiff(L)}
    ${L.weeks.length > 1 ? `<div class="chart-box chart-short"><canvas id="liveChart" aria-label="${esc(t("live.chartLabel"))}"></canvas></div>` : ""}
    <h3>${t("live.recentTitle")}</h3>
    <div class="table-scroll"><table>
      <thead><tr><th>${t("th.date")}</th><th>${t("th.match")}</th><th class="num">${t("th.result")}</th>
        <th class="num">${t("model")}</th><th class="num">${esc(L.book ?? t("live.book"))}</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="muted small">${t("live.recentNote")}</p>`;
}

function drawLive() {
  const canvas = document.getElementById("liveChart");
  if (state.liveChart) { state.liveChart.destroy(); state.liveChart = null; }
  const L = liveScope();
  if (!canvas || !L) return;
  if (typeof Chart === "undefined") { canvas.parentElement.innerHTML = `<p class="muted">${t("chart.missing")}</p>`; return; }
  const css = getComputedStyle(document.documentElement);
  const color = (v) => css.getPropertyValue(v).trim();
  const labels = L.weeks.map((w) => new Date(`${w.week}T00:00:00`).toLocaleDateString(LOCALE(), { day: "numeric", month: "short" }));
  const line = (label, data, c, dash) => ({ label, data, borderColor: color(c), backgroundColor: color(c),
    borderWidth: 2, pointRadius: 3, tension: 0, spanGaps: true, borderDash: dash });
  const datasets = [line(t("model"), L.weeks.map((w) => w.cum_model_with_book ?? w.cum_model), "--home", [])];
  if (L.with_book.book.matches) datasets.push(line(L.book, L.weeks.map((w) => w.cum_book), "--away", [6, 3]));
  state.liveChart = new Chart(canvas, {
    type: "line",
    data: { labels, datasets },
    options: {
      maintainAspectRatio: false,
      locale: LOCALE(),
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { title: { display: true, text: t("live.chartX"), color: color("--muted") },
             ticks: { color: color("--muted") }, grid: { display: false } },
        y: { title: { display: true, text: t("live.chartY"), color: color("--muted") },
             ticks: { color: color("--muted"), callback: (v) => num(v, 2) }, grid: { color: color("--border") } },
      },
      plugins: {
        legend: { labels: { color: color("--text") } },
        tooltip: { callbacks: {
          label: (c) => `${c.dataset.label}: ${num(c.raw)}`,
          footer: (items) => t("live.chartFooter", L.weeks[items[0].dataIndex].matches) } },
      },
    },
  });
}

function drawCalibration(series) {
  const canvas = document.getElementById("calib");
  if (!canvas || typeof Chart === "undefined") {
    if (canvas) canvas.parentElement.innerHTML = `<p class="muted">${t("chart.missing")}</p>`;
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
        { label: t("chart.perfect"), data: [{ x: 0, y: 0 }, { x: 100, y: 100 }], showLine: true,
          borderColor: color("--draw"), borderDash: [5, 5], pointRadius: 0 },
      ],
    },
    options: {
      maintainAspectRatio: false,
      locale: LOCALE(),
      scales: {
        x: { min: 0, max: 100, title: { display: true, text: t("chart.x"), color: color("--muted") },
             ticks: { color: color("--muted") }, grid: { color: color("--border") } },
        y: { min: 0, max: 100, title: { display: true, text: t("chart.y"), color: color("--muted") },
             ticks: { color: color("--muted") }, grid: { color: color("--border") } },
      },
      plugins: {
        legend: { labels: { color: color("--text") } },
        tooltip: { callbacks: { label: (c) => c.raw.n != null
          ? t("chart.tooltip", c.dataset.label, `${dec(c.raw.x, 1)}${PCT()}`, `${dec(c.raw.y, 1)}${PCT()}`, c.raw.n)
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
  const per = SOURCES.filter((c) => state.data[c]?.matches?.length)
    .map((c) => `${state.data[c].matches.length} ${c === "NBA" ? "NBA" : LEAGUES[c]}`).join(", ");
  el.innerHTML = `
    <li>${t("sum.toPlay", all.length, esc(per))}</li>
    <li class="marcados">${t("sum.flagged", flagged)}</li>`;
}

// ------------------------------------------------------------------ hoy

const COMP_SHORT = { SP1: "LaLiga", E0: "Premier", D1: "Bundesliga", NBA: "NBA" };
const TODAY_WINDOWS = [[24, () => "24 h"], [48, () => "48 h"], [168, () => t("today.days7")]];
const IN_PLAY_MS = { SP1: 2 * 3600e3, E0: 2 * 3600e3, D1: 2 * 3600e3, NBA: 2.5 * 3600e3 }; // tras el inicio sigue en la lista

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
    tags.push({ hot: false, html: `<span class="badge" title="${esc(t("today.badgeTitle"))}">${esc(t("today.badge", pp(m.value[m.flag]), side))}</span>` });
  }
  if (vm && (vm.status === "VALOR" || vm.status === "REVISAR")) {
    const what = vm.market === "moneyline" || code === "NBA"
      ? t("today.wins", nick(code, m[vm.pick])) : t("today.over", t("vm.side")[vm.pick].toLowerCase(), LINE25());
    tags.push({ hot: true, html: `${statusBadge(vm.status)} <span class="small">${esc(what)}</span>` });
  }
  if (m.injuries) {
    const h = injuryCount(m.injuries.home), a = injuryCount(m.injuries.away);
    const out = h.out + a.out;
    // En la NBA casi todos los equipos tienen 3+ bajas (contratos dobles, lesiones largas): solo destaca en fútbol.
    const many = code !== "NBA" && Math.max(h.out, a.out) >= 3;
    if (out || h.doubt + a.doubt) {
      const title = t("today.injTitle", m.home, h, m.away, a);
      tags.push({ hot: many, html: `<span class="tag${many ? " tag-warn" : ""}" title="${esc(title)}">${t("today.inj", h.out, a.out)}${
        h.doubt + a.doubt ? ` <span class="muted">${t("today.doubts", h.doubt + a.doubt)}</span>` : ""}</span>` });
    }
  }
  if (code === "NBA") {
    const b2b = [m.model.b2b_home && m.home, m.model.b2b_away && m.away].filter(Boolean).map((tm) => nick(code, tm));
    if (b2b.length) tags.push({ hot: false, html: `<span class="tag" title="${esc(t("today.b2bTitle"))}">Back-to-back: ${esc(b2b.join(", "))}</span>` });
  } else if (m.model.over25 != null) {
    tags.push({ hot: false, html: `<span class="tag">${t("today.over25", LINE25(), pct(m.model.over25))}</span>` });
  }
  return tags;
}

function todayRow(it) {
  const { code, m, at, hasTime, started, tags } = it;
  const hot = tags.some((tg) => tg.hot);
  const fair = code === "NBA" ? m.pinnacle?.fair_prob : m.bet365?.fair_prob;
  const house = code === "NBA" ? "Pinnacle*" : "Bet365*";
  const draw = code === "NBA" ? bar2 : bar;
  const time = hasTime ? at.toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit" }) : "–";
  const form = (k) => m.form?.[k]?.matches?.length
    ? `<span class="pills">${m.form[k].matches.map(formPill).join("")}</span>` : "";
  const formLine = m.form && (m.form.home || m.form.away)
    ? `<div class="t-form"><span>${form("home")}</span><span class="muted small">${t("form.short")}</span><span>${form("away")}</span></div>` : "";
  return `
    <article class="t-row${hot ? " flagged" : ""}">
      <div class="t-when">
        <b>${esc(time)}</b>
        <span class="comp comp-${code}">${COMP_SHORT[code]}</span>
        ${started ? `<span class="live">${t("today.started")}</span>` : ""}
      </div>
      <div class="t-main">
        <div class="t-teams"><span>${esc(nick(code, m.home))}</span><span class="vs">vs</span><span>${esc(nick(code, m.away))}</span></div>
        <div class="prob-row"><span class="label">${code === "NBA" && !m.model.elo_only ? "Elo" : t("model")}</span>${draw(m.model)}</div>
        ${fair ? `<div class="prob-row"><span class="label">${house}</span>${draw(fair)}</div>` : ""}
        ${formLine}
        ${tags.length ? `<div class="t-tags">${tags.map((tg) => tg.html).join("")}</div>` : ""}
      </div>
      <a class="t-more" href="#${code}" aria-label="${esc(t("today.moreLabel", `${m.home} – ${m.away}`, COMP_SHORT[code]))}">${t("today.more")}</a>
    </article>`;
}

function dayLabel(d, now) {
  const key = (x) => x.toLocaleDateString("en-CA");
  const tomorrow = new Date(now); tomorrow.setDate(now.getDate() + 1);
  const txt = d.toLocaleDateString(LOCALE(), { weekday: "long", day: "numeric", month: "long" });
  if (key(d) === key(now)) return `${t("today.today")} · ${txt}`;
  if (key(d) === key(tomorrow)) return `${t("today.tomorrow")} · ${txt}`;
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
  const highlighted = inWindow.filter((it) => it.tags.some((tg) => tg.hot));
  const shown = state.todayOnlyHighlights ? highlighted : inWindow;

  const groups = [];
  shown.forEach((it) => {
    const label = dayLabel(it.at, now);
    if (groups.at(-1)?.label !== label) groups.push({ label, items: [] });
    groups.at(-1).items.push(it);
  });

  const next = all.find((it) => it.at.getTime() > limit);
  const empty = inWindow.length
    ? `<p class="empty">${t("today.noHighlights", esc(windowLabel()))}
        <button class="link" data-today-all>${t("today.seeAll", inWindow.length)}</button></p>`
    : `<p class="empty">${t("today.noMatches", esc(windowLabel()))}${next
        ? ` ${t("today.next", `${esc(next.m.home)} – ${esc(next.m.away)}`, COMP_SHORT[next.code], esc(formatTipoff(next.at.toISOString())))}` : ""}
        ${state.todayHours < 168 ? `<button class="link" data-hours="168">${t("today.see7")}</button>` : ""}</p>`;

  el.innerHTML = `
    <h2>${t("today.title")}</h2>
    ${missing.length ? `<p class="nota small">${t("today.missing", esc(joinAnd(missing.map((c) => COMP_SHORT[c]))))}</p>` : ""}
    <div class="t-controls">
      <div class="segmented" role="group" aria-label="${esc(t("today.windowLabel"))}">
        ${TODAY_WINDOWS.map(([h, l]) => `<button data-hours="${h}" aria-pressed="${h === state.todayHours}">${l()}</button>`).join("")}
      </div>
      <div class="segmented" role="group" aria-label="${esc(t("today.whichLabel"))}">
        <button data-only="0" aria-pressed="${!state.todayOnlyHighlights}">${t("today.all")} <span class="n">${inWindow.length}</span></button>
        <button data-only="1" aria-pressed="${state.todayOnlyHighlights}">${t("today.highlights")} <span class="n">${highlighted.length}</span></button>
      </div>
    </div>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home")}</span>
      <span><i style="background:var(--draw)"></i>${t("legend.draw")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away")}</span>
      <span>${t("legend.house")}</span>
      <span>${t("legend.localTime")}</span>
    </div>
    ${groups.length ? groups.map((g) => `<h3 class="t-day">${esc(g.label)}</h3>
      <div class="t-list">${g.items.map(todayRow).join("")}</div>`).join("") : empty}
    <p class="muted small">${t("today.note")}</p>`;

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
  return state.todayHours >= 168 ? t("today.days7") : t("today.hours", state.todayHours);
}

// ------------------------------------------------------------------ estado de las fuentes (pie)

// Mismos niveles que src/predictor/source_status.py: rojo sin descarga correcta en alert_hours, ámbar si la
// última consulta falló, la fuente va con retraso (lag) o pasan warn_hours. Se calcula con la hora del navegador, así envejece solo.
function sourceLevel(s, warn, alert) {
  if (!s.last_success) return "red";
  const hours = (Date.now() - new Date(s.last_success)) / 36e5;
  if (hours >= alert) return "red";
  return !s.ok || s.lag || hours >= warn ? "amber" : "green";
}

function timeAgo(iso) {
  const mins = Math.round((new Date(iso) - Date.now()) / 6e4);
  const rtf = new Intl.RelativeTimeFormat(LOCALE(), { numeric: "auto" });
  if (Math.abs(mins) < 60) return rtf.format(mins, "minute");
  const hours = Math.round(mins / 60);
  return Math.abs(hours) < 48 ? rtf.format(hours, "hour") : rtf.format(Math.round(hours / 24), "day");
}

function renderStatus() {
  const el = document.getElementById("source-status");
  const st = state.status;
  if (!st?.sources || !Object.keys(st.sources).length) { el.hidden = true; return; }
  const items = Object.entries(st.sources).map(([key, s]) => ({ key, s, lvl: sourceLevel(s, st.warn_hours, st.alert_hours) }));
  const bad = items.filter((i) => i.lvl !== "green").length;
  const li = ({ key, s, lvl }) => {
    const detail = [
      s.last_success ? t("status.lastOk", timeAgo(s.last_success)) : t("status.never"),
      !s.ok && s.error ? t("status.lastFailed", s.error) : null,
      s.lag ? t("status.lag", s.lag) : null,
    ].filter(Boolean).join(" · ");
    const ago = s.last_success ? timeAgo(s.last_success) : "–";
    return `<li class="src-${lvl}" title="${esc(detail)}"><span class="dot" aria-hidden="true"></span>` +
      `<span class="src-name">${esc(t("status.names")[key] ?? s.name)}</span> <span class="muted">${lvl === "green" ? esc(ago) : `${t("status.level")[lvl]} · ${esc(ago)}`}</span>` +
      `${s.info?.credits_remaining != null ? ` <span class="muted">· ${t("status.credits", int(s.info.credits_remaining))}</span>` : ""}` +
      `<span class="sr-only">. ${esc(detail)}</span></li>`;
  };
  el.innerHTML = `<details${bad ? " open" : ""}><summary><span class="dot src-${bad ? (items.some((i) => i.lvl === "red") ? "red" : "amber") : "green"}" aria-hidden="true"></span>` +
    `${t("status.title")}: ${bad ? t("status.issues", bad) : t("status.allOk")}</summary>` +
    `<ul>${items.map(li).join("")}</ul><p class="muted small">${t("status.help", st.warn_hours, st.alert_hours)}</p></details>`;
  el.hidden = false;
}

// ------------------------------------------------------------------ navegación e idioma

function show(view) {
  if (!VIEWS.includes(view)) view = DEFAULT_VIEW;
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.view === view)));
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${view}`; });
  if (view === "perf") renderPerf();
  if (view === "hoy") renderToday();
}

function route() { show(location.hash.slice(1) || DEFAULT_VIEW); }

// Pinta todo lo que depende del idioma: textos fijos, pestañas de datos y la vista activa.
function renderAll() {
  applyStaticTexts();
  Object.keys(LEAGUES).forEach(renderLeague);
  renderNBA();
  renderVM();
  renderSummary();
  renderStatus();
  const gen = Object.values(state.data)[0]?.generated_at;
  if (gen) {
    document.getElementById("updated").textContent =
      t("foot.updated", new Date(gen).toLocaleString(LOCALE(), { dateStyle: "long", timeStyle: "short" }));
  }
  route();
}

function setLang(lang) {
  if (!I18N[lang] || lang === LANG) return;
  LANG = lang;
  savePref("lang", lang);
  renderAll();
}

async function init() {
  applyStaticTexts();
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.addEventListener("click", () => { location.hash = b.dataset.view; }));
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
  window.addEventListener("hashchange", route);

  const results = await Promise.allSettled([
    ...SOURCES.map((c) => fetchJSON(`data/predictions_${c}.json`)),
    fetchJSON("data/backtest_summary.json"),
    fetchJSON("data/value_matrix.json"),
    fetchJSON("data/status.json"),
    fetchJSON("data/live_tracking.json"),
  ]);
  SOURCES.forEach((c, i) => {
    if (results[i].status === "fulfilled") state.data[c] = results[i].value;
    else console.error(results[i].reason);
  });
  const [sum, vmRes, stRes, liveRes] = results.slice(SOURCES.length);
  if (liveRes.status === "fulfilled") state.live = liveRes.value; else console.error(liveRes.reason);
  if (stRes.status === "fulfilled") state.status = stRes.value; else console.error(stRes.reason);
  if (sum.status === "fulfilled") state.summary = sum.value; else console.error(sum.reason);
  if (vmRes.status === "fulfilled") state.vm = vmRes.value; else console.error(vmRes.reason);

  renderAll();
  // La ventana "próximas N horas" se mueve con el reloj: se recalcula cada 5 minutos si la pestaña está a la vista.
  setInterval(() => {
    if (!document.getElementById("view-hoy").hidden) renderToday();
    renderStatus();
  }, 5 * 60e3);
}

init();
