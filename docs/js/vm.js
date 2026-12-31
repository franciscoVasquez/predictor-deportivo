import { t } from "../i18n.js?v=22";
import { applyFilter, bindToolbar, setCount, toolbar } from "./filters.js?v=22";
import { emptyLeague } from "./next.js?v=22";
import { kickoff } from "./today.js?v=22";
import { LINE25, PCT, dec, esc, formatDate, formatTipoff, joinAnd, num, pct, seasonLabel, signed, state } from "./util.js?v=22";

// ------------------------------------------------------------------ matriz de valor

// Los estados llegan del JSON en español (VALOR, REVISAR...): son la clave; t("status") da la etiqueta visible.
export const STATUS_CLASS = { "VALOR": "st-value", "REVISAR": "st-review", "SIN VALOR": "st-none", "POCO PROBABLE": "st-none",
  "SIN DATOS": "st-na", "SIN CUOTA": "st-na" };
export const evText = (v) => (v == null ? "–" : `${signed(v * 100, 1)}${PCT()}`);

export function statusBadge(s) {
  return `<span class="status ${STATUS_CLASS[s] || "st-na"}">${esc(t("status")[s] ?? s)}</span>`;
}

export function matchCell(m) {
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date, m.time);
  return `<td class="match"><span class="muted small">${esc(when)}</span>
    <span class="t">${esc(m.home)}</span><span class="t">${esc(m.away)}</span></td>`;
}

