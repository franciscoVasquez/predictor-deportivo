// Cuándo vuelve cada competición (campo «next» de predictions_*.json): se enseña mientras no hay partidos
// publicados, para que un parón no parezca una web sin actualizar.
import { t, LOCALE } from "../i18n.js?v=24";
import { COMP_NAMES, SOURCES, esc, state } from "./util.js?v=24";

// null si hay partidos publicados, no se sabe la fecha o ya ha pasado (el JSON se ha quedado viejo).
function nextOf(code) {
  const d = state.data[code];
  const n = d?.next;
  if (!n || d.matches.length) return null;
  // Con la hora confirmada, el día es el de tu zona horaria; sin ella, el del calendario.
  const at = new Date(n.kickoff ?? `${n.date}T23:59:59`);
  if (at <= new Date()) return null;
  // Sin la coma de «sábado, 2 de enero»: va dentro de una frase
  const when = at.toLocaleDateString(LOCALE(), { weekday: "long", day: "numeric", month: "long" }).replace(",", "");
  return { at, isBreak: n.break, when: esc(when) };
}

/** Aviso de una liga sin partidos: cuándo vuelve o, si no se sabe, el texto ``fallback``. */
export function emptyLeague(code, fallback) {
  const n = nextOf(code);
  const text = n ? `${t(n.isBreak ? "next.break" : "next.match", esc(COMP_NAMES[code]), n.when)} ${t("next.soon")}` : t(fallback);
  return `<p class="empty">${text}</p>`;
}

/** Línea de «Hoy» con todas las ligas sin partidos publicados, por fecha de vuelta. */
export function nextNotice() {
  const items = SOURCES.map((code) => ({ code, n: nextOf(code) })).filter((x) => x.n).sort((a, b) => a.n.at - b.n.at);
  if (!items.length) return "";
  return `<div class="nota small next-notice">${t("next.title")}:
    <ul>${items.map(({ code, n }) => `<li>${t(n.isBreak ? "next.itemBreak" : "next.itemMatch", esc(COMP_NAMES[code]), n.when)}</li>`).join("")}</ul></div>`;
}
