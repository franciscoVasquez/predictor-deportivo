// Ficha de equipo (#team/<competición>/<equipo>): se abre desde cualquier nombre de equipo.
// Todo sale de teams_<liga>.json (y standings_<liga>.json): sin peticiones externas.
import { t, LOCALE } from "../i18n.js?v=25";
import { COMP_NAMES, esc, dec, dec1, formatDate, formatTipoff, isUS, loadTeams, pct, state } from "./util.js?v=25";
import { star } from "./favorites.js?v=25";
import { bar } from "./football.js?v=25";
import { bar2, injuryItem } from "./nba.js?v=25";
import { styleTag, styleText, teamStyle } from "./style.js?v=25";
import { prob } from "./standings.js?v=25";

export const teamHref = (code, team) => `#team/${code}/${encodeURIComponent(team)}`;
export const teamLink = (code, team, label = team) =>
  `<a class="team-link" href="${teamHref(code, team)}">${esc(label)}</a>`;

/** Ruta #team/SP1/Betis → ["SP1", "Betis"] (o null). */
export function parseTeamRoute(hash) {
  const m = /^team\/([A-Za-z0-9]+)\/(.+)$/.exec(hash);
  return m ? [m[1], decodeURIComponent(m[2])] : null;
}

/** Récord «10–5», o «10–5–1» si hay empates (NFL). */
export const recordText = (s) => [s.wins, s.losses, ...(s.ties ? [s.ties] : [])].join("–");

const pills = (list) => `<span class="pills">${(list || []).map((r) =>
  `<span class="pill r${r}">${t("form.letter")[r]}</span>`).join("")}</span>`;

export function strengthText(code, tm) {
  if (isUS(code)) return t("team.eloRank", Math.round(tm.elo), tm.rank_elo, code);
  return t("team.strength", dec(tm.attack), tm.rank_attack, dec(tm.defense), tm.rank_defense);
}

function kpis(code, tm, st) {
  const k = (label, big, small = "") => `<div class="kpi"><div class="muted small">${label}</div><div class="big">${big}</div><div class="cmp">${small}</div></div>`;
  const row = st?.table?.find((r) => r.team === tm.name);
  const out = [];
  if (isUS(code)) {
    out.push(k("Elo", Math.round(tm.elo), t("team.rankOf", tm.rank_elo)));
    out.push(k(t("st.record"), recordText(tm.stats), t("team.homeAway", tm.stats.home.join("–"), tm.stats.away.join("–"))));
    out.push(k(t("team.ppg"), dec1(tm.stats.points_for), t("team.oppg", dec1(tm.stats.points_against))));
    if (row) out.push(k(t("team.projected"), `${Math.round(row.exp_wins)}–${Math.round(row.exp_losses)}`, t("team.playoffs", prob(row.zones.playoffs))));
  } else {
    out.push(k(t("team.attack"), `×${dec(tm.attack)}`, t("team.rankOf", tm.rank_attack)));
    out.push(k(t("team.defense"), `×${dec(tm.defense)}`, t("team.rankOf", tm.rank_defense)));
    out.push(k(t("team.ppgFootball"), dec(tm.stats.points_per_game), t("team.played", tm.stats.played)));
    if (row) out.push(k(t("team.position"), `${row.position}.º`, t("team.expPoints", dec1(row.exp_points))));
  }
  return `<div class="kpis">${out.join("")}</div>`;
}

function statsTable(code, tm) {
  const s = tm.stats;
  const rows = isUS(code)
    ? [[t("team.ppg"), dec1(s.points_for)], [t("team.oppgShort"), dec1(s.points_against)],
       [t("team.last10"), s.last10.join("–")], [t("team.home"), s.home.join("–")], [t("team.away"), s.away.join("–")]]
    : [[t("team.gf"), dec(s.goals_for)], [t("team.ga"), dec(s.goals_against)],
       [t("team.shots"), `${dec1(s.shots)} <span class="muted">/ ${dec1(s.shots_against)}</span>`],
       [t("team.sot"), `${dec1(s.shots_on_target)} <span class="muted">/ ${dec1(s.shots_on_target_against)}</span>`],
       [t("team.corners"), `${dec1(s.corners)} <span class="muted">/ ${dec1(s.corners_against)}</span>`],
       [t("team.possession"), s.possession == null ? "–" : pct(s.possession / 100)]];
  return `<table class="form-avg narrow-t"><tbody>${rows.map(([a, b]) => `<tr><th>${a}</th><td class="num">${b}</td></tr>`).join("")}</tbody></table>`;
}

