// Punto de entrada (módulo ES, sin build). Cada pestaña se pinta en su módulo de js/; los textos están en
// i18n.js y los formatos en js/util.js. Al cambiar cualquier .js o styles.css, subir ?v=N en TODOS los
// import y en index.html a la vez.
import { t, LANG, LOCALE, applyStaticTexts, I18N, setLanguage } from "./i18n.js?v=13";
import { toggleFav } from "./js/favorites.js?v=13";
import { renderCompare } from "./js/compare.js?v=13";
import { parseTeamRoute, renderTeam } from "./js/team.js?v=13";
import { registerServiceWorker, renderOffline } from "./js/offline.js?v=13";
import { renderLeague } from "./js/football.js?v=13";
import { renderNBA } from "./js/nba.js?v=13";
import { renderPerf } from "./js/perf.js?v=13";
import { renderStatus } from "./js/status.js?v=13";
import { renderSummary, renderToday } from "./js/today.js?v=13";
import { DEFAULT_VIEW, LEAGUES, LEAGUE_SHORT, SOURCES, VIEWS, fetchJSON, savePref, state } from "./js/util.js?v=13";
import { renderVM } from "./js/vm.js?v=13";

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

function show(view) {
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
}

function route() { show(location.hash.slice(1) || DEFAULT_VIEW); }

// Pinta todo lo que depende del idioma: textos fijos, pestañas de datos y la vista activa.
function renderAll() {
  applyStaticTexts();
  Object.keys(LEAGUES).forEach(renderLeague);
  renderNBA();
  renderVM();
  renderSummary();
  renderStatus();
  renderOffline();
  const gen = Object.values(state.data)[0]?.generated_at;
  if (gen) {
    document.getElementById("updated").textContent =
      t("foot.updated", new Date(gen).toLocaleString(LOCALE(), { dateStyle: "long", timeStyle: "short" }));
  }
  route();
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
  window.addEventListener("hashchange", route);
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
  // Clasificaciones: opcionales (si aún no existen, las pestañas se pintan sin ellas)
  const [cals, ...standings] = await Promise.allSettled([fetchJSON("data/calendars.json"),
    ...SOURCES.map((c) => fetchJSON(`data/standings_${c}.json`))]);
  if (cals.status === "fulfilled") state.calendars = cals.value;
  state.standings = {};
  SOURCES.forEach((c, i) => { if (standings[i].status === "fulfilled") state.standings[c] = standings[i].value; });
  SOURCES.forEach((c, i) => {
    if (results[i].status === "fulfilled") state.data[c] = results[i].value;
    else console.error(results[i].reason);
  });
  const [sum, vmRes, stRes, liveRes] = results.slice(SOURCES.length);
  if (liveRes.status === "fulfilled") state.live = liveRes.value; else console.error(liveRes.reason);
  if (stRes.status === "fulfilled") state.status = stRes.value; else console.error(stRes.reason);
  if (sum.status === "fulfilled") state.summary = sum.value; else console.error(sum.reason);
  if (vmRes.status === "fulfilled") state.vm = vmRes.value; else console.error(vmRes.reason);

  renderAll();
  // La ventana "próximas N horas" se mueve con el reloj: se recalcula cada 5 minutos si la pestaña está a la vista.
  setInterval(() => {
    if (!document.getElementById("view-hoy").hidden) renderToday();
    renderStatus();
  }, 5 * 60e3);
}

init();
