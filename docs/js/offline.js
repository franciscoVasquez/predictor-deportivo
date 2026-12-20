// PWA: registro del service worker (sw.js) y aviso cuando los datos vienen de la caché (sin conexión).
import { t } from "../i18n.js?v=12";
import { esc, state } from "./util.js?v=12";
import { timeAgo } from "./status.js?v=12";

export function registerServiceWorker() {
  if (!("serviceWorker" in navigator) || location.protocol === "file:") return;
  // La versión (?v=N) es la de este módulo: así el service worker cambia de caché al subir N.
  const v = new URL(import.meta.url).searchParams.get("v") || "0";
  navigator.serviceWorker.register(`sw.js?v=${v}`).catch((err) => console.warn("Service worker:", err));
}

export function renderOffline() {
  const el = document.getElementById("offline");
  if (!el) return;
  const gen = Object.values(state.data).map((d) => d?.generated_at).filter(Boolean).sort()[0];
  el.hidden = !state.fromCache;
  if (state.fromCache) el.innerHTML = t("offline.banner", gen ? esc(timeAgo(gen)) : null);
}