export function goalsTable(rows, code) {
  if (!rows.length) return emptyLeague(code, "vm.noMatches");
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

export function nbaSpread(m) {
  const sp = m.projection?.spread;
  if (sp == null) return "–";
  const fav = sp >= 0 ? m.home : m.away;
  const b2b = [m.projection.b2b_home && m.home, m.projection.b2b_away && m.away].filter(Boolean);
  return `${esc(fav)} ${dec(Math.abs(sp), 1)}${b2b.length
    ? `<span class="sub">${t("vm.b2b", esc(b2b.join(", ")))}</span>` : ""}`;
}

export function nbaVmTable(rows, bookmaker) {
  if (!rows.length) return emptyLeague("NBA", "nba.noMatches");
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

export function nbaTotalsTable(rows, bookmaker) {
  if (!rows.length) return emptyLeague("NBA", "nba.noMatches");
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

export function statusRows(h) {
  return ["VALOR", "POCO PROBABLE", "SIN VALOR", "REVISAR"].filter((s) => h.by_status[s]).map((s) => {
    const r = h.by_status[s];
    return `<tr><td>${statusBadge(s)}</td>
      <td class="num ${r.roi > 0 ? "pos" : r.roi < 0 ? "neg" : ""}"><b>${evText(r.roi)}</b></td>
      <td class="num">${r.picks}</td><td class="num">${r.hits}</td><td class="num">${pct(r.hit_rate, 1)}</td></tr>`;
  }).join("");
}

export const statusHead = () => `<thead><tr><th>${t("th.status")}</th><th class="num">ROI<span class="sub">${t("th.flat")}</span></th>
  <th class="num">Picks</th><th class="num">${t("th.hits")}</th><th class="num">%</th></tr></thead>`;

export function nbaHistoryBlock(nba, key = "history", title = "vm.nbaHistTitle") {
  const h = nba?.[key];
  if (!h || !h.matches) return "";
  return `
    <h3 class="sub-h">${t(title, esc(nba.bookmaker))}</h3>
    <div class="table-scroll narrow"><table>
      ${statusHead()}
      <tbody>${statusRows(h)}</tbody></table></div>
    <p class="prose muted small">${t("vm.nbaHistNote", h.matches, h.since ? esc(formatDate(h.since)) : null)}</p>`;
}

export function cornersTable(rows) {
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
// Hándicap: línea del lado elegido (la del local tal cual; la del visitante, la opuesta)
export const lineFor = (m, side) => {
  const l = side === "away" ? -m.line : m.line;
  return `${l > 0 ? "+" : ""}${dec(l, 1)}`;
};

export function nbaSpreadsTable(rows, bookmaker) {
  if (!rows.length) return emptyLeague("NBA", "nba.noMatches");
  const proj = (m) => (m.projection?.spread == null ? "–" : nbaSpread(m));
  const body = rows.map((m) => {
    const side = m.pick;
    if (!side) {
      return `<tr>${matchCell(m)}<td class="muted">–</td><td class="num">${m.line != null ? lineFor(m, "home") : "–"}</td>
        <td class="num">–</td><td class="num">${proj(m)}</td><td class="num">–</td>
        <td class="num">–</td><td class="num">–</td><td>${statusBadge(m.status)}</td><td class="num">–</td></tr>`;
    }
    return `<tr class="${m.status === "VALOR" ? "row-value" : m.status === "REVISAR" ? "row-review" : ""}">
      ${matchCell(m)}
      <td>${esc(m[side])}</td>
      <td class="num">${lineFor(m, side)}</td>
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
    <thead><tr><th>${t("th.match")}</th><th>${t("vm.th.team")}</th><th class="num">${t("vm.th.handicap")}</th><th class="num">${t("vm.th.odds", esc(bookmaker))}</th>
      <th class="num">${t("vm.th.spread")}<span class="sub">${t("vm.th.spreadSub")}</span></th><th class="num">${t("vm.th.pModel")}</th>
      <th class="num">${t("vm.th.pFair")}</th><th class="num">${t("vm.th.ev")}</th><th>${t("th.status")}</th><th class="num">${t("vm.th.stake")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

// "El porqué" de VALOR y REVISAR, montado a partir de los números de value_matrix.json (p_model, p_fair, odds,
// ev, stake, projection) y de sus reglas, para poder darlo en cada idioma. Es la misma frase que genera
// value_matrix.explain / explain_nba en Python (que se sigue guardando en español en el campo "why" del JSON).
export function whyText(g, rules, bookmaker) {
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
  } else if (g.market === "spread") {
    market = t("why.nbaSpreadMarket", `${g[side]} ${lineFor(g, side)}`);
    context = proj.spread != null ? t("why.nbaSpread", proj.spread >= 0 ? g.home : g.away, dec(Math.abs(proj.spread), 1)) : "";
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

export function whyBlock(leagues, nba, rules) {
  const all = leagues.flatMap(([, e]) => (e.goals || []).map((g) => ({ ...g, league: e.name, book: "Bet365" })))
    .concat((nba?.moneyline || []).map((g) => ({ ...g, league: "NBA", book: nba.bookmaker })))
    .concat((nba?.totals || []).map((g) => ({ ...g, league: "NBA", book: nba.bookmaker })))
    .concat((nba?.spreads || []).map((g) => ({ ...g, league: "NBA", book: nba.bookmaker })));
  const withWhy = all.map((g) => ({ ...g, text: whyText(g, rules, g.book) })).filter((g) => g.text);
  const value = withWhy.filter((g) => g.status === "VALOR");
  const review = withWhy.filter((g) => g.status === "REVISAR");
  const item = (g) => `<li><b>${esc(g.home)} – ${esc(g.away)}</b> <span class="muted">(${esc(g.league)},
    ${g.market === "moneyline" ? esc(t("vm.whyWins", g[g.pick]))
      : g.market === "total_points" ? t("vm.whyPoints", t("vm.side")[g.pick].toLowerCase(), dec(g.line, 1))
      : g.market === "spread" ? esc(t("vm.whyHandicap", `${g[g.pick]} ${lineFor(g, g.pick)}`))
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

export function historyBlock(h) {
  if (!h) return `<h2>${t("vm.historyTitle")}</h2><p class="empty">${t("vm.historyEmpty")}</p>`;
  const seasons = (h.seasons || []).map(seasonLabel);
  const ll = h.ou_log_loss || {};
  const roi12 = h.roi_1x2_value;
  const rates = (r) => (r?.picks ? { hits: pct(r.hit_rate), roi: evText(r.roi) } : null);
  const v = h.by_status["VALOR"], rv = h.by_status["REVISAR"];
  return `
    <h2>${t("vm.historyBacktest", seasons.length ? t("vm.range", seasons[0], seasons[seasons.length - 1]) : "")}</h2>
    <div class="table-scroll narrow"><table>
      ${statusHead()}
      <tbody>${statusRows(h)}</tbody></table></div>
    <div class="prose">
      <p>${t("vm.historyText1", rates(v) ?? { hits: "–", roi: "–" }, rates(h.by_status["POCO PROBABLE"]), rv.roi > 0 ? rv.picks : null)}</p>
      <p>${t("vm.historyText2", num(ll.model, 3), num(ll.bet365, 3), roi12 ? evText(roi12.roi) : "–", roi12 ? roi12.bets : null)}</p>
    </div>`;
}

export function cornersBacktestBlock(leagues) {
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

export function renderVM() {
  const el = document.getElementById("view-vm");
  const d = state.vm;
  if (!d) { el.innerHTML = `<p class="empty">${t("vm.loadError")}</p>`; return; }
  const r = d.rules;
  const leagues = Object.entries(d.leagues);
  const nba = d.nba;
  // Las tablas se repintan con cada cambio de la barra de filtros (js/filters.js).
  let shown = 0, total = 0;
  const f = (code, rows) => {
    const out = applyFilter("vm", rows || [], vmAcc(code));
    shown += out.length; total += (rows || []).length;
    return out;
  };
  const tables = () => {
    shown = 0; total = 0;
    const nbaSection = nba ? `
    <h2>${t("vm.nbaTitle")}</h2>
    ${nbaVmTable(f("NBA", nba.moneyline), nba.bookmaker)}
    <p class="muted small">${t("vm.nbaNote", esc(nba.bookmaker))}</p>
    ${nba.totals ? `<h2>${t("vm.nbaTotalsTitle")}</h2>
    ${nbaTotalsTable(f("NBA", nba.totals), nba.bookmaker)}
    <p class="muted small">${t("vm.nbaTotalsNote", esc(nba.bookmaker))}</p>` : ""}
    ${nba.spreads ? `<h2>${t("vm.nbaSpreadsTitle")}</h2>
    ${nbaSpreadsTable(f("NBA", nba.spreads), nba.bookmaker)}
    <p class="muted small">${t("vm.nbaSpreadsNote", esc(nba.bookmaker))}</p>` : ""}` : "";
    const sections = leagues.map(([code, e]) => {
      const corners = f(code, e.corners);
      return `
    <h2>${t("vm.goalsTitle", esc(e.name), LINE25())}</h2>
    ${goalsTable(f(code, e.goals), code)}
    ${corners.length ? `<h3 class="sub-h">${t("vm.cornersSub", esc(e.name))}</h3>${cornersTable(corners)}` : ""}`;
    }).join("");
    return sections + nbaSection;
  };
  el.innerHTML = `
    <p class="nota small">${t("vm.intro", {
      nbaBook: nba ? esc(nba.bookmaker) : null, evMin: pct(r.ev_min),
      minProb: r.min_prob ? pct(r.min_prob) : null, edgeMin: Math.round(r.edge_min * 100), edgeMax: Math.round(r.edge_max * 100),
      reviewModel: pct(r.review_model_min), reviewMarket: pct(r.review_market_max), cap: pct(r.stake_cap) })}</p>
    <div class="legend"><span>${t("vm.legendEv")}</span><span>${t("vm.legendProj")}</span><span>${t("vm.legendScroll")}</span></div>
    ${toolbar("vm", { sorts: [["date", t("filter.byDate")], ["value", t("filter.byEdge")], ["over", t("filter.byPOver")]],
      valueLabel: t("filter.vmValue") })}
    <div data-list="vm"></div>
    ${whyBlock(leagues, nba, r)}
    ${historyBlock(d.history)}
    ${nbaHistoryBlock(nba)}
    ${nbaHistoryBlock(nba, "totals_history", "vm.nbaTotalsHistTitle")}
    ${nbaHistoryBlock(nba, "spreads_history", "vm.nbaSpreadsHistTitle")}
    ${cornersBacktestBlock(leagues)}`;
  bindToolbar(el, "vm", () => {
    el.querySelector('[data-list="vm"]').innerHTML = tables();
    setCount(el, "vm", shown, total);
  });
}

// Cómo leer una fila de la matriz para los filtros: «diferencia» = prob. del modelo − prob. justa del lado elegido.
export const vmAcc = (code) => ({
  code: () => code, match: (m) => m, at: (m) => kickoff(code, m).at, value: (m) => m.edge ?? null,
  over: (m) => m.p_model?.over ?? null, flagged: (m) => m.status === "VALOR" || m.status === "REVISAR",
});
