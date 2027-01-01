import { t, LOCALE } from "../i18n.js?v=28";
import { oddsSinceText } from "./nba.js?v=28";
import { COMP_SHORT, nick } from "./today.js?v=28";
import { LEAGUES, LINE25, OUTCOME_LABEL, PCT, dec, decSep, esc, formatDate, int, isUS, longDate, num, pct, pp, seasonLabel, signed, state } from "./util.js?v=28";

// ------------------------------------------------------------------ rendimiento

export function kpi(label, big, cmp) {
  return `<div class="kpi"><div class="muted small">${label}</div><div class="big">${big}</div><div class="cmp">${cmp}</div></div>`;
}

export function renderPerf() {
  const el = document.getElementById("view-perf");
  const s = state.summary;
  if (!s) { el.innerHTML = `<p class="empty">${t("perf.loadError")}</p>`; return; }
  if (state.perfScope === "NBA" && s.nba) { renderPerfNBA(el, s.nba); return; }
  if (state.perfScope === "NFL" && s.nfl) { renderPerfNFL(el, s.nfl); return; }
  if (isUS(state.perfScope)) state.perfScope = "ALL";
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
      ${kpi(t("perf.roi"), pct(roi.roi, 1), t("unitBets", roi.bets, num(roi.profit, 1), roi.hit_rate != null ? pct(roi.hit_rate) : null))}
    </div>

    ${state.perfScope === "ALL" && roi.avg_hit_prob != null ? `<p class="muted small prose">${t("perf.hitProb", pct(roi.avg_prob), pct(roi.avg_hit_prob), pct(roi.hit_rate))}</p>` : ""}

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
      fav: s.model.market_favorite_only, min: s.model.min_prob ? pct(s.model.min_prob) : null, style: s.model.style_weight > 0, shots: s.model.shots_weight ? Math.round(s.model.shots_weight * 100) : 0,
      sharpen: (s.model.sharpen ?? 1) !== 1 ? decSep(String(s.model.sharpen)) : null,
      market: s.model.market_weight ? pct(s.model.market_weight) : null, margin: s.model.margin_method,
    }).map((li) => `<li>${li}</li>`).join("")}</ul>`;

  bindScopes(el);
  drawCalibration([[t("model"), scope.model.calibration, "--home"], ["Bet365", scope.bet365_open.calibration, "--away"]]);
  drawLive();
}

export function footballInjuryPerfBlock(scope) {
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

export function scopeButtons(s) {
  const scopes = [["ALL", t("perf.scopeFootball")],
    ...Object.keys(LEAGUES).filter((k) => s.leagues[k]).map((k) => [k, COMP_SHORT[k]])];
  if (s.nba) scopes.push(["NBA", "NBA"]);
  if (s.nfl) scopes.push(["NFL", "NFL"]);
  return `<div class="segmented" role="group" aria-label="${esc(t("perf.scopeLabel"))}">
      ${scopes.map(([k, l]) => `<button data-scope="${k}" aria-pressed="${k === state.perfScope}">${l}</button>`).join("")}
    </div>`;
}

export function bindScopes(el) {
  el.querySelectorAll("[data-scope]").forEach((b) =>
    b.addEventListener("click", () => { state.perfScope = b.dataset.scope; renderPerf(); }));
}

export function renderPerfNBA(el, n) {
  const m = n.model, base = n.baseline_home_rate, coin = n.baseline_coin, vp = n.vs_pinnacle;
  const seasons = n.seasons.map(seasonLabel);
  const p = n.params;
  const home = t("perf.homeRate"), rnd = t("random");
  const pinnacleBlock = vp
    ? `<div class="kpis">
        ${kpi(t("perf.llWithOdds"), num(vp.model.log_loss), `Pinnacle ${num(vp.pinnacle.log_loss)} · ${t("perf.nGames", vp.games)}`)}
        ${kpi(t("perf.brierWithOdds"), num(vp.model.brier), `Pinnacle ${num(vp.pinnacle.brier)}`)}
        ${kpi(t("perf.roi"), pct(vp.roi_value_bets.roi, 1), t("unitBets", vp.roi_value_bets.bets, num(vp.roi_value_bets.profit, 1), vp.roi_value_bets.hit_rate != null ? pct(vp.roi_value_bets.hit_rate) : null))}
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
    ${n.tune_seasons?.length ? `<p class="muted small prose">${t("perf.nbaTuned", seasonSpan(n.tune_seasons), seasonSpan(n.seasons))}</p>` : ""}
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

    ${spreadsPerfBlock(n.spreads)}

    ${clvBlock(n.clv)}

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

    ${splitTable(t("perf.phaseTitle"), t("perf.phaseText"), t("th.phase"),
      [["regular", t("phase.regular")], ["playoffs", t("phase.playoffs")]], n.by_phase)}
    ${n.early_season ? splitTable(t("perf.earlyTitle"), t("perf.earlyText", n.early_season.games_threshold,
      p.early_season?.games ? { games: p.early_season.games, mult: decSep(String(p.early_season.k_mult)) } : null), "",
      [["early", t("early.early", n.early_season.games_threshold)], ["rest", t("early.rest")]], n.early_season) : ""}

    <h2>${t("perf.howTo")}</h2>
    <ul class="prose">${t("perf.nbaHowItems", {
      coin: num(coin.log_loss), k: decSep(String(p.k)), homeAdv: p.home_adv, carry: pct(p.carryover),
      b2b: p.b2b_penalty, ppe: p.points_per_elo, travel: p.travel_per_1000km || 0,
    }).map((li) => `<li>${li}</li>`).join("")}</ul>`;
  bindScopes(el);
  const series = [[t("model"), m.calibration, "--home"]];
  if (vp) series.push(["Pinnacle", vp.pinnacle.calibration, "--away"]);
  drawCalibration(series);
  drawLive();
}

// NFL: hay cuotas del mercado de todos los partidos, así que cada métrica lleva la del mercado al lado.
export function renderPerfNFL(el, n) {
  const { model: m, market: k, roi_value_bets: roi, games } = n.vs_market;
  const base = n.baseline_home_rate, coin = n.baseline_coin, pts = n.points, sp = n.spreads, p = n.params;
  const mk = t("market"), home = t("perf.homeRate");
  el.innerHTML = `
    <h2>${t("perf.nflTitle")}</h2>
    ${scopeButtons(state.summary)}
    ${liveBlock()}

    <h2>${t("perf.btTitle")}</h2>
    <p class="muted prose">${t("seasonsRange", seasonLabel(n.seasons[0]), seasonLabel(n.seasons.at(-1)))}
      ${t("perf.nflIntro", int(games), n.ties, winBlend(p, n))}</p>
    <p class="muted small prose">${t("perf.nbaTuned", seasonSpan(n.tune_seasons), seasonSpan(n.seasons))}</p>
    <div class="kpis">
      ${kpi(t("perf.ll"), num(m.log_loss), `${mk} ${num(k.log_loss)} · ${home} ${num(base.log_loss)} · ${t("random")} ${num(coin.log_loss)}`)}
      ${kpi(t("perf.brier"), num(m.brier), `${mk} ${num(k.brier)} · ${home} ${num(base.brier)}`)}
      ${kpi(t("perf.favHits"), pct(m.accuracy, 1), `${mk} ${pct(k.accuracy, 1)} · ${t("perf.alwaysHome")} ${pct(base.accuracy, 1)}`)}
      ${kpi(t("perf.roi"), pct(roi.roi, 1), t("unitBets", roi.bets, num(roi.profit, 1), roi.hit_rate != null ? pct(roi.hit_rate) : null))}
      ${kpi(t("perf.nflSpread"), dec(sp.mae.model, 1), `${mk} ${dec(sp.mae.market, 1)}`)}
      ${kpi(t("perf.ptsMae"), dec(pts.vs_market.mae_model, 1), `${mk} ${dec(pts.vs_market.mae_line, 1)} · ${t("perf.ptsBase")} ${dec(pts.baseline_total.mae, 1)}`)}
    </div>
    <p class="muted small prose">${t("perf.nflText", Math.round(p.value_threshold * 100), p.min_prob ? pct(p.min_prob) : null)}</p>

    <h2>${t("perf.calibTitle")}</h2>
    <p class="muted small prose">${t("perf.nbaCalibText")}</p>
    <div class="chart-box"><canvas id="calib" aria-label="${esc(t("perf.calibLabel"))}"></canvas></div>

    <h2>${t("perf.bySeason")}</h2>
    <div class="table-scroll"><table>
      <thead><tr><th>${t("th.season")}</th><th class="num">${t("th.matches")}</th><th class="num">${t("perf.llModel")}</th>
        <th class="num">${t("perf.llMarket")}</th><th class="num">${t("th.hits")}</th></tr></thead>
      <tbody>${n.by_season.map((r) => `<tr><td>${seasonLabel(r.season)}</td><td class="num">${r.games}</td>
        <td class="num">${num(r.model_log_loss)}</td><td class="num">${num(r.market_log_loss)}</td>
        <td class="num">${pct(r.accuracy, 1)}</td></tr>`).join("")}</tbody>
    </table></div>

    <h2>${t("perf.howTo")}</h2>
    <ul class="prose">${t("perf.nflHowItems", { coin: num(coin.log_loss), k: p.k, homeAdv: p.home_adv, carry: pct(p.carryover),
      bye: p.bye_bonus, qb: p.qb_penalty, ppe: p.points_per_elo,
      market: p.points?.market_weight ? pct(p.points.market_weight) : null }).map((li) => `<li>${li}</li>`).join("")}</ul>`;
  bindScopes(el);
  drawCalibration([[t("model"), m.calibration, "--home"], [mk, k.calibration, "--away"]]);
  drawLive();
}

// «2022-23 a 2023-24» (o una sola temporada)
const seasonSpan = (list) => (list.length > 1
  ? `${seasonLabel(list[0])}–${seasonLabel(list[list.length - 1])}` : seasonLabel(list[0]));

// Tabla de un backtest partido en grupos (fase regular / playoffs, arranque / resto)
function splitTable(title, text, firstCol, groups, data) {
  const rows = groups.filter(([k]) => data?.[k]);
  if (!rows.length) return "";
  return `
    <h2>${title}</h2>
    <p class="muted small prose">${text}</p>
    <div class="table-scroll"><table>
      <thead><tr><th>${firstCol}</th><th class="num">${t("th.matches")}</th><th class="num">Log loss</th>
        <th class="num">${t("th.eloOnly")}</th><th class="num">${t("th.homeRate")}</th><th class="num">${t("th.hits")}</th></tr></thead>
      <tbody>${rows.map(([k, label]) => { const r = data[k]; return `<tr><td>${label}</td><td class="num">${int(r.games)}</td>
        <td class="num">${num(r.log_loss)}</td><td class="num">${num(r.elo_only_log_loss)}</td>
        <td class="num">${num(r.home_rate_log_loss)}</td><td class="num">${pct(r.accuracy, 1)}</td></tr>`; }).join("")}</tbody>
    </table></div>`;
}

// Mezcla Elo + modelo de puntos de la probabilidad de victoria (null si el JSON es anterior).
export function winBlend(p, n) {
  const w = p?.win;
  if (!w || w.elo_weight == null || w.elo_weight >= 1 || !n.elo_only) return null;
  return { elo: pct(w.elo_weight), points: pct(1 - w.elo_weight), eloLl: num(n.elo_only.log_loss) };
}

export function spreadsPerfBlock(r) {
  if (!r) return "";
  const vp = r.vs_pinnacle;
  return `
    <h2>${t("perf.spTitle")}</h2>
    <p class="muted prose">${t("perf.spIntro", int(r.games))}</p>
    <div class="kpis">
      ${kpi(t("perf.spRmse"), dec(r.rmse, 1), t("perf.spRmseSub", dec(r.sd, 1)))}
      ${kpi(t("perf.spCoverage"), pct(r.coverage["80"], 1), t("perf.spCoverage50", pct(r.coverage["50"], 1)))}
      ${vp ? kpi(t("perf.spLl"), num(vp.model.log_loss), `Pinnacle ${num(vp.pinnacle.log_loss)} · ${t("perf.nGames", vp.games)}`) : ""}
    </div>
    ${vp ? `<p class="muted small prose">${t("perf.smallSample")}</p>` : `<p class="muted small prose">${t("perf.spNoPin")}</p>`}`;
}

export function clvBlock(c) {
  if (!c) return `<h2>${t("perf.clvTitle")}</h2><p class="empty">${t("perf.clvNone")}</p>`;
  return `
    <h2>${t("perf.clvTitle")}</h2>
    <p class="muted prose">${t("perf.clvIntro", int(c.games), esc(formatDate(c.since)))}</p>
    <div class="kpis">
      ${kpi(t("perf.clvToward"), pp(c.toward_model), t("perf.clvTowardSub", pct(c.toward_share)))}
      ${c.value_bets ? kpi(t("perf.clvValue"), `${c.clv > 0 ? "+" : ""}${pct(c.clv, 1)}`, t("perf.clvValueSub", c.value_bets, pct(c.clv_positive))) : ""}
    </div>
    <p class="muted small prose">${t("perf.smallSample")}</p>`;
}

export function pointsPerfBlock(r) {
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

export function injuryPerfBlock(n) {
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
export const LIVE_SCOPE = { ALL: "FOOTBALL", ...Object.fromEntries(Object.keys(LEAGUES).map((c) => [c, c])), NBA: "NBA", NFL: "NFL" };

// La casa de referencia de un bloque en vivo: en la NFL el registro guarda «Mercado», que se traduce.
const bookName = (L) => (L.book === "Mercado" ? t("market") : L.book);

export function liveScope() {
  const leagues = state.live?.leagues ?? {};
  const code = LIVE_SCOPE[state.perfScope];
  // Sin el bloque conjunto (solo una liga de fútbol con partidos), el de esa liga.
  if (code === "FOOTBALL" && !leagues.FOOTBALL) return leagues.SP1 ?? leagues.E0 ?? leagues.D1 ?? null;
  return leagues[code] ?? null;
}

export const liveMark = (hit) => (hit == null ? "" : hit
  ? `<span class="mark ok" title="${esc(t("live.hit"))}">✓</span>`
  : `<span class="mark ko" title="${esc(t("live.miss"))}">✗</span>`);

export function livePick(r, pick, p, nba) {
  if (pick == null) return "–";
  const label = nba ? esc(nick(state.perfScope, r[pick])) : OUTCOME_LABEL[pick];
  return `${label} · ${pct(p)}`;
}

export function liveCmp(L, key, fmt) {
  const wb = L.with_book;
  if (!wb.book.matches) return t("live.noBook");
  const book = `${esc(bookName(L))} ${fmt(wb.book[key])}`;
  return wb.book.matches === L.model.matches
    ? book : `${book} · ${t("live.sameMatches", wb.book.matches, fmt(wb.model[key]))}`;
}

// Diferencia de log loss modelo − casa con su intervalo del 95 % (live_tracking.py: paired_diff).
export function liveDiff(L) {
  const d = L.with_book?.diff;
  if (!d) return `<p class="muted small prose">${t("live.sample")}</p>`;
  const verdict = !d.significant ? "live.diffNoise" : d.log_loss < 0 ? "live.diffBetter" : "live.diffWorse";
  return `<p class="muted small prose">${t("live.diff", esc(bookName(L) ?? t("live.book")), int(d.matches),
    signed(d.log_loss, 3), signed(d.low, 3), signed(d.high, 3))} ${t(verdict)}</p>`;
}

export function liveBlock() {
  const head = `<h3 class="live-title">${t("live.title")}</h3>`;
  if (!state.live) return `${head}<p class="empty">${t("live.loadError")}</p>`;
  const L = liveScope();
  if (!L) return `${head}<p class="empty">${t("live.empty")}</p>`;
  const nba = isUS(state.perfScope);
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
    <p class="muted prose">${t("live.intro", int(m.matches), longDate(L.since), esc(bookName(L) ?? ""))}</p>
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
        <th class="num">${t("model")}</th><th class="num">${esc(bookName(L) ?? t("live.book"))}</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p class="muted small">${t("live.recentNote")}</p>`;
}

export function drawLive() {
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
  if (L.with_book.book.matches) datasets.push(line(bookName(L), L.weeks.map((w) => w.cum_book), "--away", [6, 3]));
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

export function drawCalibration(series) {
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
