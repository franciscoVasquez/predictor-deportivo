// Comparador rápido de dos equipos de la misma competición (pestaña «Comparar»). Datos de teams_<liga>.json.
import { t, LOCALE } from "../i18n.js?v=21";
import { COMP_NAMES, SOURCES, dec, dec1, esc, isUS, loadTeams, readPref, savePref, state } from "./util.js?v=21";
import { bar } from "./football.js?v=21";
import { bar2 } from "./nba.js?v=21";
import { h2hTable, recordText, teamLink } from "./team.js?v=21";
import { styleTag, teamStyle } from "./style.js?v=21";
import { prob } from "./standings.js?v=21";

function getSel() {
  try { return JSON.parse(readPref("compare") || "{}"); } catch { return {}; }
}

const pills = (list) => `<span class="pills">${(list || []).map((r) =>
  `<span class="pill r${r}">${t("form.letter")[r]}</span>`).join("")}</span>`;

// Filas: [etiqueta, valor de A, valor de B, mejor = "high" | "low" | null]
function rows(code, a, b, st) {
  const ra = st?.table?.find((r) => r.team === a.name), rb = st?.table?.find((r) => r.team === b.name);
  const s = (tm, k) => tm.stats[k];
  if (isUS(code)) {
    return [
      ["Elo", Math.round(a.elo), Math.round(b.elo), "high"],
      [t("st.record"), recordText(a.stats), recordText(b.stats), null,
        a.stats.wins / Math.max(1, a.stats.played), b.stats.wins / Math.max(1, b.stats.played)],
      [t("team.ppg"), s(a, "points_for"), s(b, "points_for"), "high"],
      [t("team.oppgShort"), s(a, "points_against"), s(b, "points_against"), "low"],
      [t("team.last10"), a.stats.last10.join("–"), b.stats.last10.join("–"), null, a.stats.last10[0], b.stats.last10[0]],
      ...(!st ? [] : [[t("team.projected"), ra ? `${Math.round(ra.exp_wins)}–${Math.round(ra.exp_losses)}` : "–",
        rb ? `${Math.round(rb.exp_wins)}–${Math.round(rb.exp_losses)}` : "–", null, ra?.exp_wins, rb?.exp_wins],
      [t("st.zone.playoffs"), prob(ra?.zones.playoffs), prob(rb?.zones.playoffs), null, ra?.zones.playoffs, rb?.zones.playoffs]]),
    ];
  }
  return [
    [t("team.attack"), a.attack, b.attack, "high"],
    [t("team.defense"), a.defense, b.defense, "low"],
    [t("team.gf"), s(a, "goals_for"), s(b, "goals_for"), "high"],
    [t("team.ga"), s(a, "goals_against"), s(b, "goals_against"), "low"],
    [t("team.shotsFor"), s(a, "shots"), s(b, "shots"), "high"],
    [t("team.shotsAgainst"), s(a, "shots_against"), s(b, "shots_against"), "low"],
    [t("team.sot"), s(a, "shots_on_target"), s(b, "shots_on_target"), "high"],
    [t("team.corners"), s(a, "corners"), s(b, "corners"), "high"],
    [t("team.possession"), s(a, "possession"), s(b, "possession"), "high"],
    [t("team.ppgFootball"), s(a, "points_per_game"), s(b, "points_per_game"), "high"],
    [t("team.position"), ra?.position ?? "–", rb?.position ?? "–", "low"],
    [t("st.exp"), ra?.exp_points, rb?.exp_points, "high"],
  ];
}

function fmt(v) {
  if (v == null) return "–";
  if (typeof v !== "number") return v;
  return Number.isInteger(v) ? String(v) : dec(v);
}

