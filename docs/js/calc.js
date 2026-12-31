// Calculadora de combinadas (pestaña «Combinadas»): probabilidad conjunta de apuestas de partidos distintos y
// cuota a partir de la que compensan. Una sola apuesta por partido: dos del mismo están relacionadas y sus
// probabilidades no se multiplican. Goles: líneas publicadas en predictions_<liga>.json. NBA y NFL: cualquier
// línea, con la misma normal que models/nba_points.py (p_over). Las selecciones se guardan en localStorage.
import { t, LANG } from "../i18n.js?v=25";
import { COMP_NAMES, SOURCES, dec, esc, formatDate, formatTipoff, int, isUS, num, pct, readPref, savePref, state } from "./util.js?v=25";
import { kickoff, matchKey } from "./today.js?v=25";

const GOAL_LINES = [1.5, 2.5, 3.5];
const SPAN = { spread: 20, total: 30 };   // puntos a cada lado de lo esperado que se ofrecen en la lista de líneas
const STRESS = 0.05;                      // exceso de confianza por selección en el aviso de las combinadas

// ------------------------------------------------------------------ probabilidades (sin DOM)

// Φ(x), aproximación de Abramowitz y Stegun 7.1.26 (error < 1e-6)
function cdf(x) {
  const z = Math.abs(x) / Math.SQRT2, k = 1 / (1 + 0.3275911 * z);
  const tail = k * (0.254829592 + k * (-0.284496736 + k * (1.421413741 + k * (-1.453152027 + k * 1.061405429)))) * Math.exp(-z * z) / 2;
  return x > 0 ? 1 - tail : tail;
}

// P(más de la línea) ~ Normal(mu, sd). Con línea entera, sin contar el empate (se devuelve).
export function pOver(mu, sd, line) {
  const half = Number.isInteger(line) ? 0.5 : 0;
  const over = 1 - cdf((line + half - mu) / sd), under = cdf((line - half - mu) / sd);
  return over / (over + under);
}

const spreadSd = (m) => m.model.spread_sd ?? m.model.cover?.sd ?? null;
const goalKey = (line) => `over${Math.round(line * 10)}`;

/** Mercados que se pueden calcular de un partido. */
export function markets(code, m) {
  if (!isUS(code)) return goalLines(m).length ? ["win", "total"] : ["win"];
  return ["win", ...(spreadSd(m) ? ["spread"] : []), ...(m.points?.sd ? ["total"] : [])];
}
const goalLines = (m) => GOAL_LINES.filter((l) => m.model[goalKey(l)] != null);

export const sides = (code, market) => (market === "total" ? ["over", "under"]
  : market === "win" && !isUS(code) ? ["home", "draw", "away"] : ["home", "away"]);

// En los partidos de fútbol marcados como valor, la misma probabilidad corregida que la tarjeta (hit_prob); lo
// que pierde el marcado se reparte entre los otros dos resultados, para que sigan sumando 1.
function winProb(m, side) {
  const p = m.model[side] ?? null;
  if (p == null || !m.flag || m.hit_prob == null) return p;
  return side === m.flag ? m.hit_prob : p * (1 - m.hit_prob) / (1 - m.model[m.flag]);
}

/** Probabilidad del modelo para {market, side, line}; en el hándicap, ``line`` es la del equipo elegido. */
export function legProb(code, m, { market, side, line }) {
  if (market === "win") return winProb(m, side);
  if (market === "total") {
    const over = isUS(code) ? (m.points?.sd ? pOver(m.points.total, m.points.sd, line) : null) : m.model[goalKey(line)];
    return over == null ? null : side === "over" ? over : 1 - over;
  }
  const sd = spreadSd(m), win = m.model[side];
  if (!sd) return null;
  const p = pOver(side === "home" ? m.model.spread : -m.model.spread, sd, -line);
  // El ganador sale de otra curva (la logística del Elo): cubrir +1,5 no puede ser menos probable que ganar.
  return line > 0 ? Math.max(p, win) : line < 0 ? Math.min(p, win) : win;
}

/** Probabilidad de la casa sin margen para la misma apuesta, o null si no tiene cuota de esa línea. */
export function houseProb(code, m, { market, side, line }) {
  if (market === "win") return (m.bet365 ?? m.pinnacle ?? m.market)?.fair_prob?.[side] ?? null;
  if (!isUS(code)) {
    const over = line === 2.5 ? m.bet365?.fair_prob?.over25 : null;
    return over == null ? null : side === "over" ? over : 1 - over;
  }
  const mk = market === "total" ? m.pinnacle_total ?? m.market_total : m.pinnacle_spread ?? m.market_spread;
  const own = market === "spread" && side === "away" ? -line : line;
  return mk && mk.line === own ? mk.fair_prob[side] : null;
}

