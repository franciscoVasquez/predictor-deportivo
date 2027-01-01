import { t } from "../i18n.js?v=28";
import { hasFav, star } from "./favorites.js?v=28";
import { applyFilter, bindToolbar, setCount, toolbar } from "./filters.js?v=28";
import { teamLink } from "./team.js?v=28";
import { standingsBlock } from "./standings.js?v=28";
import { styleLine, stylesBlock } from "./style.js?v=28";
import { emptyLeague } from "./next.js?v=28";
import { calendarBlock } from "./calendar.js?v=28";
import { nbaPriceTags, nbaPricesBlock } from "./prices.js?v=28";
import { bar } from "./football.js?v=28";
import { kickoff, matchKey, nick, vmHot, vmTag } from "./today.js?v=28";
import { PCT, dec, dec1, esc, formatDate, formatTipoff, joinAnd, longDate, num, pct, pp, sideText, signed, state } from "./util.js?v=28";

// ------------------------------------------------------------------ NBA

export function bar2(p) {
  const seg = (cls, v) => {
    const w = Math.max(0, v * 100);
    return `<span class="${cls}" style="width:${w}%">${w >= 12 ? Math.round(w) : ""}</span>`;
  };
  return `<div class="bar" role="img" aria-label="${esc(t("nba.barLabel", pct(p.home), pct(p.away)))}">` +
    seg("h", p.home) + seg("a", p.away) + "</div>";
}

export function spreadText(spread, home, away) {
  if (spread == null) return "–";
  const fav = spread >= 0 ? home : away;
  return `${esc(fav.split(" ").slice(-1)[0])} +${dec(Math.abs(spread), 1)}`;
}

export const pointsImpact = (v) => (v >= 0.05
  ? ` <span class="impact" title="${esc(t("inj.pointsTitle"))}">${t("inj.points", dec1(v))}</span>` : "");

export function injuryItem(p, fmtImpact = pointsImpact) {
  const st = (t("inj.status")[p.status] ?? p.status) + (p.chance != null ? ` (${Math.round(p.chance)}${PCT()})` : "");
  const extra = [p.position, p.injury].filter(Boolean).join(", ");
  const title = [p.comment, p.return_date && t("inj.return", formatDate(p.return_date))].filter(Boolean).join(" · ");
  const impact = p.impact != null ? fmtImpact(p.impact) : "";
  return `<li class="${["Out", "Suspended", "Injured Reserve"].includes(p.status) ? "out" : "doubt"}"${title ? ` title="${esc(title)}"` : ""}>` +
    `${esc(p.player)}${extra ? ` <span class="muted">(${esc(extra)})</span>` : ""} · ${esc(st)}${impact}</li>`;
}

// shortName: en la NBA basta el apodo ("Celtics"); en fútbol se muestra el nombre entero.
export function injuriesBlock(m, shortName = true, fmtImpact = pointsImpact) {
  if (!m.injuries) return "";
  const side = (k, team) => {
    const list = m.injuries[k] || [];
    return `<div><span class="muted">${esc(shortName ? team.split(" ").slice(-1)[0] : team)}</span>` +
      (list.length ? `<ul>${list.map((p) => injuryItem(p, fmtImpact)).join("")}</ul>` : ` <span class="muted">${t("inj.none")}</span>`) + "</div>";
  };
  return `<div class="injuries"><b>${t("inj.title")}</b>${side("home", m.home)}${side("away", m.away)}</div>`;
}

