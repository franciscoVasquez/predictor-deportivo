import { t, LANG, LOCALE } from "../i18n.js?v=27";

// Constantes, estado compartido de la web y formatos según el idioma (los textos están en i18n.js).

// Ligas de fútbol activas, en el orden de config.yaml (docs/data/leagues.json, lo escribe el pipeline).
// Sin ese fichero, las de siempre. Al añadir una liga en config.yaml no hay que tocar la web.
const FALLBACK_LEAGUES = [{ code: "SP1", name: "LaLiga", short: "LaLiga" },
  { code: "E0", name: "Premier League", short: "Premier" }, { code: "D1", name: "Bundesliga", short: "Bundesliga" }];
const LEAGUE_LIST = (await fetch("data/leagues.json", { cache: "no-cache" })
  .then((r) => (r.ok ? r.json() : null)).then((d) => d?.football).catch(() => null)) ?? FALLBACK_LEAGUES;
export const LEAGUES = Object.fromEntries(LEAGUE_LIST.map((l) => [l.code, l.name]));
// Nombre corto (pestañas y etiquetas de «Hoy»)
export const LEAGUE_SHORT = Object.fromEntries(LEAGUE_LIST.map((l) => [l.code, l.short || l.name]));
export const SOURCES = [...Object.keys(LEAGUES), "NBA", "NFL"];
export const COMP_NAMES = { ...LEAGUES, NBA: "NBA", NFL: "NFL" };
// NBA y NFL: dos resultados, puntos en vez de goles y Elo (el resto son ligas de fútbol).
export const isUS = (code) => code === "NBA" || code === "NFL";
export const VIEWS = ["hoy", ...SOURCES, "vm", "calc", "compare", "perf"];
export const DEFAULT_VIEW = "hoy";
export const OUTCOME_LABEL = { home: "1", draw: "X", away: "2" };
export const sideText = (k) => t(`side.${k}`);

export const state = { data: {}, summary: null, vm: null, status: null, live: null, perfScope: "ALL", chart: null, liveChart: null,
  todayHours: Number(readPref("todayHours")) || 48, todayOnlyHighlights: readPref("todayOnlyHighlights") === "1" };

// localStorage puede no existir o estar bloqueado (modo privado): las preferencias son opcionales.
export function readPref(key) { try { return localStorage.getItem(key); } catch { return null; } }
export function savePref(key, value) { try { localStorage.setItem(key, value); } catch { /* sin persistencia */ } }

// ------------------------------------------------------------------ utilidades (formatos según el idioma)

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Separador decimal: coma en español, punto en inglés. "%" con espacio en español ("45 %") y pegado en inglés.
export const decSep = (s) => (LANG === "es" ? String(s).replace(".", ",") : String(s));
export const PCT = () => (LANG === "es" ? " %" : "%");
export const pct = (p, digits = 0) => (p == null ? "–" : `${decSep((p * 100).toFixed(digits))}${PCT()}`);
export const pp = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${decSep((v * 100).toFixed(1))} pp`);
export const num = (v, d = 4) => (v == null ? "–" : decSep(v.toFixed(d)));
export const dec = (v, d = 2) => num(v, d);
export const dec1 = (v) => (v == null ? "–" : decSep(v.toFixed(1)).replace(/[.,]0$/, ""));
export const seasonLabel = (s) => (typeof s === "number" ? `${s}/${String(s + 1).slice(2)}` : `20${s.slice(0, 2)}/${s.slice(2)}`);
export const signed = (v, d = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${decSep(Math.abs(v).toFixed(d))}`);
export const int = (n) => n.toLocaleString(LOCALE());
// Cuota redondeada hacia arriba al céntimo: la que hay que pedir para no quedarse corto.
export const ceil2 = (v) => Math.ceil(v * 100 - 1e-6) / 100;
export const LINE25 = () => dec(2.5, 1);
export const joinAnd = (list) => list.join(` ${t("and")} `);

export function formatTipoff(iso) {
  const d = new Date(iso);
  return d.toLocaleString(LOCALE(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function formatDate(iso, time) {
  const d = new Date(`${iso}T00:00:00`);
  const txt = d.toLocaleDateString(LOCALE(), { weekday: "short", day: "numeric", month: "short" });
  return time ? `${txt} · ${time}` : txt;
}

export const longDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(LOCALE(), { day: "numeric", month: "long", year: "numeric" });

export async function fetchJSON(path) {
  const res = await fetch(path, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  // Sin conexión, el service worker (sw.js) devuelve la última copia y lo marca con esta cabecera.
  if (res.headers.get("X-SW-Cache")) state.fromCache = true;
  return res.json();
}

// Fichas de equipo (teams_<liga>.json, ~200 KB): se cargan solo al abrir una ficha o el comparador.
export function loadTeams(code) {
  state.teams ??= {};
  state.teams[code] ??= fetchJSON(`data/teams_${code}.json`).catch(() => {
    // Sin fichas aún (se generan en la próxima actualización): la vista lo dice.
    delete state.teams[code];
    return null;
  });
  return state.teams[code];
}
