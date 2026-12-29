// Estilo ofensivo o defensivo de cada equipo y tipo de partido (data/styles.json, src/predictor/style.py).
// Informativo: no cambia ningún pronóstico. Sin datos (la NFL o antes de la primera actualización) no pinta nada.
import { t } from "../i18n.js?v=18";
import { PCT, dec1, esc, int, signed, state } from "./util.js?v=18";
import { hasFav, star } from "./favorites.js?v=18";
import { nick } from "./today.js?v=18";
import { teamLink } from "./team.js?v=18";

const sportOf = (code) => state.styles?.sports?.[code === "NBA" ? "nba" : "football"];
export const teamStyle = (code, team) => state.styles?.leagues?.[code]?.teams?.[team] ?? null;

/** Tipo de partido por la suma de los dos estilos: «open», «normal» o «closed» (null si falta alguno). */
export function matchType(code, m) {
  const h = teamStyle(code, m.home), a = teamStyle(code, m.away), s = sportOf(code);
  if (!h || !a || !s) return null;
  const sum = h.index + a.index;
  return sum >= s.match_threshold ? "open" : sum <= -s.match_threshold ? "closed" : "normal";
}

// Volumen de ataque frente a la media de la liga, en %.
// (con un decimal en la NBA, donde los equipos se parecen más).
const amount = (code, v) => (code === "NBA" ? Math.round(v * 1000) / 10 : Math.round(v * 100)) || 0;
const vsAvg = (code, v) => `${signed(amount(code, v), code === "NBA" ? 1 : 0)}${PCT()}`;
const side = (s) => (["balanced", "dominant", "dominated"].includes(s.label) ? "mid" : s.index > 0 ? "att" : "def");

const labelText = (s) => t("style.label")[s.label];

// «un 36 % menos» o «lo mismo»
const diffText = (code, v) => (amount(code, v) === 0 ? t("style.same") : t("style.diffPct", `${dec1(Math.abs(amount(code, v)))}${PCT()}`, v > 0));

export const styleTag = (code, s) => `<span class="tag style-${side(s)}" title="${esc(styleText(code, s))}">${labelText(s)}</span>`;
export const styleText = (code, s) => t("style.explain", diffText(code, s.attack), diffText(code, s.conceded), code === "NBA");
// «25,4 remates, 8,9 tiros a puerta y 9,8 córners», con las medias de un tipo de partido
const statList = (h, keys) => joinAnd2(keys.filter((k) => h.stats[k] != null).map((k) => `${dec1(h.stats[k])} ${t("style.stat")[k]}`));
const joinAnd2 = (l) => (l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} ${t("and")} ${l.at(-1)}`);
const keysOf = (code) => [...(sportOf(code)?.shown ?? []), code === "NBA" ? "points" : "goals"];

/** Línea de la tarjeta: estilo de cada equipo, tipo de partido y qué pasó en partidos así. */
export function styleLine(code, m, short = (x) => x) {
  const type = matchType(code, m);
  if (!type) return "";
  const one = (team) => `<span class="style-team">${esc(short(team))} ${styleTag(code, teamStyle(code, team))}</span>`;
  const h = sportOf(code).history?.[type];
  return `<div class="style-line"><b>${t("style.title")}</b> ${one(m.home)} ${one(m.away)}
    <div>${t("style.match")[type]}${h ? ` <span class="muted">${t("style.history", statList(h, keysOf(code)))}</span>` : ""}</div></div>`;
}

/** Etiqueta de «Hoy»: solo si se espera un partido abierto o cerrado. */
export function matchTypeTag(code, m) {
  const type = matchType(code, m);
  if (!type || type === "normal") return "";
  const names = [m.home, m.away].map((x) => `${x}: ${labelText(teamStyle(code, x)).toLowerCase()}`).join(" · ");
  return `<span class="tag" title="${esc(names)}">${t("style.match")[type]}</span>`;
}

/** Bloque «Estilo de los equipos» de una pestaña, del más ofensivo al más defensivo. */
export function stylesBlock(code) {
  const teams = Object.entries(state.styles?.leagues?.[code]?.teams ?? {}).sort((a, b) => b[1].index - a[1].index);
  if (!teams.length) return "";
  const shown = sportOf(code)?.shown ?? [];
  const max = Math.max(...teams.map(([, s]) => Math.abs(s.index))) || 1;
  const body = teams.map(([name, s]) => {
    const w = (Math.abs(s.index) / max) * 50;
    return `<tr class="${hasFav(code, name) ? "fav-row" : ""}">
      <td class="team-cell">${star(code, name)}${teamLink(code, name, code === "NBA" ? nick(code, name) : name)}</td>
      <td>${styleTag(code, s)}</td>
      <td class="style-bar" aria-hidden="true"><span class="${side(s)}" style="width:${w}%;${s.index >= 0 ? "left:50%" : "right:50%"}"></span></td>
      <td class="num">${vsAvg(code, s.attack)}</td><td class="num">${vsAvg(code, s.conceded)}</td>
      ${shown.map((k) => `<td class="num">${dec1(s.stats[k]?.[0])} <span class="muted">/ ${dec1(s.stats[k]?.[1])}</span></td>`).join("")}</tr>`;
  }).join("");
  const h = sportOf(code)?.history ?? {};
  const hist = h.open && h.closed
    ? t("style.noteHistory", statList(h.open, keysOf(code)), int(h.open.matches), statList(h.closed, keysOf(code)), int(h.closed.matches), code === "NBA") : "";
  return `<h2 id="style-${code}">${t("style.blockTitle")}</h2>
    <div class="table-scroll"><table class="standings styles-t">
      <thead><tr><th>${t("th.team")}</th><th>${t("style.title")}</th>
        <th class="style-axis"><span>${t("style.axisDef")}</span><span>${t("style.axisAtt")}</span></th>
        <th class="num">${t("style.attacks")}</th><th class="num">${t("style.allows")}</th>
        ${shown.map((k) => `<th class="num">${t("style.col")[k]}</th>`).join("")}</tr></thead>
      <tbody>${body}</tbody></table></div>
    <p class="muted small">${t("style.note", code === "NBA")} ${hist}</p>`;
}
