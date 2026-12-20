// Calendarios .ics suscribibles (docs/calendar/, índice en data/calendars.json): enlaces en «Hoy» y en
// cada liga, más uno por cada equipo de «Mis equipos».
import { t } from "../i18n.js?v=13";
import { COMP_NAMES, esc, state } from "./util.js?v=13";
import { isFav } from "./favorites.js?v=13";

const absolute = (file) => new URL(`calendar/${file}`, location.href).href;
const webcal = (url) => url.replace(/^https?:/, "webcal:");
const google = (url) => `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal(url))}`;

function links(label, file) {
  const url = absolute(file);
  return `<li><b>${esc(label)}</b>
    <a href="${esc(webcal(url))}">${t("cal.subscribe")}</a> ·
    <a href="${esc(google(url))}" rel="noopener" target="_blank">Google Calendar</a> ·
    <button type="button" class="link" data-copy="${esc(url)}">${t("cal.copy")}</button></li>`;
}

/** Bloque plegable con los calendarios de ``scope`` (código de competición o "all") y de los favoritos. */
export function calendarBlock(scope) {
  const idx = state.calendars;
  if (!idx) return "";
  const main = idx.calendars.find((c) => c.key === scope);
  const favTeams = Object.entries(idx.teams || {})
    .filter(([code]) => scope === "all" || code === scope)
    .flatMap(([code, list]) => list.filter((x) => isFav(code, x.team)).map((x) => ({ ...x, code })));
  if (!main && !favTeams.length) return "";
  const items = [
    main ? links(scope === "all" ? t("cal.all") : COMP_NAMES[scope] ?? scope, main.file) : "",
    ...favTeams.map((x) => links(`★ ${x.team}`, x.file)),
  ].join("");
  return `<details class="cal"><summary>${t("cal.title")}</summary>
    <ul class="cal-list">${items}</ul>
    <p class="muted small">${t("cal.help")}</p></details>`;
}

// Botón «copiar URL» (un listener para toda la página).
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-copy]");
  if (!b) return;
  navigator.clipboard?.writeText(b.dataset.copy).then(() => { b.textContent = t("cal.copied"); }, () => {});
});