function table(code, a, b, st) {
  const body = rows(code, a, b, st).map(([label, va, vb, better, na = va, nb = vb]) => {
    let ca = "", cb = "";
    if (typeof na === "number" && typeof nb === "number" && na !== nb) {
      const aBetter = better === "low" ? na < nb : na > nb;
      [ca, cb] = aBetter ? ["best", ""] : ["", "best"];
    }
    return `<tr><td class="num ${ca}">${fmt(va)}</td><th>${label}</th><td class="num ${cb}">${fmt(vb)}</td></tr>`;
  }).join("");
  const sa = teamStyle(code, a.name), sb = teamStyle(code, b.name);
  const styleRow = sa && sb ? `<tr><td class="num">${styleTag(code, sa)}</td><th>${t("style.title")}</th><td class="num">${styleTag(code, sb)}</td></tr>` : "";
  return `<table class="compare-t"><thead><tr><th class="num">${teamLink(code, a.name)}</th><th></th><th class="num">${teamLink(code, b.name)}</th></tr></thead>
    <tbody><tr><td class="num">${pills(a.form)}</td><th>${t("st.form")}</th><td class="num">${pills(b.form)}</td></tr>${styleRow}${body}</tbody></table>`;
}

function probs(code, data, a, b) {
  const one = (h, aw) => {
    const p = data.pairs[`${h}|${aw}`];
    if (!p) return "";
    const nba = isUS(code);
    const model = nba ? { home: p[0], away: p[1] } : { home: p[0], draw: p[1], away: p[2] };
    const extra = nba ? t("compare.spread", dec1(Math.abs(p[2])), esc(p[2] >= 0 ? h : aw))
      : t("compare.xg", dec(p[3]), dec(p[4]));
    return `<div class="up-row"><div class="t-teams">${esc(h)}<span class="vs">vs</span>${esc(aw)}</div>
      <div class="prob-row"><span class="label">${t("model")}</span>${nba ? bar2(model) : bar(model)}</div>
      <p class="muted small">${extra}</p></div>`;
  };
  return `<div class="team-grid"><section>${one(a, b)}</section><section>${one(b, a)}</section></div>`;
}

export async function renderCompare() {
  const el = document.getElementById("view-compare");
  const sel = getSel();
  const code = SOURCES.includes(sel.code) ? sel.code : SOURCES[0];
  const head = `<h2>${t("compare.title")}</h2>
    <div class="filters compare-pick">
      <label class="sort">${t("compare.comp")} <select data-c="code">${SOURCES.map((c) =>
        `<option value="${c}"${c === code ? " selected" : ""}>${esc(COMP_NAMES[c])}</option>`).join("")}</select></label>
      <span data-c-teams></span>
    </div>`;
  el.innerHTML = `${head}<div data-c-out><p class="muted">${t("team.loading")}</p></div>`;
  el.querySelector('[data-c="code"]').addEventListener("change", (e) => {
    savePref("compare", JSON.stringify({ code: e.target.value }));
    renderCompare();
  });
  const data = await loadTeams(code);
  const out = el.querySelector("[data-c-out]");
  if (!data) { out.innerHTML = `<p class="empty">${t("team.noData")}</p>`; return; }
  const names = Object.keys(data.teams).sort((x, y) => x.localeCompare(y, LOCALE()));
  const a = names.includes(sel.a) && sel.code === code ? sel.a : names[0];
  const b = names.includes(sel.b) && sel.code === code && sel.b !== a ? sel.b : names.find((n) => n !== a);
  const pick = (k, v) => `<select data-c="${k}" aria-label="${esc(t("compare.team"))}">${names.map((n) =>
    `<option${n === v ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
  el.querySelector("[data-c-teams]").innerHTML = `${pick("a", a)} <span class="vs">vs</span> ${pick("b", b)}`;
  el.querySelectorAll('[data-c="a"], [data-c="b"]').forEach((s) => s.addEventListener("change", () => {
    savePref("compare", JSON.stringify({ code, a: el.querySelector('[data-c="a"]').value, b: el.querySelector('[data-c="b"]').value }));
    renderCompare();
  }));
  const st = state.standings?.[code];
  out.innerHTML = a === b ? `<p class="empty">${t("compare.same")}</p>` : `
    ${table(code, data.teams[a], data.teams[b], st)}
    <h3 class="sub-h">${t("compare.ifPlayed")}</h3>
    ${probs(code, data, a, b)}
    <h3 class="sub-h">${t("team.h2h")}</h3>
    ${h2hTable(code, data, a, b)}
    <p class="muted small">${t(isUS(code) ? "compare.noteNBA" : "compare.note")}</p>`;
}