export function nbaCard(m, code = "NBA") {
  const flag = m.flag;
  const vm = vmHot(code, m);
  const low = code === "NBA" ? nbaPriceTags(m) : [];
  const fair = m.pinnacle?.fair_prob;
  const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date);
  const model = m.model.elo_only ? t("model") : "Elo";
  const badge = flag
    ? `<span class="badge" title="${esc(t("nba.badgeTitle", pp(m.value[flag])))}">${t("nba.badge", sideText(flag), pp(m.value[flag]), pct(m.model[flag]))}</span>`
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
    <article class="card${flag || vm ? " flagged" : ""}${hasFav(code, m) ? " fav-match" : ""}" data-match="${esc(matchKey(m))}">
      <div class="card-top"><span class="muted small">${esc(when)}${m.postseason ? ` · ${t("nba.playoffs")}` : ""}</span>${badge}</div>
      ${vm ? `<div class="card-vm">${vmTag(code, m, vm)}</div>` : ""}
      ${low.length ? `<div class="card-vm">${low.join(" ")}</div>` : ""}
      <div class="teams">${star(code, m.home)}${teamLink(code, m.home)}<span class="vs">vs</span>${teamLink(code, m.away)}${star(code, m.away)}</div>
      <div class="prob-row"><span class="label">${model}</span>${bar2(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Pinnacle*</span>${bar2(fair)}</div>` : ""}
      <div class="facts">
        <div title="${esc(t("nba.spreadTitle"))}">${t("nba.spread")}<b>${spreadText(m.model.spread, m.home, m.away)}</b></div>
        <div title="${esc(t("nba.eloTitle"))}">Elo<b>${Math.round(m.model.elo_home)}–${Math.round(m.model.elo_away)}</b></div>
        <div title="${esc(t("nba.b2bTitle"))}">Back-to-back<b>${b2b.length ? esc(joinAnd(b2b)) : t("nba.no")}</b></div>
        ${pointsFacts(m)}
        ${coverFact(m)}
      </div>
      ${values}
      ${code === "NBA" ? nbaPricesBlock(m) : ""}
      ${adjusted}
      ${styleLine(code, m, (x) => nick("NBA", x))}
      ${injuriesBlock(m)}
    </article>`;
}

// Hándicap de Pinnacle (línea del local) y P(el local cubre) del modelo frente a Pinnacle sin margen.
export function coverFact(m) {
  const ps = m.pinnacle_spread;
  if (!ps || ps.line == null) return "";
  const line = `${ps.line > 0 ? "+" : ""}${dec(ps.line, 1)}`;
  return `<div title="${esc(t("nba.coverTitle", m.model.cover ? dec(m.model.cover.sd, 1) : "–"))}">${t("nba.cover", esc(nick("NBA", m.home)), line)}<b>${
    m.model.cover ? pct(m.model.cover.home) : "–"}</b><span class="muted">Pin. ${pct(ps.fair_prob.home)}</span></div>`;
}

// Puntos esperados (modelo de puntos para el total, Elo para la diferencia), como los goles del fútbol.
export function pointsFacts(m) {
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

export function nbaRecentTable(rows) {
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

export function injuryAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return d.injuries_source ? t("nba.adjFailed") : "";
  const g = a.market_gap;
  return t("nba.adj", {
    ppgs: dec(a.points_per_game_score, 1), source: esc(a.source), repl: dec1(a.replacement_game_score),
    offense: a.offense_share != null ? pct(a.offense_share) : null,
    gap: g ? { games: g.games, withInj: dec(g.elo_injuries * 100, 1), without: dec(g.elo * 100, 1) } : null,
  });
}

export function oddsSinceText(d) {
  return d ? t("oddsSince", longDate(d)) : t("oddsFromNow");
}

export function renderNBA() {
  const el = document.getElementById("view-NBA");
  const d = state.data.NBA;
  if (!d) { el.innerHTML = `<p class="empty">${t("loadError", t("theNBA"))}</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `${toolbar("NBA", nbaSorts())}<div class="cards" data-list="NBA"></div>`
    : emptyLeague("NBA", "nba.noMatches");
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
    <p class="muted small">${t("nba.flagged", Math.round(threshold * 100), d.model_params?.b2b_penalty ?? 0,
      d.model_params?.min_prob ? pct(d.model_params.min_prob) : null)}
    ${d.injuries_source
      ? t("nba.injuries", esc(d.injuries_source), d.injuries_updated ? esc(formatTipoff(d.injuries_updated)) : null)
      : t("nba.injuriesFailed")}
    ${injuryAdjText(d)}</p>
    ${d.matches.some((m) => m.points) ? `<p class="muted small">${t("nba.pointsNote", d.model_params?.points?.window_days)}</p>` : ""}
    ${calendarBlock("NBA")}
    ${stylesBlock("NBA")}
    ${standingsBlock("NBA")}
    <h2>${t("lastResults")}</h2>
    ${nbaRecentTable(d.recent)}`;
  bindToolbar(el, "NBA", () => {
    const shown = applyFilter("NBA", d.matches, nbaAcc);
    el.querySelector('[data-list="NBA"]').innerHTML = shown.length
      ? shown.map((m) => nbaCard(m)).join("") : `<p class="empty">${t("filter.none")}</p>`;
    setCount(el, "NBA", shown.length, d.matches.length);
  });
}

export const nbaSorts = () => ({ sorts: [["date", t("filter.byDate")], ["value", t("filter.byValue")],
  ["over", t("filter.byTotal")]], injuries: true });

// Cómo leer un partido NBA para los filtros (js/filters.js).
export const nbaAcc = {
  code: () => "NBA", match: (m) => m, at: (m) => kickoff("NBA", m).at,
  value: (m) => (m.value ? Math.max(m.value.home, m.value.away) : null),
  over: (m) => m.points?.total ?? null, flagged: (m) => Boolean(m.flag || vmHot("NBA", m)),
  injured: (m) => Boolean(m.injuries && (m.injuries.home?.length || m.injuries.away?.length)),
};