function recentTable(code, tm) {
  if (!tm.recent.length) return `<p class="empty">${t("team.noRecent")}</p>`;
  const nba = isUS(code);
  const body = tm.recent.map((m) => `<tr>
    <td class="muted small">${esc(formatDate(m.date))}</td>
    <td>${t("form.venue")[m.venue === "H" ? "H" : "A"]} ${teamLink(code, m.opponent)}</td>
    <td class="num"><span class="pill r${m.result}">${t("form.letter")[m.result]}</span>
      ${nba ? `${m.points_for}–${m.points_against}` : `${m.goals_for}–${m.goals_against}`}${m.provisional ? "*" : ""}</td>
    ${nba ? "" : `<td class="num">${m.possession == null ? "–" : `${dec1(m.possession)}`}</td>
    <td class="num">${m.shots == null ? "–" : `${m.shots}<span class="muted">/${m.shots_on_target ?? "–"}</span>`}</td>
    <td class="num">${m.corners ?? "–"}</td>`}</tr>`).join("");
  return `<div class="table-scroll"><table>
    <thead><tr><th>${t("th.date")}</th><th>${t("team.opponent")}</th><th class="num">${t("th.result")}</th>
      ${nba ? "" : `<th class="num">${t("team.possShort")}</th><th class="num">${t("team.shotsShort")}</th><th class="num">${t("team.cornersShort")}</th>`}</tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function upcomingBlock(code, tm) {
  if (!tm.upcoming.length) return `<p class="empty">${t(code === "NFL" ? "team.noUpcomingNFL" : "team.noUpcoming")}</p>`;
  return tm.upcoming.map((m) => {
    const when = m.tipoff ? formatTipoff(m.tipoff) : formatDate(m.date, m.time);
    const draw = isUS(code) ? bar2 : bar;
    return `<div class="up-row"><span class="muted small">${esc(when)}</span>
      <div class="t-teams">${teamLink(code, m.home)}<span class="vs">vs</span>${teamLink(code, m.away)}</div>
      <div class="prob-row"><span class="label">${t("model")}</span>${draw(m.model)}</div>
      ${m.bet365 ? `<div class="prob-row"><span class="label">Bet365*</span>${draw(m.bet365)}</div>` : ""}</div>`;
  }).join("");
}

/** Últimos enfrentamientos entre dos equipos (de ``matches`` del JSON), del más reciente al más antiguo. */
export function h2h(data, a, b, n = 8) {
  return data.matches.filter((m) => (m[1] === a && m[2] === b) || (m[1] === b && m[2] === a)).slice(-n).reverse();
}

export function h2hTable(code, data, a, b) {
  const rows = h2h(data, a, b);
  if (!rows.length) return `<p class="empty">${t("team.noH2h")}</p>`;
  let wa = 0, wb = 0, dr = 0;
  rows.forEach(([, h, , hg, ag]) => {
    const ga = h === a ? hg : ag, gb = h === a ? ag : hg;
    if (ga > gb) wa++; else if (gb > ga) wb++; else dr++;
  });
  const summary = isUS(code) ? t("team.h2hSummaryNBA", esc(a), wa, esc(b), wb) : t("team.h2hSummary", esc(a), wa, dr, esc(b), wb);
  return `<p class="small">${summary}</p><ul class="h2h">${rows.map(([d, h, aw, hg, ag]) =>
    `<li><span class="muted small">${esc(formatDate(d))}</span> ${esc(h)} <b>${hg}–${ag}</b> ${esc(aw)}</li>`).join("")}</ul>`;
}

function opponentPicker(code, data, team, selected) {
  const others = Object.keys(data.teams).filter((x) => x !== team).sort((x, y) => x.localeCompare(y, LOCALE()));
  return `<label class="small">${t("team.h2hWith")} <select data-h2h>${others.map((o) =>
    `<option${o === selected ? " selected" : ""}>${esc(o)}</option>`).join("")}</select></label>`;
}

/** Pinta la ficha en #view-team. */
export async function renderTeam(code, team) {
  const el = document.getElementById("view-team");
  const back = `<a class="back" href="#${code}">← ${esc(COMP_NAMES[code] ?? code)}</a>`;
  el.innerHTML = `${back}<h2>${esc(team)}</h2><p class="muted">${t("team.loading")}</p>`;
  const data = await loadTeams(code);
  const tm = data?.teams?.[team];
  if (!tm) {
    el.innerHTML = `${back}<h2>${esc(team)}</h2><p class="empty">${t(data ? "team.notFound" : "team.noData")}</p>`;
    return;
  }
  const st = state.standings?.[code];
  const style = teamStyle(code, team);
  const nextOpp = tm.upcoming[0] ? (tm.upcoming[0].home === team ? tm.upcoming[0].away : tm.upcoming[0].home) : null;
  const opp = nextOpp ?? Object.keys(data.teams).find((x) => x !== team);
  const injuries = tm.injuries == null ? "" : `<h3 class="sub-h">${t("team.injuries")}</h3>${tm.injuries.length
    ? `<ul class="inj-list">${tm.injuries.map((p) => injuryItem(p)).join("")}</ul>` : `<p class="muted">${t("team.noInjuries")}</p>`}`;
  el.innerHTML = `
    ${back}
    <h2 class="team-title">${star(code, team)} ${esc(team)} <span class="muted small">${pills(tm.form)}</span></h2>
    <p class="muted small">${strengthText(code, tm)}</p>
    ${style ? `<p>${t("style.title")}: ${styleTag(code, style)} <span class="muted small">${styleText(code, style)}</span></p>` : ""}
    ${kpis(code, tm, st)}
    <h3 class="sub-h">${t(isUS(code) ? "team.evoElo" : "team.evo")}</h3>
    <div class="chart-box chart-short"><canvas id="team-chart"></canvas></div>
    <div class="team-grid">
      <section><h3 class="sub-h">${t("team.season")}</h3>${statsTable(code, tm)}${injuries}</section>
      <section><h3 class="sub-h">${t("team.next")}</h3>${upcomingBlock(code, tm)}</section>
    </div>
    <h3 class="sub-h">${t("team.recent", tm.recent.length)}</h3>
    ${recentTable(code, tm)}
    <h3 class="sub-h">${t("team.h2h")}</h3>
    ${opponentPicker(code, data, team, opp)}
    <div data-h2h-out>${h2hTable(code, data, team, opp)}</div>
    <p class="muted small">${t(isUS(code) ? `team.note${code}` : "team.note")}</p>`;
  el.querySelector("[data-h2h]")?.addEventListener("change", (e) => {
    el.querySelector("[data-h2h-out]").innerHTML = h2hTable(code, data, team, e.target.value);
  });
  drawEvolution(code, data, team);
  if (state.lastTeam !== `${code}|${team}`) window.scrollTo(0, 0);
  state.lastTeam = `${code}|${team}`;
}

function drawEvolution(code, data, team) {
  const canvas = document.getElementById("team-chart");
  if (!canvas || typeof Chart === "undefined") {
    if (canvas) canvas.parentElement.innerHTML = `<p class="muted">${t("chart.missing")}</p>`;
    return;
  }
  const pts = data.evolution.filter((p) => p.teams[team] != null);
  const css = getComputedStyle(document.documentElement);
  const color = (v) => css.getPropertyValue(v).trim();
  const labels = pts.map((p) => formatDate(p.date));
  const datasets = isUS(code)
    ? [{ label: "Elo", data: pts.map((p) => p.teams[team]), borderColor: color("--home"), backgroundColor: color("--home") }]
    : [{ label: t("team.attack"), data: pts.map((p) => p.teams[team][0]), borderColor: color("--home"), backgroundColor: color("--home") },
       { label: t("team.defense"), data: pts.map((p) => p.teams[team][1]), borderColor: color("--away"), backgroundColor: color("--away") }];
  if (state.teamChart) state.teamChart.destroy();
  state.teamChart = new Chart(canvas, {
    type: "line", data: { labels, datasets },
    options: { maintainAspectRatio: false, locale: LOCALE(),
      plugins: { legend: { labels: { color: color("--text") } } },
      scales: { x: { ticks: { color: color("--muted") }, grid: { color: color("--border") } },
                y: { ticks: { color: color("--muted") }, grid: { color: color("--border") } } } },
  });
}

