// Comparar cuotas antes de apostar (fútbol): Bet365, Bwin, la media y la mejor del mercado (football-data.co.uk), y
// si el pick marcado llega a la cuota mínima para no perder a la larga (1 / probabilidad de acertar).
import { t } from "../i18n.js?v=26";
import { vmHot } from "./today.js?v=26";
import { LINE25, OUTCOME_LABEL, ceil2, dec, esc } from "./util.js?v=26";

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
