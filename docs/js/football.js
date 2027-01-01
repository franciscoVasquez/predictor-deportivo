import { t } from "../i18n.js?v=28";
import { hasFav, star } from "./favorites.js?v=28";
import { applyFilter, bindToolbar, setCount, toolbar } from "./filters.js?v=28";
import { teamLink } from "./team.js?v=28";
import { standingsBlock } from "./standings.js?v=28";
import { emptyLeague } from "./next.js?v=28";
import { styleLine, stylesBlock } from "./style.js?v=28";
import { calendarBlock } from "./calendar.js?v=28";
import { kickoff, matchKey, vmHot, vmTag } from "./today.js?v=28";
import { priceTags, pricesBlock } from "./prices.js?v=28";
import { injuriesBlock } from "./nba.js?v=28";
import { LEAGUES, LINE25, OUTCOME_LABEL, PCT, dec, dec1, decSep, esc, formatDate, longDate, num, pct, pp, state } from "./util.js?v=28";

// ------------------------------------------------------------------ partidos

export function bar(p) {
  const seg = (cls, v) => {
    const w = Math.max(0, v * 100);
    return `<span class="${cls}" style="width:${w}%">${w >= 12 ? Math.round(w) : ""}</span>`;
  };
  return `<div class="bar" role="img" aria-label="1 ${pct(p.home)}, X ${pct(p.draw)}, 2 ${pct(p.away)}">` +
    seg("h", p.home) + seg("d", p.draw) + seg("a", p.away) + "</div>";
}

// Etiqueta de «valor»: con hit_prob (fútbol), la probabilidad de acertar corregida con el backtest; sin ella
// (NBA, NFL o un JSON anterior), la del modelo y cuánto supera a la casa.
export const hitBadge = (m, side) => (m.hit_prob != null
  ? t("card.badgeHit", side, pct(m.hit_prob)) : t("card.badge", side, pp(m.value[m.flag]), pct(m.model[m.flag])));
export const hitTitle = (m) => (m.hit_prob != null
  ? t("card.badgeHitTitle", pct(m.hit_prob), pct(m.model[m.flag]), pct(m.bet365.fair_prob[m.flag]))
  : t("card.badgeTitle", pp(m.value[m.flag])));

export function matchCard(m, code) {
  const flag = m.flag;
  const vm = vmHot(code, m);
  const fair = m.bet365?.fair_prob;
  const badge = flag
    ? `<span class="badge" title="${esc(hitTitle(m))}">${hitBadge(m, OUTCOME_LABEL[flag])}</span>`
    : "";
  const low = priceTags(code, m);
  const values = m.value
    ? `<div class="values">${t("card.diff")} ` +
      ["home", "draw", "away"].map((k) =>
        `${OUTCOME_LABEL[k]} <span class="${m.value[k] > 0 ? "pos" : ""}">${pp(m.value[k])}</span>`).join(" · ") +
      `</div>`
    : `<div class="values">${t("card.noOdds")}</div>`;
  return `
    <article class="card${flag || vm ? " flagged" : ""}${hasFav(code, m) ? " fav-match" : ""}" data-match="${esc(matchKey(m))}">
      <div class="card-top"><span class="muted small">${esc(formatDate(m.date, m.time))}</span>${badge}</div>
      ${vm ? `<div class="card-vm">${vmTag(code, m, vm)}</div>` : ""}
      ${low.length ? `<div class="card-vm">${low.join(" ")}</div>` : ""}
      <div class="teams">${star(code, m.home)}${teamLink(code, m.home)}<span class="vs">vs</span>${teamLink(code, m.away)}${star(code, m.away)}</div>
      <div class="prob-row"><span class="label">${t("model")}</span>${bar(m.model)}</div>
      ${fair ? `<div class="prob-row"><span class="label">Bet365*</span>${bar(fair)}</div>` : ""}
      ${rawModelLine(m)}
      <div class="facts">
        <div>${t("card.xg")}<b>${num(m.model.xg_home, 2)} – ${num(m.model.xg_away, 2)}</b></div>
        <div>${t("card.topScore")}<b>${esc(m.model.top_score)}</b></div>
        <div>${t("card.over25", LINE25())}<b>${pct(m.model.over25)}</b>${fair?.over25 != null ? `<span class="muted">B365 ${pct(fair.over25)}</span>` : ""}</div>
      </div>
      ${values}
      ${pricesBlock(code, m)}
      ${refereeBlock(m)}
      ${styleLine(code, m)}
      ${formBlock(m)}
      ${injuriesBlock(m, false, goalImpact)}
    </article>`;
}

