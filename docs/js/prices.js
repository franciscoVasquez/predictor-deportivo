// Comparar cuotas antes de apostar y avisar si el pick marcado no llega a la cuota mínima para no perder a la larga
// (1 / probabilidad de acertar). Fútbol: Bet365, Bwin, la media y la mejor del mercado (football-data.co.uk).
// NBA: Pinnacle y las casas de The Odds API (`houses`), que no trae Bet365.
import { t } from "../i18n.js?v=28";
import { nick, vmHot } from "./today.js?v=28";
import { LINE25, OUTCOME_LABEL, ceil2, dec, esc, state } from "./util.js?v=28";

const SIDES = ["home", "draw", "away", "over25", "under25"];
const HOUSES = [["bet365", "Bet365"], ["bwin", "Bwin"], ["avg", null], ["best", null]];

const house = (m, k) => (k === "bet365" ? m.bet365?.odds : m.prices?.[k]);

// La mejor cuota conocida; si la fuente no da la del mercado, la de Bet365.
const bestOdds = (m, side) => Math.max(0, ...HOUSES.filter(([k]) => k !== "avg").map(([k]) => house(m, k)?.[side] ?? 0)) || null;

/** Picks marcados del partido, con la cuota mínima y a qué llega cada una:
 *  "ok" (Bet365 llega), "other" (solo otra casa) o "low" (ninguna). */
export function priceChecks(code, m) {
  const out = [];
  const add = (side, label, p) => {
    const b365 = m.bet365?.odds?.[side];
    if (!(p > 0) || b365 == null) return;
    const min = ceil2(1 / p), best = bestOdds(m, side);
    out.push({ side, label, b365, best, min, compared: m.prices?.best?.[side] != null,
      kind: b365 >= min ? "ok" : best >= min ? "other" : "low" });
  };
  if (m.flag) add(m.flag, m.flag === "draw" ? OUTCOME_LABEL.draw : m[m.flag], m.hit_prob ?? m.model[m.flag]);
  const vm = vmHot(code, m);
  if (vm?.status === "VALOR" && vm.market === "over_under") {
    add(`${vm.pick}25`, t("price.goals", vm.pick === "over", LINE25()), vm.p_model?.[vm.pick]);
  }
  return out;
}

/** Aviso corto para Hoy y la cabecera de la tarjeta, solo si Bet365 no llega a la mínima. */
export const priceTags = (code, m) => priceChecks(code, m).filter((c) => c.kind !== "ok").map((c) =>
  `<span class="tag tag-low" title="${esc(t(`price.${c.kind}`, c.label, dec(c.b365), dec(c.min), dec(c.best), c.compared))}">${
    esc(t("price.tag", c.label, dec(c.min)))}</span>`);

