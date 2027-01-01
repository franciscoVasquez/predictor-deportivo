import { t } from "../i18n.js?v=28";
import { hasFav, star } from "./favorites.js?v=28";
import { applyFilter, bindToolbar, setCount, toolbar } from "./filters.js?v=28";
import { teamLink } from "./team.js?v=28";
import { emptyLeague } from "./next.js?v=28";
import { calendarBlock } from "./calendar.js?v=28";
import { standingsBlock } from "./standings.js?v=28";
import { bar2, injuriesBlock, spreadText } from "./nba.js?v=28";
import { kickoff, matchKey, nick } from "./today.js?v=28";
import { dec, esc, formatDate, formatTipoff, joinAnd, num, pct, pp, sideText, signed, state } from "./util.js?v=28";

// ------------------------------------------------------------------ NFL

const roundText = (m) => (m.postseason ? t("nba.playoffs") : t("nfl.week", m.week));

// Quarterback previsto de cada equipo; se avisa si no es el que más partidos ha empezado esta temporada.
function qbLine(m) {
  if (!m.qb || !(m.qb.home.name || m.qb.away.name || m.qb.home.backup || m.qb.away.backup)) return "";
  const one = (k) => {
    const q = m.qb[k];
    const name = esc(q.name ?? t("nfl.qbUnknown"));
    return q.backup ? `<b title="${esc(t("nfl.qbBackupTitle", q.usual))}">${name} (${t("nfl.qbBackup")})</b>` : name;
  };
  return `<div class="values">${t("nfl.qb")} ${one("home")} · ${one("away")}</div>`;
}

