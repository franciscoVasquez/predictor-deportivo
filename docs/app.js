// Punto de entrada (módulo ES, sin build). Cada pestaña se pinta en su módulo de js/; los textos están en
// i18n.js y los formatos en js/util.js. Al cambiar cualquier .js o styles.css, subir ?v=N en TODOS los
// import y en index.html a la vez.
import { t, LANG, LOCALE, applyStaticTexts, I18N, setLanguage } from "./i18n.js?v=24";
import { clearFilter } from "./js/filters.js?v=24";
import { toggleFav } from "./js/favorites.js?v=24";
import { renderCalc } from "./js/calc.js?v=24";
import { renderCompare } from "./js/compare.js?v=24";
import { parseTeamRoute, renderTeam } from "./js/team.js?v=24";
import { registerServiceWorker, renderOffline } from "./js/offline.js?v=24";
import { renderLeague } from "./js/football.js?v=24";
import { renderNBA } from "./js/nba.js?v=24";
import { renderNFL } from "./js/nfl.js?v=24";
import { renderPerf } from "./js/perf.js?v=24";
import { renderStatus } from "./js/status.js?v=24";
import { renderSummary, renderToday } from "./js/today.js?v=24";
import { DEFAULT_VIEW, LEAGUES, LEAGUE_SHORT, SOURCES, VIEWS, fetchJSON, savePref, state } from "./js/util.js?v=24";
import { renderVM } from "./js/vm.js?v=24";

// ------------------------------------------------------------------ navegación e idioma

// Una pestaña y una sección por liga de fútbol de config.yaml, antes de la NBA.
function buildLeagueTabs() {
  const nbaTab = document.getElementById("tab-NBA");
  const nbaView = document.getElementById("view-NBA");
  for (const code of Object.keys(LEAGUES)) {
    const b = document.createElement("button");
    Object.assign(b, { id: `tab-${code}`, textContent: LEAGUE_SHORT[code] });
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", `view-${code}`);
    b.setAttribute("aria-selected", "false");
    b.dataset.view = code;
    nbaTab.before(b);
    const sec = document.createElement("section");
    Object.assign(sec, { id: `view-${code}`, className: "view", hidden: true });
    sec.setAttribute("role", "tabpanel");
    sec.setAttribute("aria-labelledby", `tab-${code}`);
    nbaView.before(sec);
  }
}

function hideCompetition(code) {
  document.getElementById(`tab-${code}`).hidden = true;
  for (const list of [SOURCES, VIEWS]) if (list.includes(code)) list.splice(list.indexOf(code), 1);
  delete state.data[code];
  delete state.standings[code];
}

// Ruta a un partido: #NBA/2026-12-22/Golden%20State%20Warriors → ["NBA", "2026-12-22/Golden State Warriors"]
function parseMatchRoute(hash) {
  const m = /^([A-Za-z0-9]+)\/(\d{4}-\d{2}-\d{2})\/(.+)$/.exec(hash);
  return m && SOURCES.includes(m[1]) ? [m[1], `${m[2]}/${decodeURIComponent(m[3])}`] : null;
}

// Marca la tarjeta del partido y, si ``scroll``, baja hasta ella. Si un filtro guardado la esconde, se quita.
function markMatch(code, key, scroll) {
  const find = () => [...document.querySelectorAll(`#view-${code} [data-match]`)].find((c) => c.dataset.match === key);
  document.querySelectorAll(".card.target").forEach((c) => c.classList.remove("target"));
  let card = find();
  if (!card && scroll && clearFilter(code)) {
    if (code === "NBA") renderNBA(); else if (code === "NFL") renderNFL(); else renderLeague(code);
    card = find();
  }
  if (!card) return;
  card.classList.add("target");
  if (scroll) card.scrollIntoView({ block: "start" });
}