export function pricesBlock(code, m) {
  const checks = priceChecks(code, m);
  const rows = HOUSES.filter(([k]) => house(m, k));
  if (!checks.length && rows.length < 2) return "";
  const picked = new Set(checks.map((c) => c.side));
  const head = { ...OUTCOME_LABEL, over25: `+${LINE25()}`, under25: `−${LINE25()}` };
  const cell = (k, s) => {
    const v = house(m, k)?.[s];
    return `<td class="num${picked.has(s) ? " pick" : ""}">${v == null ? "–" : dec(v)}</td>`;
  };
  return `<div class="prices">
    ${checks.map((c) => `<p class="price-${c.kind}">${t(`price.${c.kind}`, esc(c.label), dec(c.b365), dec(c.min), dec(c.best), c.compared)}${c.side.endsWith("25") ? t("price.raw") : ""}</p>`).join("")}
    ${rows.length < 2 ? "" : `<details${checks.length ? " open" : ""}><summary>${t("price.title")}</summary>
      <table class="form-avg"><thead><tr><th></th>${SIDES.map((s) => `<th class="num">${head[s]}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(([k, name]) => `<tr${k === "best" ? ` class="best"` : ""}><td>${name ?? t(`price.${k}`)}</td>${SIDES.map((s) => cell(k, s)).join("")}</tr>`).join("")}</tbody></table>
      <p class="muted">${t("price.note")}</p></details>`}
  </div>`;
}

// ------------------------------------------------------------------ NBA

const MARKETS = [["win", ["home", "away"]], ["total", ["over", "under"]], ["spread", ["home", "away"]]];

// Pinnacle con el mismo formato que las demás casas.
function nbaHouses(m) {
  const pin = { name: "Pinnacle", win: m.pinnacle?.odds };
  if (m.pinnacle_total) pin.total = { line: m.pinnacle_total.line, ...m.pinnacle_total.odds };
  if (m.pinnacle_spread) pin.spread = { line: m.pinnacle_spread.line, ...m.pinnacle_spread.odds };
  return m.pinnacle ? [pin, ...(m.houses ?? [])] : m.houses ?? [];
}

const signedLine = (line) => `${line > 0 ? "+" : ""}${dec(line, 1)}`;

/** Picks marcados (ganador, puntos y hándicap) con su mínima y la casa que mejor paga esa misma línea. */
export function nbaPriceChecks(m) {
  const row = (rows) => (rows ?? []).find((r) => r.status === "VALOR" && r.date === m.date && r.home === m.home && r.away === m.away);
  const picks = [];
  if (m.flag) picks.push({ market: "win", side: m.flag, label: nick("NBA", m[m.flag]), p: m.model[m.flag] });
  const tot = row(state.vm?.nba?.totals), sp = row(state.vm?.nba?.spreads);
  if (tot) picks.push({ market: "total", side: tot.pick, line: tot.line, label: t("price.points", tot.pick === "over", dec(tot.line, 1)), p: tot.p_model[tot.pick] });
  if (sp) {
    picks.push({ market: "spread", side: sp.pick, line: sp.line, p: sp.p_model[sp.pick],
      label: `${nick("NBA", m[sp.pick])} ${signedLine(sp.pick === "home" ? sp.line : -sp.line)}` });
  }
  return picks.flatMap((c) => {
    const offers = nbaHouses(m).filter((h) => h[c.market]?.[c.side] != null && (c.line == null || h[c.market].line === c.line))
      .sort((a, b) => b[c.market][c.side] - a[c.market][c.side]);
    if (!offers.length || !(c.p > 0)) return [];
    const min = ceil2(1 / c.p), best = offers[0][c.market][c.side];
    return [{ ...c, min, best, house: offers[0].name, kind: best >= min ? "ok" : "low" }];
  });
}

const nbaText = (c, f = (s) => s) => t(`price.nba.${c.kind}`, f(c.label), dec(c.min), dec(c.best), f(c.house));

export const nbaPriceTags = (m) => nbaPriceChecks(m).filter((c) => c.kind === "low").map((c) =>
  `<span class="tag tag-low" title="${esc(nbaText(c).replace(/<[^>]+>/g, ""))}">${esc(t("price.tag", c.label, dec(c.min)))}</span>`);

export function nbaPricesBlock(m) {
  const checks = nbaPriceChecks(m), houses = nbaHouses(m);
  if (!checks.length && houses.length < 2) return "";
  const ref = houses[0];
  // La mejor cuota de cada columna, entre las casas con la misma línea que la primera (Pinnacle).
  const same = (h, mk) => h[mk] && (mk === "win" || h[mk].line === ref[mk]?.line);
  const top = (mk, s) => Math.max(...houses.filter((h) => same(h, mk)).map((h) => h[mk][s]));
  const cell = (h, mk, s) => {
    if (!h[mk]) return `<td class="num">–</td>`;
    const cls = ["num", checks.some((c) => c.market === mk && c.side === s) && "pick", same(h, mk) && h[mk][s] === top(mk, s) && "top"];
    const line = same(h, mk) ? "" : `<small class="muted">${mk === "total" ? dec(h[mk].line, 1) : signedLine(s === "home" ? h[mk].line : -h[mk].line)}</small>`;
    return `<td class="${cls.filter(Boolean).join(" ")}">${dec(h[mk][s])}${line}</td>`;
  };
  const head = (mk, s) => (mk === "win" ? esc(nick("NBA", m[s]))
    : mk === "total" ? t("price.points", s === "over", dec(ref.total.line, 1))
      : `${esc(nick("NBA", m[s]))} ${signedLine(s === "home" ? ref.spread.line : -ref.spread.line)}`);
  const cols = MARKETS.filter(([mk]) => ref?.[mk]);
  const table = (mk, sides) => `<table class="form-avg"><thead><tr><th>${t(`price.nba.${mk}`)}</th>${
    sides.map((s) => `<th class="num">${head(mk, s)}</th>`).join("")}</tr></thead><tbody>${
    houses.filter((h) => h[mk]).map((h) => `<tr><td>${esc(h.name)}</td>${sides.map((s) => cell(h, mk, s)).join("")}</tr>`).join("")}</tbody></table>`;
  return `<div class="prices">
    ${checks.map((c) => `<p class="price-${c.kind}">${nbaText(c, esc)}</p>`).join("")}
    ${houses.length < 2 ? "" : `<details${checks.length ? " open" : ""}><summary>${t("price.title")}</summary>
      ${cols.map(([mk, sides]) => table(mk, sides)).join("")}
      <p class="muted">${t("price.nba.note")}</p></details>`}
  </div>`;
}
