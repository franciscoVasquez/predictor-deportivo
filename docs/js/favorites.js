// «Mis equipos»: favoritos guardados en el navegador (localStorage, sin cuentas). La clave lleva la
// competición (SP1|Betis), así un nombre repetido en dos ligas no se mezcla.
import { t } from "../i18n.js?v=13";
import { esc, readPref, savePref } from "./util.js?v=13";

const KEY = "favorites";

function load() {
  try { return new Set(JSON.parse(readPref(KEY) || "[]")); } catch { return new Set(); }
}

let favs = load();

export const favKey = (code, team) => `${code}|${team}`;
export const isFav = (code, team) => favs.has(favKey(code, team));
export const hasFav = (code, m) => isFav(code, m.home) || isFav(code, m.away);
export const favCount = () => favs.size;

export function toggleFav(code, team) {
  const k = favKey(code, team);
  if (favs.has(k)) favs.delete(k); else favs.add(k);
  savePref(KEY, JSON.stringify([...favs]));
}

// Estrella junto al nombre del equipo. El clic lo recoge app.js (un solo listener para toda la página).
export function star(code, team) {
  const on = isFav(code, team);
  const label = t(on ? "fav.remove" : "fav.add", team);
  return `<button type="button" class="fav${on ? " on" : ""}" data-fav="${esc(code)}" data-team="${esc(team)}"
    aria-pressed="${on}" title="${esc(label)}" aria-label="${esc(label)}">${on ? "★" : "☆"}</button>`;
}

// Favoritos primero (sin cambiar el orden dentro de cada grupo).
export function favFirst(items, code, match) {
  const fav = items.filter((it) => hasFav(code(it), match(it)));
  return fav.length ? [...fav, ...items.filter((it) => !hasFav(code(it), match(it)))] : items;
}
