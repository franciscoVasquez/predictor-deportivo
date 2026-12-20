// Clasificación real y proyectada (standings_<liga>.json), al final de cada pestaña de liga y de la NBA.
import { t } from "../i18n.js?v=14";
import { esc, pct, dec1, signed, state, longDate } from "./util.js?v=14";
import { hasFav, star } from "./favorites.js?v=14";
import { teamLink } from "./team.js?v=14";

// Probabilidad corta para tablas: «<1 %» y «>99 %» en vez de 0 y 100 cuando no es imposible ni segura.
export function prob(p) {
  if (p == null) return "–";
  if (p === 0) return "–";
  if (p < 0.005) return `<${pct(0.01)}`;
  if (p > 0.995 && p < 1) return `>${pct(0.99)}`;
  return pct(p);
}

const heat = (p) => (p == null || p < 0.005 ? "" : ` style="background:color-mix(in srgb, var(--value) ${Math.round(8 + p * 40)}%, transparent)"`);

function change(code, row, prev) {
  const before = prev?.teams?.[row.team];
  if (!before) return "–";
  const now = code === "NBA" ? row.exp_wins : row.exp_points;
  const d = now - before.exp_points;
  if (Math.abs(d) < 0.05) return `<span class="muted">=</span>`;
  return `<span class="${d > 0 ? "pos" : "neg"}">${d > 0 ? "▲" : "▼"} ${signed(d, 1)}</span>`;
}

const formPills = (f) => `<span class="pills">${(f || []).map((r) =>
  `<span class="pill r${r}">${t("form.letter")[r]}</span>`).join("")}</span>`;

function zoneCols(d) {
  return d.zones.map((z) => ({ key: z.key, label: t(`st.zone.${z.key}`, z.first, z.last) }));
}

function footballTable(code, d) {
  const cols = zoneCols(d);
  const zoneOf = (pos) => d.zones.find((z) => z.key !== "title" && pos >= z.first && pos <= z.last)?.key;
  const body = d.table.map((r) => `<tr class="${hasFav(code, r.team) ? "fav-row" : ""}">
      <td class="num pos-cell z-${zoneOf(r.position) || "none"}">${r.position}</td>
      <td class="team-cell">${star(code, r.team)}${teamLink(code, r.team)}</td>
      <td class="num">${r.played}</td><td class="num"><b>${r.points}</b></td>
      <td class="num">${signed(r.gd, 0)}</td><td class="hide-sm">${formPills(r.form)}</td>
      <td class="num">${dec1(r.exp_points)}</td>
      ${cols.map((c) => `<td class="num"${heat(r.zones[c.key])}>${prob(r.zones[c.key])}</td>`).join("")}
      <td class="num">${change(code, r, d.previous)}</td></tr>`).join("");
  return `<div class="table-scroll"><table class="standings">
    <thead><tr><th class="num">#</th><th>${t("th.team")}</th><th class="num" title="${esc(t("st.playedTitle"))}">${t("st.played")}</th>
      <th class="num">${t("st.points")}</th><th class="num" title="${esc(t("st.gdTitle"))}">${t("st.gd")}</th>
      <th class="hide-sm">${t("st.form")}</th><th class="num" title="${esc(t("st.expTitle"))}">${t("st.exp")}</th>
      ${cols.map((c) => `<th class="num">${c.label}</th>`).join("")}
      <th class="num" title="${esc(t("st.changeTitle"))}">${t("st.change")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function nbaTable(d, conf, rows) {
  const cols = zoneCols(d);
  const body = rows.map((r) => `<tr class="${hasFav("NBA", r.team) ? "fav-row" : ""}">
      <td class="num pos-cell z-${r.position <= 6 ? "playoffs" : r.position <= 10 ? "playin" : "none"}">${r.position}</td>
      <td class="team-cell">${star("NBA", r.team)}${teamLink("NBA", r.team)}</td>
      <td class="num">${r.won}–${r.lost}</td><td class="num">${r.pct == null ? "–" : r.pct.toFixed(3).replace(/^0/, "")}</td>
      <td class="num">${r.games_back ? dec1(r.games_back) : "–"}</td>
      <td class="num">${Math.round(r.exp_wins)}–${Math.round(r.exp_losses)}</td>
      ${cols.map((c) => `<td class="num"${heat(r.zones[c.key])}>${prob(r.zones[c.key])}</td>`).join("")}
      <td class="num">${change("NBA", r, d.previous)}</td></tr>`).join("");
  return `<h3 class="sub-h">${t(`st.conf.${conf}`)}</h3><div class="table-scroll"><table class="standings">
    <thead><tr><th class="num">#</th><th>${t("th.team")}</th><th class="num">${t("st.record")}</th><th class="num">%</th>
      <th class="num" title="${esc(t("st.gbTitle"))}">${t("st.gb")}</th><th class="num" title="${esc(t("st.expWinsTitle"))}">${t("st.expRecord")}</th>
      ${cols.map((c) => `<th class="num">${c.label}</th>`).join("")}
      <th class="num" title="${esc(t("st.changeTitle"))}">${t("st.change")}</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

/** Bloque «Clasificación y proyección» de una pestaña (vacío si aún no hay datos). */
export function standingsBlock(code) {
  const d = state.standings?.[code];
  if (!d) return "";
  const tables = code === "NBA"
    ? Object.entries(d.conferences).map(([c, rows]) => nbaTable(d, c, rows)).join("")
    : footballTable(code, d);
  const prev = d.previous ? t("st.changeSince", longDate(d.previous.date)) : t("st.noChange");
  return `<h2 id="standings-${code}">${t("st.title")}</h2>
    ${tables}
    <p class="muted small">${t(code === "NBA" ? "st.noteNBA" : "st.note", d.remaining, d.simulations.toLocaleString(), d.tiebreak)} ${prev}</p>`;
}
