"""Test de humo de la web: abre docs/ con los JSON de docs/data en un Chromium sin cabeza y
comprueba que cada pestaña se pinta sin errores de JavaScript ni de consola.

Necesita ``playwright`` (pip install -e ".[web]" y ``playwright install chromium``); si no está, se
omite. Chromium se puede indicar con la variable PW_CHROMIUM. Las peticiones a otros dominios
(fuentes, Chart.js del CDN) no salen: Chart.js se sustituye por un stub para que el test no
dependa de la red.
"""

from __future__ import annotations

import functools
import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

# WEB_DOCS: probar otra copia de docs/ (p. ej. con JSON generados en local)
DOCS = Path(os.environ.get("WEB_DOCS") or Path(__file__).resolve().parents[1] / "docs")
# Las pestañas de fútbol salen de data/leagues.json (lo escribe el pipeline); sin él, las de siempre.
_LEAGUES = DOCS / "data" / "leagues.json"
FOOTBALL = ([lg["code"] for lg in json.loads(_LEAGUES.read_text(encoding="utf-8"))["football"]]
            if _LEAGUES.is_file() else ["SP1", "E0", "D1"])
VIEWS = ["hoy", *FOOTBALL, "NBA", "vm", "compare", "perf"]
CHART_STUB = ("window.Chart = class { constructor(ctx, cfg) { this.cfg = cfg; } destroy() {} update() {} };"
              "window.Chart.defaults = { font: {}, plugins: {} };")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401 - sin ruido en la salida de pytest
        pass


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(DOCS)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        kw = {"executable_path": os.environ["PW_CHROMIUM"]} if os.environ.get("PW_CHROMIUM") else {}
        try:
            b = p.chromium.launch(**kw)
        except Exception as exc:  # noqa: BLE001 - sin navegador instalado: se omite
            pytest.skip(f"Chromium no disponible: {exc}")
        yield b
        b.close()


# Ficheros que pueden no existir aún (los crea la próxima actualización): su 404 no es un error de la web.
OPTIONAL_DATA = ("/data/standings_", "/data/teams_", "/data/calendars.json", "/data/leagues.json")


def expected_noise(msg) -> bool:
    url = (msg.location or {}).get("url", "")
    return "blocked by Playwright" in msg.text or any(p in url for p in OPTIONAL_DATA)


def open_page(browser, server, lang="es", width=1280):
    ctx = browser.new_context(viewport={"width": width, "height": 900}, locale="es-ES",
                              service_workers="block")
    page = ctx.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    page.on("console", lambda m: problems.append(f"console.{m.type}: {m.text}")
            if m.type in ("error", "warning") and not expected_noise(m) else None)

    def route(r):
        url = r.request.url
        if url.startswith(server):
            return r.continue_()
        if "chart.js" in url or "chart.umd" in url:
            return r.fulfill(status=200, content_type="application/javascript", body=CHART_STUB)
        return r.fulfill(status=204, body="")
    page.route("**/*", route)
    page.add_init_script(f"try {{ localStorage.setItem('lang', '{lang}'); }} catch (e) {{}}")
    page.goto(f"{server}/index.html")
    page.wait_for_function("document.querySelector('#view-hoy').children.length > 0")
    return page, problems


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_tab_renders_without_errors(browser, server, lang):
    page, problems = open_page(browser, server, lang)
    for view in VIEWS:
        page.click(f"[role=tab][data-view='{view}']")
        page.wait_for_function(f"!document.getElementById('view-{view}').hidden")
        html = page.inner_html(f"#view-{view}")
        assert len(html) > 200, f"la pestaña {view} está vacía"
    # Ficha de equipo desde un nombre (sin teams_<liga>.json aún, dice que se generará)
    page.click("[role=tab][data-view='SP1']")
    page.click("#view-SP1 .team-link")
    page.wait_for_function("!document.getElementById('view-team').hidden")
    page.wait_for_function("!document.getElementById('view-team').textContent.includes('…')")
    assert page.inner_text("#view-team h2")
    # Estrella de favorito: persiste al recargar
    page.click("[role=tab][data-view='SP1']")
    team = page.get_attribute("#view-SP1 [data-fav]", "data-team")
    page.click("#view-SP1 [data-fav]")
    page.reload()
    page.wait_for_function("document.querySelector('#view-SP1').children.length > 0")
    assert page.get_attribute(f"#view-SP1 [data-fav][data-team='{team}']", "aria-pressed") == "true"
    # Cambio de idioma en caliente
    page.click("[data-lang='en']" if lang == "es" else "[data-lang='es']")
    page.wait_for_timeout(100)
    assert problems == []
    page.context.close()


def test_mobile_width_renders(browser, server):
    page, problems = open_page(browser, server, width=390)
    page.click("[role=tab][data-view='SP1']")
    assert page.inner_html("#view-SP1")
    assert problems == []
    page.context.close()


def test_offline_shows_last_data_with_notice(browser, server):
    """PWA: tras una visita, sin conexión se abre con los datos guardados y avisa de que son de la caché."""
    ctx = browser.new_context(viewport={"width": 390, "height": 800})
    page = ctx.new_page()
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(server)
               else r.fulfill(status=200, content_type="application/javascript", body=CHART_STUB)
               if "chart" in r.request.url else r.fulfill(status=204, body=""))
    page.goto(f"{server}/index.html")
    page.evaluate("async () => { await navigator.serviceWorker.ready; }")
    page.reload()          # ya controlada por el service worker: los JSON pasan por él y se guardan
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    page.wait_for_function("document.querySelector('#view-hoy').children.length > 0")
    assert page.is_hidden("#offline")
    ctx.set_offline(True)
    page.reload()
    page.wait_for_function("document.querySelector('#view-hoy').children.length > 0")
    assert page.is_visible("#offline")
    page.click("[role=tab][data-view='NBA']")
    assert "card" in page.inner_html("#view-NBA")
    ctx.close()