function show(view, scroll) {
  const match = parseMatchRoute(view);
  if (match) view = match[0];
  // Ficha de equipo: #team/<competición>/<equipo> (sin pestaña propia; queda marcada la de su liga)
  const team = parseTeamRoute(view);
  const tab = team ? team[0] : view;
  if (!team && !VIEWS.includes(view)) view = DEFAULT_VIEW;
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.view === (team ? tab : view))));
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== (team ? "view-team" : `view-${view}`); });
  if (team) renderTeam(...team);
  if (view === "perf") renderPerf();
  if (view === "hoy") renderToday();
  if (view === "compare") renderCompare();
  if (view === "calc") renderCalc();
  if (match) markMatch(...match, scroll);
  else document.querySelectorAll(".card.target").forEach((c) => c.classList.remove("target"));
}

function route(scroll = true) { show(location.hash.slice(1) || DEFAULT_VIEW, scroll); }

// Pinta todo lo que depende del idioma: textos fijos, pestañas de datos y la vista activa.
function renderAll(scroll = false) {
  applyStaticTexts();
  Object.keys(LEAGUES).forEach(renderLeague);
  renderNBA();
  if (SOURCES.includes("NFL")) renderNFL();
  renderVM();
  renderSummary();
  renderStatus();
  renderOffline();
  const gen = Object.values(state.data)[0]?.generated_at;
  if (gen) {
    document.getElementById("updated").textContent =
      t("foot.updated", new Date(gen).toLocaleString(LOCALE(), { dateStyle: "long", timeStyle: "short" }));
  }
  route(scroll);
}

function setLang(lang) {
  if (!I18N[lang] || lang === LANG) return;
  setLanguage(lang);
  savePref("lang", lang);
  renderAll();
}

async function init() {
  registerServiceWorker();
  buildLeagueTabs();
  applyStaticTexts();
  document.querySelectorAll("[role=tab][data-view]").forEach((b) =>
    b.addEventListener("click", () => { location.hash = b.dataset.view; }));
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
  window.addEventListener("hashchange", () => route());
  // Estrellas de «Mis equipos» (en tarjetas, «Hoy» y fichas): un solo listener para toda la página.
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fav]");
    if (!b) return;
    e.preventDefault();
    toggleFav(b.dataset.fav, b.dataset.team);
    renderAll();
  });

  const results = await Promise.allSettled([
    ...SOURCES.map((c) => fetchJSON(`data/predictions_${c}.json`)),
    fetchJSON("data/backtest_summary.json"),
    fetchJSON("data/value_matrix.json"),
    fetchJSON("data/status.json"),
    fetchJSON("data/live_tracking.json"),
  ]);
  // Clasificaciones y estilo de los equipos: opcionales (si aún no existen, las pestañas se pintan sin ellas)
  const [cals, styles, ...standings] = await Promise.allSettled([fetchJSON("data/calendars.json"),
    fetchJSON("data/styles.json"),
    ...SOURCES.map((c) => fetchJSON(`data/standings_${c}.json`))]);
  if (cals.status === "fulfilled") state.calendars = cals.value;
  if (styles.status === "fulfilled") state.styles = styles.value;
  state.standings = {};
  SOURCES.forEach((c, i) => { if (standings[i].status === "fulfilled") state.standings[c] = standings[i].value; });
  SOURCES.forEach((c, i) => {
    if (results[i].status === "fulfilled") state.data[c] = results[i].value;
    else console.error(results[i].reason);
  });
  const [sum, vmRes, stRes, liveRes] = results.slice(SOURCES.length);
  // Fuera de temporada (tras la Super Bowl) la NFL no se enseña; vuelve sola con la siguiente. Su backtest
  // sigue en Rendimiento.
  if (state.data.NFL?.season_active === false) hideCompetition("NFL");
  if (liveRes.status === "fulfilled") state.live = liveRes.value; else console.error(liveRes.reason);
  if (stRes.status === "fulfilled") state.status = stRes.value; else console.error(stRes.reason);
  if (sum.status === "fulfilled") state.summary = sum.value; else console.error(sum.reason);
  if (vmRes.status === "fulfilled") state.vm = vmRes.value; else console.error(vmRes.reason);

  renderAll(true);
  // La ventana "próximas N horas" se mueve con el reloj: se recalcula cada 5 minutos si la pestaña está a la vista.
  setInterval(() => {
    if (!document.getElementById("view-hoy").hidden) renderToday();
    renderStatus();
  }, 5 * 60e3);
}

init();