function nflCard(m) {
  const fair = m.market?.fair_prob;
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date);
  const badge = m.flag
    ? `<span class="badge" title="${esc(t("nfl.badgeTitle", pp(m.value[m.flag])))}">${t("nba.badge", sideText(m.flag), pp(m.value[m.flag]), pct(m.model[m.flag]))}</span>` : "";
  const values = m.value
    ? `<div class="values">${t("nfl.diff")} ${["home", "away"].map((k) =>
      `${sideText(k)} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ")}
      <span class="muted">${t("nba.odds", num(m.market.odds.home, 2), num(m.market.odds.away, 2))}</span></div>`
    : `<div class="values">${t("nfl.noOdds")}</div>`;
  const bye = ["home", "away"].filter((k) => m.bye[k]).map(sideText);
  const p = m.points, total = m.market_total, spread = m.market_spread;
  const line = (v) => `${v > 0 ? "+" : ""}${dec(v, 1)}`;
  return `
    <article class="card${m.flag ? " flagged" : ""}${hasFav("NFL", m) ? " fav-match" : ""}" data-match="${esc(matchKey(m))}">
      <div class="card-top"><span class="muted small">${esc(when)} · ${roundText(m)}${m.neutral ? ` · ${t("nfl.neutral")}` : ""}</span>${badge}</div>
      <div class="teams">${star("NFL", m.home)}${teamLink("NFL", m.home)}<span class="vs">vs</span>${teamLink("NFL", m.away)}${star("NFL", m.away)}</div>
      <div class="prob-row"><span class="label">${t("model")}</span>${bar2(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">${t("market")}*</span>${bar2(fair)}</div>` : ""}
      <div class="facts facts-nfl">
        <div title="${esc(t("nba.spreadTitle"))}">${t("nba.spread")}<b>${spreadText(m.model.spread, m.home, m.away)}</b></div>
        <div title="${esc(t("nba.eloTitle"))}">Elo<b>${Math.round(m.model.elo_home)}–${Math.round(m.model.elo_away)}</b></div>
        ${bye.length ? `<div title="${esc(t("nfl.byeTitle"))}">${t("nfl.bye")}<b>${esc(joinAnd(bye))}</b></div>` : ""}
        ${p ? `<div title="${esc(t("nba.ptsTitle"))}">${t("nba.pts")}<b>${dec(p.home, 1)} – ${dec(p.away, 1)}</b></div>
        <div title="${esc(t("nba.totalTitle", dec(p.sd, 1)))}">${t("nba.total")}<b>${dec(p.total, 1)}</b></div>` : ""}
        ${total && p?.over != null ? `<div title="${esc(t("nfl.overTitle"))}">${t("nba.over", dec(total.line, 1))}<b>${pct(p.over)}</b><span class="muted">${t("market")} ${pct(total.fair_prob.over)}</span></div>` : ""}
        ${spread ? `<div title="${esc(t("nfl.coverTitle", dec(m.model.cover.sd, 1)))}">${t("nba.cover", esc(nick("NFL", m.home)), line(spread.line))}<b>${pct(m.model.cover.home)}</b><span class="muted">${t("market")} ${pct(spread.fair_prob.home)}</span></div>` : ""}
      </div>
      ${values}
      ${qbLine(m)}
      ${injuriesBlock(m)}
    </article>`;
}

function recentTable(rows) {
  if (!rows.length) return `<p class="empty">${t("nba.recentEmpty")}</p>`;
  const body = rows.map((m) => {
    const o = m.result.outcome;                  // "draw": empate, nadie le daba probabilidad
    const pm = m.model[o], pb = m.market?.fair_prob?.[o];
    const cls = (mine, other) => (mine != null && other != null && mine > other ? "better" : "");
    return `<tr>
      <td>${esc(formatDate(m.date))}</td>
      <td>${esc(m.home)} – ${esc(m.away)}</td>
      <td class="num"><b>${m.result.home_score}-${m.result.away_score}</b></td>
      <td class="num ${cls(pm, pb)}">${pct(pm)}</td>
      <td class="num ${cls(pb, pm)}">${pct(pb)}</td>
      <td class="num">${signed(m.model.spread)}</td>
      <td class="num">${m.market_spread ? signed(-m.market_spread.line) : "–"}</td>
      <td class="num">${signed(m.result.home_score - m.result.away_score, 0)}</td>
      <td class="num">${m.points ? dec(m.points.total, 1) : "–"}</td>
      <td class="num">${m.result.home_score + m.result.away_score}</td>
    </tr>`;
  }).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>${t("th.date")}</th><th>${t("th.match")}</th><th class="num">${t("th.result")}</th>
      <th class="num">${t("recent.pModel")}</th><th class="num">${t("nfl.pMarket")}</th>
      <th class="num">${t("nba.spreadPred")}</th><th class="num">${t("nfl.spreadMarket")}</th><th class="num">${t("nba.spreadReal")}</th>
      <th class="num">${t("nba.totalPred")}</th><th class="num">${t("nba.totalReal")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <p class="muted small">${t("nba.recentNote")}</p>`;
}

// Cómo leer un partido NFL para los filtros (js/filters.js).
const nflAcc = {
  code: () => "NFL", match: (m) => m, at: (m) => kickoff("NFL", m).at,
  value: (m) => (m.value ? Math.max(m.value.home, m.value.away) : null),
  over: (m) => m.points?.total ?? null, flagged: (m) => Boolean(m.flag),
};

export function renderNFL() {
  const el = document.getElementById("view-NFL");
  const d = state.data.NFL;
  if (!d) { el.innerHTML = `<p class="empty">${t("loadError", t("theNFL"))}</p>`; return; }
  const p = d.model_params;
  const sorts = [["date", t("filter.byDate")], ["value", t("filter.byValue")], ["over", t("filter.byTotal")]];
  el.innerHTML = `
    <h2>${t("nfl.title")}</h2>
    <p class="nota small">${t("nfl.reference")}</p>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away")}</span>
      <span>${t("legend.market")}</span>
      <span>${t("legend.localTime")}</span>
    </div>
    ${d.matches.length ? `${toolbar("NFL", { sorts })}<div class="cards" data-list="NFL"></div>`
      : emptyLeague("NFL", "nfl.noMatches")}
    <p class="muted small">${t("nfl.note", { threshold: Math.round(p.value_threshold * 100), min: p.min_prob ? pct(p.min_prob) : null, bye: p.bye_bonus, homeAdv: p.home_adv, qb: p.qb_penalty,
      qbPoints: dec(p.qb_penalty / p.points_per_elo, 1),
      market: p.points?.market_weight ? pct(p.points.market_weight) : null, elo: pct(p.win?.elo_weight ?? 1) })}</p>
    ${standingsBlock("NFL")}
    ${calendarBlock("NFL")}
    <h2>${t("lastResults")}</h2>
    ${recentTable(d.recent)}`;
  bindToolbar(el, "NFL", () => {
    const shown = applyFilter("NFL", d.matches, nflAcc);
    el.querySelector('[data-list="NFL"]').innerHTML = shown.length
      ? shown.map(nflCard).join("") : `<p class="empty">${t("filter.none")}</p>`;
    setCount(el, "NFL", shown.length, d.matches.length);
  });
}
