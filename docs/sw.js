// Service worker: la web se puede instalar en el móvil y abre sin conexión con los últimos datos.
// - Estáticos (llevan ?v=N): primero la caché. Al subir N (ver CLAUDE.md) cambia el nombre de la caché
//   y se descargan de nuevo; las cachés viejas se borran al activarse.
// - index.html y data/*.json: primero la red; sin red, la última copia guardada, marcada con la cabecera
//   X-SW-Cache para que la web avise de «datos de hace X horas».
// Se registra como sw.js?v=N desde app.js: N sale de su propia URL.
const VERSION = new URL(self.location.href).searchParams.get("v") || "0";
const STATIC = `static-v${VERSION}`;
const DATA = "data";
const MODULES = ["util", "football", "nba", "nfl", "vm", "perf", "today", "status", "favorites", "filters", "team",
  "compare", "calendar", "standings", "style", "next", "offline", "calc", "prices"];
const PRECACHE = ["./", "index.html", "manifest.webmanifest", "img/favicon.svg", "img/logo-mark.svg",
  "img/icon-192.png", "img/icon-512.png",
  ...["styles.css", "app.js", "i18n.js", ...MODULES.map((m) => `js/${m}.js`)].map((f) => `${f}?v=${VERSION}`)];

self.addEventListener("install", (event) => {
  // Uno a uno: si falta un fichero opcional no se pierde el resto.
  event.waitUntil(caches.open(STATIC).then((c) => Promise.all(PRECACHE.map((u) => c.add(u).catch(() => null))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== STATIC && k !== DATA).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function networkFirst(request) {
  const cache = await caches.open(DATA);
  try {
    const res = await fetch(request);
    if (res.ok) cache.put(request, res.clone());
    return res;
  } catch (err) {
    const hit = await cache.match(request, { ignoreSearch: true }) || await caches.match(request, { ignoreSearch: true });
    if (!hit) throw err;
    const headers = new Headers(hit.headers);
    headers.set("X-SW-Cache", "1");
    return new Response(await hit.blob(), { status: hit.status, statusText: hit.statusText, headers });
  }
}

async function cacheFirst(request) {
  const hit = await caches.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  // También Chart.js y las fuentes (otros dominios: respuesta opaca, status 0)
  if (res.ok || res.type === "opaque") (await caches.open(STATIC)).put(request, res.clone());
  return res;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  const sameOrigin = url.origin === self.location.origin;
  if (req.mode === "navigate" || (sameOrigin && (url.pathname.includes("/data/") || url.pathname.endsWith(".ics")))) {
    event.respondWith(networkFirst(req));
  } else {
    event.respondWith(cacheFirst(req));
  }
});