// Árbitro designado: si deja jugar o es estricto, y faltas y tarjetas que se esperan con él.
export function refereeBlock(m) {
  const r = m.referee;
  if (!r) return "";
  const cell = (s, d) => `<td class="num">${s.avg == null ? "–" : num(s.avg, d)}</td><td class="num"><b>${s.expected == null ? "–" : num(s.expected, d)}</b></td>`;
  const labels = t("ref.rows");
  return `<div class="referee">
    <b>${t("ref.title", esc(r.name))} <span class="tag ref-${esc(r.style)}" title="${esc(t("ref.styleTitle"))}">${t("ref.style")[r.style] ?? ""}</span></b>
    <table class="form-avg"><thead><tr><th>${t("ref.matches", r.matches)}</th><th class="num">${t("ref.avg")}</th><th class="num">${t("ref.expected")}</th></tr></thead>
      <tbody><tr><td>${labels[0]}</td>${cell(r.fouls, 1)}</tr><tr><td>${labels[1]}</td>${cell(r.cards, 1)}</tr></tbody></table>
  </div>`;
}

// Parte de los goles esperados que resta una baja (fútbol); solo se muestra desde 0,5 %.
export function goalImpact(v) {
  return v >= 0.005
    ? ` <span class="impact" title="${esc(t("card.goalImpactTitle"))}">${t("card.goalImpact", pct(v, 1))}</span>`
    : "";
}

// Modelo sin bajas y lo que resta cada equipo (solo si el partido viene ajustado por bajas).
export function rawModelLine(m) {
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

export function formPill(g) {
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
export function formBlock(m) {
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

export function recentTable(rows) {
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
export function resultsUntil(rows) {
  const official = (rows ?? []).filter((m) => !m.provisional);
  const nProv = (rows ?? []).length - official.length;
  if (!official.length) return "";
  const last = official.reduce((max, m) => (m.date > max ? m.date : max), official[0].date);
  return `<p class="nota small">${nProv ? t("recent.untilProv", longDate(last), nProv) : t("recent.until", longDate(last))}</p>`;
}

export function renderLeague(code) {
  const el = document.getElementById(`view-${code}`);
  const d = state.data[code];
  if (!d) { el.innerHTML = `<p class="empty">${t("loadError", LEAGUES[code])}</p>`; return; }
  const threshold = d.model_params?.value_threshold ?? 0.05;
  const cards = d.matches.length
    ? `${toolbar(code, footballSorts())}<div class="cards" data-list="${code}"></div>`
    : emptyLeague(code, "league.noMatches");
  el.innerHTML = `
    <h2>${t("league.title", esc(d.name))}</h2>
    <div class="legend">
      <span><i style="background:var(--home)"></i>${t("legend.home1")}</span>
      <span><i style="background:var(--draw)"></i>${t("legend.drawX")}</span>
      <span><i style="background:var(--away)"></i>${t("legend.away2")}</span>
      <span>${t("legend.bet365")}</span>
    </div>
    ${cards}
    <p class="muted small">${t("league.flagged", Math.round(threshold * 100), d.model_params?.market_favorite_only,
      d.model_params?.min_prob ? pct(d.model_params.min_prob) : null, d.model_params?.style_weight > 0, d.injuries_ok, d.model_params?.hit_weight < 1)}
    ${d.injuries_ok
      ? `${t("league.injuries", esc(d.injuries_source))} ${footballAdjText(d)}`
      : d.injuries_source ? t("league.injuriesFailed") : t("league.injuriesNone")}
    ${d.form_ok ? t("league.form", esc(d.form_source)) : d.form_source ? t("league.formFailed") : ""}
    ${d.referees_ok ? t("league.referees", d.referees_source && `<a href="${esc(d.referees_source.url)}" rel="noopener">${esc(d.referees_source.name)}</a>`, d.referees_corners) : ""}</p>
    ${calendarBlock(code)}
    ${stylesBlock(code)}
    ${standingsBlock(code)}
    <h2>${t("lastResults")}</h2>
    ${resultsUntil(d.recent)}
    ${recentTable(d.recent)}`;
  bindToolbar(el, code, () => {
    const shown = applyFilter(code, d.matches, footballAcc(code));
    el.querySelector(`[data-list="${code}"]`).innerHTML = shown.length
      ? shown.map((m) => matchCard(m, code)).join("") : `<p class="empty">${t("filter.none")}</p>`;
    setCount(el, code, shown.length, d.matches.length);
  });
}

export const footballSorts = () => ({ sorts: [["date", t("filter.byDate")], ["value", t("filter.byValue")],
  ["over", t("filter.byOver", LINE25())]], injuries: true });

const maxValue = (v) => (v ? Math.max(...["home", "draw", "away"].map((k) => v[k] ?? -Infinity)) : null);
const injured = (m) => Boolean(m.injuries && (m.injuries.home?.length || m.injuries.away?.length));

// Cómo leer un partido de fútbol para los filtros (js/filters.js).
export const footballAcc = (code) => ({
  code: () => code, match: (m) => m, at: (m) => kickoff(code, m).at,
  value: (m) => maxValue(m.value), over: (m) => m.model.over25, flagged: (m) => Boolean(m.flag || vmHot(code, m)), injured,
});

export function footballAdjText(d) {
  const a = d.injury_adjustment;
  if (!a) return t("league.adjNone");
  const g = a.market_gap;
  return t("league.adj", {
    scale: decSep(String(a.scale)), keepTotal: a.keep_total,
    gap: g ? { matches: g.matches, withInj: dec(g.model_injuries * 100, 1), without: dec(g.model * 100, 1) } : null,
  });
}