/** Resumen de una combinada: ``ps`` probabilidades por selección, ``evMin`` margen exigido a cada una. */
export function combine(ps, evMin) {
  const p = ps.reduce((a, b) => a * b, 1);
  return { p, fair: 1 / p, min: ceil2((1 + evMin) ** ps.length / p),
    stress: ps.reduce((a, b) => a * Math.max(b - STRESS, 0), 1) };
}
const ceil2 = (v) => Math.ceil(v * 100 - 1e-6) / 100;

/** La regla de valor de la web: "good" (buena cuota y acierto probable), "unlikely" (no llega a ``minProb``),
 *  "review" (la cuota se aleja tanto del modelo que lo normal es que falle el modelo) o "bad". */
export const verdict = (p, min, odds, minProb, edgeMax) => (odds < min ? "bad"
  : p - 1 / odds > edgeMax ? "review" : p < minProb ? "unlikely" : "good");

// ------------------------------------------------------------------ selecciones

const evMin = () => state.vm?.rules?.ev_min ?? 0.03;
const edgeMax = () => state.vm?.rules?.edge_max ?? 0.12;
const minProb = () => state.vm?.rules?.min_prob ?? 0.65;

function load() {
  try { const v = JSON.parse(readPref("calc.legs") || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
const store = (legs) => savePref("calc.legs", JSON.stringify(legs));

let sel = {};            // lo elegido en el formulario: {id, market, side, line}
let odds = "";

const idOf = (code, m) => `${code}/${matchKey(m)}`;

// Partidos por empezar, por competición y hora: [{id, code, m, at}]
function openMatches(now = new Date()) {
  return SOURCES.flatMap((code) => (state.data[code]?.matches ?? [])
    .map((m) => ({ id: idOf(code, m), code, m, at: kickoff(code, m).at }))
    .filter((it) => it.at > now).sort((a, b) => a.at - b.at));
}

const signedLine = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${dec(Math.abs(v), 1)}`;

function legText(code, m, { market, side, line }) {
  if (market === "win") return side === "draw" ? t("calc.draw") : t("calc.wins", m[side]);
  if (market === "total") return t("calc.total", side === "over", dec(line, 1), !isUS(code));
  return `${m[side]} ${signedLine(line)}`;
}

const half = (v) => Math.round(v * 2) / 2;

// Líneas que se ofrecen y la que sale elegida (la de la casa si la hay; si no, la más igualada acabada en ,5)
function lineOptions(code, m, market, side) {
  if (!isUS(code)) return { list: goalLines(m), first: goalLines(m).includes(2.5) ? 2.5 : goalLines(m)[0] };
  const sign = side === "away" ? -1 : 1;
  const mid = market === "total" ? m.points.total : -sign * m.model.spread;
  const mk = market === "total" ? (m.pinnacle_total ?? m.market_total)?.line : (m.pinnacle_spread ?? m.market_spread)?.line;
  const span = SPAN[market], list = [];
  for (let v = half(mid - span); v <= mid + span; v += 0.5) if (market === "total" ? v > 0 : v !== 0) list.push(v);
  const first = mk == null ? Math.floor(mid) + 0.5 : market === "spread" ? sign * mk : mk;
  return { list, first: list.includes(first) ? first : list[Math.floor(list.length / 2)] };
}

// Completa la selección del formulario con valores válidos para el partido y el mercado elegidos.
function normalize(items) {
  const it = items.find((x) => x.id === sel.id) ?? items[0];
  const ms = markets(it.code, it.m);
  const market = ms.includes(sel.market) ? sel.market : ms[0];
  const ss = sides(it.code, market);
  const side = ss.includes(sel.side) ? sel.side : ss[0];
  let line = null, list = [];
  if (market !== "win") {
    const o = lineOptions(it.code, it.m, market, side);
    list = o.list;
    line = it.id === sel.id && market === sel.market && list.includes(sel.line) ? sel.line : o.first;
  }
  sel = { id: it.id, market, side, line };
  return { it, ms, ss, list };
}

// ------------------------------------------------------------------ pintado

function picker(items, legs) {
  const { it, ms, ss, list } = normalize(items);
  const { code, m } = it;
  const opt = (v, label, on) => `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(label)}</option>`;
  const groups = SOURCES.map((c) => [c, items.filter((x) => x.code === c)]).filter(([, l]) => l.length)
    .map(([c, l]) => `<optgroup label="${esc(COMP_NAMES[c])}">${l.map((x) =>
      opt(x.id, `${x.m.home} – ${x.m.away} · ${x.m.tipoff ? formatTipoff(x.m.tipoff) : formatDate(x.m.date, x.m.time)}`, x.id === it.id)).join("")}</optgroup>`).join("");
  const name = { win: t("calc.m.win", !isUS(code)), total: t("calc.m.total", !isUS(code)), spread: t("calc.m.spread") };
  const sideName = (s) => (s === "over" || s === "under" ? t(`calc.${s}`) : s === "draw" ? t("calc.draw") : m[s]);
  const lineText = (v) => `${sel.market === "spread" ? signedLine(v) : dec(v, 1)} · ${pct(legProb(code, m, { ...sel, line: v }))}`;
  const p = legProb(code, m, sel);
  const taken = legs.some((l) => l.id === it.id);
  return `<div class="calc-pick">
      <label class="wide">${t("calc.match")}<select data-k="id">${groups}</select></label>
      <label>${t("calc.market")}<select data-k="market">${ms.map((k) => opt(k, name[k], k === sel.market)).join("")}</select></label>
      <label>${t("calc.pick")}<select data-k="side">${ss.map((s) => opt(s, sideName(s), s === sel.side)).join("")}</select></label>
      ${sel.market === "win" ? "" : `<label>${t("calc.line")}<select data-k="line">${list.map((v) => opt(v, lineText(v), v === sel.line)).join("")}</select></label>`}
      <p class="calc-now"><b>${pct(p)}</b> <span class="muted">${esc(t("calc.minLeg", dec(combine([p], evMin()).min)))}</span></p>
      <button type="button" data-add>${t(taken ? "calc.swap" : "calc.add")}</button>
      ${taken ? `<p class="wide muted small" style="margin:0">${t("calc.swapHelp")}</p>` : ""}
      ${sel.line != null && Number.isInteger(sel.line) ? `<p class="wide muted small" style="margin:0">${t("calc.push")}</p>` : ""}
    </div>`;
}

function slip(rows) {
  if (!rows.length) return `<p class="empty">${t("calc.empty")}</p>`;
  const r = combine(rows.map((x) => x.p), evMin());
  const n = rows.length;
  const house = rows.every((x) => x.house != null) ? rows.reduce((a, x) => a * x.house, 1) : null;
  const kpi = (label, big, sub) => `<div class="kpi"><div>${label}</div><div class="big">${big}</div><div class="cmp">${sub}</div></div>`;
  return `<ul class="calc-legs">${rows.map((x) => `<li>
      <div><b>${esc(x.text)}</b><br><span class="muted small">${esc(COMP_NAMES[x.code])} · ${esc(x.m.home)} – ${esc(x.m.away)} · ${
        esc(t("calc.minLeg", dec(combine([x.p], evMin()).min)))}</span></div>
      <span class="p">${pct(x.p)}</span>
      <button type="button" data-remove="${esc(x.leg.id)}" aria-label="${esc(t("calc.remove", x.text))}">×</button></li>`).join("")}</ul>
    <div class="kpis">
      ${kpi(t("calc.prob"), pct(r.p, r.p < 0.1 ? 1 : 0), t("calc.probAll", n))}
      ${kpi(t("calc.fair"), num(r.fair, 2), t("calc.fairSub"))}
      ${kpi(t("calc.min"), num(r.min, 2), t("calc.minSub", pct(evMin()), n))}
    </div>
    <div class="calc-odds">
      <label>${t("calc.odds")}<input type="text" inputmode="decimal" autocomplete="off" data-odds value="${esc(odds)}"></label>
      <div data-verdict aria-live="polite">${verdictHtml(r)}</div>
    </div>
    ${house != null ? `<p class="muted small prose">${t("calc.house", pct(house, house < 0.1 ? 1 : 0))}</p>` : ""}
    ${n > 1 ? `<p class="muted small prose">${t("calc.stress", Math.round(STRESS * 100), pct(r.stress, r.stress < 0.1 ? 1 : 0))}</p>` : ""}
    <p><button type="button" class="link" style="margin:0" data-clear>${t("calc.clear")}</button></p>`;
}

function verdictHtml(r) {
  if (!odds.trim()) return "";
  const o = Number(odds.trim().replace(",", "."));
  if (!(o > 1)) return `<p class="calc-verdict">${t("calc.oddsBad")}</p>`;
  const kind = verdict(r.p, r.min, o, minProb(), edgeMax());
  const gain = pct(r.p * o - 1, 1);
  const text = { bad: () => t("calc.bad", num(r.min, 2)), good: () => t("calc.good", gain),
    unlikely: () => t("calc.unlikely", gain, pct(minProb())), review: () => t("calc.review", pct(r.p), pct(1 / o)) }[kind]();
  return `<p class="calc-verdict ${kind}">${text}</p>`;
}

// Calibración de las líneas en el backtest (backtest_summary.json); sin ella (datos antiguos), no se enseña.
function reliability() {
  const s = state.summary;
  const cols = [[t("calc.relGoals"), s?.leagues?.ALL?.model?.lines_calibration],
    ...["NBA", "NFL"].filter((c) => SOURCES.includes(c)).flatMap((c) => {
      const b = s?.[c.toLowerCase()];
      return [[t("calc.relTotal", c), b?.points?.lines_calibration], [t("calc.relSpread", c), b?.spreads?.lines_calibration]];
    })].filter(([, rows]) => rows?.length);
  if (!cols.length) return "";
  const lows = [...new Set(cols.flatMap(([, rows]) => rows.map((r) => r.bin_low)))].sort((a, b) => a - b);
  const sep = LANG === "es" ? "-" : "–";
  return `<details class="cal"><summary>${t("calc.rel")}</summary>
    <p class="small prose">${t("calc.relText")}</p>
    <div class="table-scroll"><table><thead><tr><th>${t("calc.relSays")}</th>${cols.map(([h]) => `<th class="num">${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${lows.map((lo) => `<tr><td>${Math.round(lo * 100)}${sep}${pct(lo + 0.1)}</td>${cols.map(([, rows]) => {
      const r = rows.find((x) => x.bin_low === lo);
      return `<td class="num">${r ? `${pct(r.mean_pred)} → <b>${pct(r.freq)}</b><br><span class="muted small">${t("calc.relN", int(r.n))}</span>` : "–"}</td>`;
    }).join("")}</tr>`).join("")}</tbody></table></div></details>`;
}

export function renderCalc() {
  const el = document.getElementById("view-calc");
  const items = openMatches();
  const saved = load();
  const rows = saved.map((leg) => {
    const it = items.find((x) => x.id === leg.id);
    const p = it ? legProb(it.code, it.m, leg) : null;
    return p > 0 ? { leg, code: it.code, m: it.m, p, house: houseProb(it.code, it.m, leg), text: legText(it.code, it.m, leg) } : null;
  }).filter(Boolean);
  const dropped = saved.length - rows.length;
  const legs = rows.map((r) => r.leg);
  if (dropped) store(legs);
  el.innerHTML = `<h2>${t("calc.title")}</h2>
    <p class="nota small">${t("calc.intro")}</p>
    ${items.length ? picker(items, legs) : `<p class="empty">${t("calc.noMatches")}</p>`}
    <h3>${t("calc.slip")}</h3>
    ${dropped ? `<p class="nota small">${t("calc.dropped", dropped)}</p>` : ""}
    ${slip(rows)}
    ${reliability()}
    <p class="muted small prose">${t("calc.note")}</p>`;

  const repaint = (focus) => { renderCalc(); if (focus) el.querySelector(focus)?.focus(); };
  el.querySelectorAll("[data-k]").forEach((s) => s.addEventListener("change", () => {
    const k = s.dataset.k, v = k === "line" ? Number(s.value) : s.value;
    // Al cambiar de equipo en el hándicap se conserva la misma línea vista desde el otro lado.
    const line = k === "line" ? v : k === "side" && sel.market === "spread" && v !== sel.side ? -sel.line : sel.line;
    sel = { ...sel, [k]: v, line };
    repaint(`[data-k="${k}"]`);
  }));
  el.querySelector("[data-add]")?.addEventListener("click", () => {
    const i = legs.findIndex((l) => l.id === sel.id);
    store(i < 0 ? [...legs, sel] : legs.map((l, j) => (j === i ? sel : l)));
    odds = "";
    repaint("[data-add]");
  });
  el.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", () => {
    store(legs.filter((l) => l.id !== b.dataset.remove));
    odds = "";
    repaint("[data-k]");
  }));
  el.querySelector("[data-clear]")?.addEventListener("click", () => { store([]); odds = ""; repaint("[data-k]"); });
  el.querySelector("[data-odds]")?.addEventListener("input", (e) => {
    odds = e.target.value;
    el.querySelector("[data-verdict]").innerHTML = verdictHtml(combine(rows.map((x) => x.p), evMin()));
  });
}
