// Búsqueda, orden y filtros de las listas de partidos (cada liga, NBA y Matriz de valor).
// Cada vista guarda su último filtro en localStorage. Al escribir en la búsqueda solo se repinta la lista,
// no la barra, para no perder el foco.
import { t } from "../i18n.js?v=16";
import { esc, readPref, savePref } from "./util.js?v=16";
import { hasFav } from "./favorites.js?v=16";

const DEFAULT = { q: "", sort: "date", value: false, injuries: false, today: false, fav: false };
const cache = {};

export function getFilter(view) {
  if (!cache[view]) {
    let saved = {};
    try { saved = JSON.parse(readPref(`filter.${view}`) || "{}"); } catch { /* filtro roto: por defecto */ }
    cache[view] = { ...DEFAULT, ...saved };
  }
  return cache[view];
}

function setFilter(view, patch) {
  cache[view] = { ...getFilter(view), ...patch };
  savePref(`filter.${view}`, JSON.stringify(cache[view]));
}

// Normaliza para buscar sin acentos ni mayúsculas ("atletico" encuentra "Atlético").
const norm = (s) => String(s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

const sameDay = (a, b) => a.toLocaleDateString("en-CA") === b.toLocaleDateString("en-CA");

/**
 * Filtra y ordena. ``acc`` dice cómo leer cada elemento:
 *   code(it), match(it) → {home, away}, at(it) → Date, value(it) → número o null (modelo − casa),
 *   over(it) → número o null, flagged(it) → bool, injured(it) → bool.
 * Los partidos de «Mis equipos» van siempre primero.
 */
export function applyFilter(view, items, acc, now = new Date()) {
  const f = getFilter(view);
  const q = norm(f.q.trim());
  let out = items.filter((it) => {
    const m = acc.match(it);
    if (q && !norm(`${m.home} ${m.away}`).includes(q)) return false;
    if (f.value && !acc.flagged(it)) return false;
    if (f.injuries && acc.injured && !acc.injured(it)) return false;
    if (f.today && !sameDay(acc.at(it), now)) return false;
    if (f.fav && !hasFav(acc.code(it), m)) return false;
    return true;
  });
  const key = { date: (it) => acc.at(it).getTime(), value: (it) => -(acc.value(it) ?? -Infinity),
    over: (it) => -(acc.over?.(it) ?? -Infinity) }[f.sort] ?? ((it) => acc.at(it).getTime());
  out = out.map((it, i) => ({ it, i, k: key(it), fav: hasFav(acc.code(it), acc.match(it)) ? 0 : 1 }))
    .sort((a, b) => a.fav - b.fav || a.k - b.k || a.i - b.i).map((x) => x.it);
  return out;
}

/** Quita los filtros de una vista (deja el orden); devuelve false si no había ninguno. */
export function clearFilter(view) {
  if (!isFiltered(view)) return false;
  setFilter(view, { ...DEFAULT, sort: getFilter(view).sort });
  return true;
}

/** Barra de búsqueda y filtros. ``opts``: {sorts: [[clave, texto]...], injuries: bool, valueLabel}. */
export function toolbar(view, opts) {
  const f = getFilter(view);
  const check = (key, label) => `<label class="chk"><input type="checkbox" data-f="${key}"${f[key] ? " checked" : ""}> ${label}</label>`;
  return `<div class="filters" data-filters="${esc(view)}" role="search">
    <input type="search" data-f="q" value="${esc(f.q)}" placeholder="${esc(t("filter.search"))}" aria-label="${esc(t("filter.search"))}">
    <label class="sort">${t("filter.sort")}
      <select data-f="sort">${opts.sorts.map(([k, l]) => `<option value="${k}"${f.sort === k ? " selected" : ""}>${l}</option>`).join("")}</select>
    </label>
    ${check("value", opts.valueLabel ?? t("filter.value"))}
    ${opts.injuries ? check("injuries", t("filter.injuries")) : ""}
    ${check("today", t("filter.today"))}
    ${check("fav", t("filter.fav"))}
    <span class="muted small" data-count></span>
  </div>`;
}

/** Engancha la barra: cada cambio guarda el filtro y llama a ``fill`` (que repinta solo la lista). */
export function bindToolbar(root, view, fill) {
  const bar = root.querySelector(`[data-filters="${view}"]`);
  if (!bar) return;
  bar.querySelectorAll("[data-f]").forEach((input) => {
    const ev = input.type === "search" ? "input" : "change";
    input.addEventListener(ev, () => {
      setFilter(view, { [input.dataset.f]: input.type === "checkbox" ? input.checked : input.value });
      fill();
    });
  });
  fill();
}

/** Texto «N de M partidos» junto a la barra. */
export function setCount(root, view, shown, total) {
  const el = root.querySelector(`[data-filters="${view}"] [data-count]`);
  if (el) el.textContent = shown === total ? "" : t("filter.count", shown, total);
}

export const isFiltered = (view) => {
  const f = getFilter(view);
  return Boolean(f.q.trim() || f.value || f.injuries || f.today || f.fav);
};
