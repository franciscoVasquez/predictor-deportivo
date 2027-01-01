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
VIEWS = ["hoy", *FOOTBALL, "NBA", "NFL", "vm", "calc", "compare", "perf"]
if json.loads((DOCS / "data" / "predictions_NFL.json").read_text(encoding="utf-8")).get("season_active") is False:
    VIEWS.remove("NFL")          # fuera de temporada la web no enseña la pestaña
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
OPTIONAL_DATA = ("/data/standings_", "/data/teams_", "/data/calendars.json", "/data/styles.json", "/data/leagues.json")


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
    page.wait_for_function("document.querySelector('#view-SP1')?.children.length > 0")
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


@pytest.mark.parametrize("active", [True, False])
def test_nfl_tab_only_in_season(browser, server, active):
    nfl = json.loads((DOCS / "data" / "predictions_NFL.json").read_text(encoding="utf-8"))
    nfl["season_active"] = active
    page, problems = open_page(browser, server)
    page.route("**/data/predictions_NFL.json", lambda r: r.fulfill(json=nfl))
    page.goto(f"{server}/index.html#NFL")
    page.reload()
    page.wait_for_function("document.querySelector('#view-NBA').children.length > 0")
    assert page.is_visible("#tab-NFL") is active
    assert page.is_visible("#view-NFL") is active
    assert page.is_visible("#view-hoy") is not active            # un enlace antiguo a #NFL lleva a Hoy
    page.click("[role=tab][data-view='compare']")
    assert ("NFL" in page.inner_text("[data-c='code']")) is active
    page.click("[role=tab][data-view='perf']")                   # el backtest sigue disponible
    page.wait_for_selector("[data-scope='NFL']")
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


def test_football_value_badge_shows_corrected_probability(browser, server):
    """La etiqueta de «valor» del fútbol enseña hit_prob, no la probabilidad del modelo."""
    model = {"home": 0.75, "draw": 0.15, "away": 0.10, "over25": 0.55, "xg_home": 2.1, "xg_away": 0.8, "top_score": "2-0"}
    match = {"date": "2027-01-10", "time": "15:00", "home": "Betis", "away": "Getafe", "model": model,
             "bet365": {"odds": {"home": 1.42, "draw": 4.5, "away": 8.0}, "fair_prob": {"home": 0.67, "draw": 0.21, "away": 0.12}},
             "value": {"home": 0.08, "draw": -0.06, "away": -0.02}, "flag": "home", "hit_prob": 0.678}
    data = json.loads((DOCS / "data" / "predictions_SP1.json").read_text(encoding="utf-8"))
    data["matches"] = [match]
    data["model_params"]["hit_weight"] = 0.1
    summary = json.loads((DOCS / "data" / "backtest_summary.json").read_text(encoding="utf-8"))
    summary["leagues"]["ALL"]["model"]["roi_value_bets"].update(avg_prob=0.7506, avg_hit_prob=0.6815, hit_rate=0.698)
    page, problems = open_page(browser, server)
    page.route("**/data/predictions_SP1.json", lambda r: r.fulfill(json=data))
    page.route("**/data/backtest_summary.json", lambda r: r.fulfill(json=summary))
    page.clock.set_fixed_time("2027-01-10T09:00:00Z")
    page.reload()
    page.wait_for_selector("#view-hoy .badge")
    assert "68" in page.inner_text("#view-hoy .badge") and "75" not in page.inner_text("#view-hoy .badge")
    page.click("[role=tab][data-view='SP1']")
    badge = page.locator("#view-SP1 .card .badge")
    assert "68" in badge.inner_text() and "75" in badge.get_attribute("title")
    if shot := os.environ.get("BADGE_SHOT"):
        page.screenshot(path=shot)
    page.click("[role=tab][data-view='perf']")
    page.wait_for_selector("#view-perf .kpis")
    text = " ".join(page.inner_text("#view-perf").split())   # sin espacios duros
    assert all(p in text for p in ("un 75 % de media", "acertó el 70 %", "habría dicho un 68 %"))
    assert problems == []
    page.context.close()


@pytest.mark.parametrize("b365, prices, kind, text", [
    (1.50, {"best": {"home": 1.52}}, "ok", "llega a la mínima"),
    (1.42, {"best": {"home": 1.50, "draw": 4.6, "away": 8.5}, "avg": {"home": 1.41}, "bwin": {"home": 1.43}}, "other", "mejor cuota del mercado es 1,50"),
    (1.42, {"best": {"home": 1.45}}, "low", "mejor cuota del mercado es 1,45"),
    (1.42, None, "low", "Bet365 paga 1,42."),                    # JSON anterior, sin otras casas
])
def test_value_pick_below_the_minimum_odds_is_highlighted(browser, server, b365, prices, kind, text):
    """Un pick con P = 0,678 necesita 1,48: se avisa en la tarjeta y en Hoy si Bet365 no llega."""
    match = {"date": "2027-01-10", "time": "15:00", "home": "Betis", "away": "Getafe",
             "model": {"home": 0.75, "draw": 0.15, "away": 0.10, "over25": 0.55, "xg_home": 2.1, "xg_away": 0.8, "top_score": "2-0"},
             "bet365": {"odds": {"home": b365, "draw": 4.5, "away": 8.0}, "fair_prob": {"home": 0.67, "draw": 0.21, "away": 0.12}},
             "value": {"home": 0.08, "draw": -0.06, "away": -0.02}, "flag": "home", "hit_prob": 0.678}
    if prices:
        match["prices"] = prices
    data = json.loads((DOCS / "data" / "predictions_SP1.json").read_text(encoding="utf-8"))
    data["matches"] = [match]
    page, problems = open_page(browser, server, width=390)
    page.route("**/data/predictions_SP1.json", lambda r: r.fulfill(json=data))
    page.clock.set_fixed_time("2027-01-10T09:00:00Z")
    page.reload()
    page.wait_for_selector("#view-hoy .badge")
    assert page.locator("#view-hoy .tag-low").count() == (0 if kind == "ok" else 1)
    page.click("[role=tab][data-view='SP1']")
    assert text in " ".join(page.inner_text(f"#view-SP1 .price-{kind}").split())
    assert page.locator("#view-SP1 .card .tag-low").count() == (0 if kind == "ok" else 1)
    assert page.locator("#view-SP1 .prices tbody tr").count() == (len(prices) + 1 if prices else 0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert problems == []
    page.context.close()


@pytest.mark.parametrize("best, kind, text", [
    (1.30, "ok", "la cuota mínima es 1,25. La que más paga de la lista es William Hill, a 1,30"),
    (1.24, "low", "ninguna casa llega a la mínima"),
    (None, "low", "la que más paga es Pinnacle, a 1,20"),        # JSON anterior, sin otras casas
])
def test_nba_pick_compares_houses(browser, server, best, kind, text):
    """P = 0,80 necesita 1,25. El hándicap solo se compara con la misma línea."""
    data = json.loads((DOCS / "data" / "predictions_NBA.json").read_text(encoding="utf-8"))
    vm = json.loads((DOCS / "data" / "value_matrix.json").read_text(encoding="utf-8"))
    sides = {"home": "Utah Jazz", "away": "Boston Celtics"}
    match = {"date": "2027-01-10", "tipoff": "2027-01-11T00:00:00Z", **sides, "postseason": False,
             "model": {"home": 0.2, "away": 0.8, "spread": -11.0, "spread_sd": 14.0, "elo_home": 1400, "elo_away": 1700, "b2b_home": False, "b2b_away": False},
             "points": None, "pinnacle": {"odds": {"home": 4.5, "away": 1.20}, "fair_prob": {"home": 0.21, "away": 0.79}},
             "pinnacle_spread": {"line": 8.5, "odds": {"home": 1.95, "away": 1.90}, "fair_prob": {"home": 0.49, "away": 0.51}},
             "value": {"home": -0.01, "away": 0.01}, "flag": "away"}
    if best:
        match["houses"] = [
            {"name": "William Hill", "win": {"home": 4.2, "away": best}, "spread": {"line": 8.5, "home": 1.87, "away": 1.95}},
            {"name": "Betsson", "win": {"home": 4.0, "away": 1.19}, "spread": {"line": 7.5, "home": 1.80, "away": 2.05}}]
    data["matches"] = [match]
    vm["nba"]["moneyline"], vm["nba"]["totals"] = [], []
    vm["nba"]["spreads"] = [{"date": match["date"], **sides, "market": "spread", "line": 8.5, "pick": "away",
                             "status": "VALOR", "projection": {"spread": -11.0, "sd": 14.0}, "odds": {"home": 1.95, "away": 1.90},
                             "margin": 0.04, "p_model": {"home": 0.34, "away": 0.66}, "p_fair": {"home": 0.49, "away": 0.51},
                             "ev": {"home": -0.34, "away": 0.25}, "edge": 0.15, "stake": 0.02}]
    page, problems = open_page(browser, server, width=390)
    page.route("**/data/predictions_NBA.json", lambda r: r.fulfill(json=data))
    page.route("**/data/value_matrix.json", lambda r: r.fulfill(json=vm))
    page.clock.set_fixed_time("2027-01-10T20:00:00Z")
    page.reload()
    page.wait_for_selector("#view-hoy .badge")
    assert page.locator("#view-hoy .tag-low").count() == (1 if kind == "low" else 0)
    page.click("[role=tab][data-view='NBA']")
    notes = " ".join(page.inner_text("#view-NBA .prices").split())
    assert text in notes
    # Betsson paga 2,05, pero por otra línea: la mejor a −8,5 es la de William Hill (o la de Pinnacle si está sola)
    assert f"Celtics -8,5: la cuota mínima es 1,52. La que más paga de la lista es {'William Hill, a 1,95' if best else 'Pinnacle, a 1,90'}" in notes
    assert page.locator("#view-NBA .prices table").count() == (2 if best else 0)
    if best:
        assert page.locator("#view-NBA .prices small").all_inner_texts() == ["+7,5", "-7,5"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert problems == []
    page.context.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_details_link_highlights_the_match(browser, server, width):
    """«Detalle» en Hoy lleva a la tarjeta del partido, resaltada si la matriz de valor lo marca."""
    nba = json.loads((DOCS / "data" / "predictions_NBA.json").read_text(encoding="utf-8"))
    vm = json.loads((DOCS / "data" / "value_matrix.json").read_text(encoding="utf-8"))
    if len(nba["matches"]) < 2:
        pytest.skip("sin partidos NBA en docs/data")
    # El último partido, marcado como VALOR solo en la matriz (sin flag propio), y un filtro guardado que lo esconde
    m = nba["matches"][-1]
    m["flag"] = None
    vm["nba"]["moneyline"] = [{
        "date": m["date"], "tipoff": m.get("tipoff"), "home": m["home"], "away": m["away"], "market": "moneyline",
        "projection": {"spread": 1.5, "b2b_home": False, "b2b_away": False, "injury_home": 0, "injury_away": 0},
        "pick": "away", "status": "VALOR", "odds": {"home": 1.68, "away": 2.31}, "margin": 0.028,
        "p_model": {"home": 0.55, "away": 0.45}, "p_fair": {"home": 0.58, "away": 0.42},
        "ev": {"home": -0.08, "away": 0.04}, "edge": 0.03, "stake": 0.008, "why": ""}]
    page, problems = open_page(browser, server, width=width)
    page.route("**/data/predictions_NBA.json", lambda r: r.fulfill(json=nba))
    page.route("**/data/value_matrix.json", lambda r: r.fulfill(json=vm))
    # Reloj del navegador justo antes del partido: el test no depende del día en que se ejecuta
    page.clock.set_fixed_time(f"{m['date']}T12:00:00Z")
    page.evaluate("localStorage.setItem('filter.NBA', JSON.stringify({ q: 'zzz' }))")
    page.reload()
    page.wait_for_selector("#view-hoy .t-controls")
    page.click("#view-hoy [data-only='1']")
    page.locator("#view-hoy .t-row", has=page.locator(".comp-NBA")).locator(".t-more").click()
    card = page.locator("#view-NBA .card.target")
    card.wait_for()
    assert card.get_attribute("data-match") == f"{m['date']}/{m['home']}"
    assert "flagged" in card.get_attribute("class")
    assert card.locator(".status").count() == 1
    assert 0 <= card.bounding_box()["y"] < 900
    # Al volver a la pestaña sin partido, deja de estar señalado
    page.click("[role=tab][data-view='NBA']")
    card.wait_for(state="detached")
    assert problems == []
    page.context.close()


@pytest.mark.parametrize("lang,texts", [
    ("es", ("está de parón: vuelve el sábado 2 de enero", "próximo partido el viernes 1 de enero", "vuelve el sábado 2 de enero")),
    ("en", ("is on a break: back on Saturday 2 January", "next match on Friday 1 January", "is back on Saturday 2 January"))])
def test_break_notice_says_when_the_league_is_back(browser, server, lang, texts):
    page, problems = open_page(browser, server, lang)
    nexts = {"SP1": {"date": "2027-01-02", "kickoff": "2027-01-02T13:00:00Z", "break": True},
             "E0": {"date": "2027-01-01", "kickoff": None, "break": False}}
    for code, info in nexts.items():
        data = json.loads((DOCS / "data" / f"predictions_{code}.json").read_text(encoding="utf-8"))
        data.update(matches=[], next=info)
        page.route(f"**/data/predictions_{code}.json", functools.partial(lambda body, r: r.fulfill(json=body), data))
    vm = json.loads((DOCS / "data" / "value_matrix.json").read_text(encoding="utf-8"))
    vm["leagues"]["SP1"]["goals"] = []
    page.route("**/data/value_matrix.json", lambda r: r.fulfill(json=vm))
    page.clock.set_fixed_time("2026-12-31T12:00:00Z")
    page.reload()
    page.wait_for_selector("#view-hoy .next-notice")
    assert texts[2] in page.text_content("#view-hoy .next-notice")
    assert texts[0] in page.text_content("#view-SP1 .empty")
    assert texts[1] in page.text_content("#view-E0 .empty")
    assert texts[0] in page.text_content("#view-vm")
    # Pasada la fecha sin datos nuevos, no se promete una vuelta que ya ha sido
    page.clock.set_fixed_time("2027-01-05T12:00:00Z")
    page.reload()
    page.wait_for_selector("#view-hoy .t-controls")
    assert "2 de enero" not in page.text_content("#view-SP1 .empty")
    assert "January" not in page.text_content("#view-SP1 .empty")
    assert problems == []
    page.context.close()


def test_parlay_calculator(browser, server):
    """Combinada de fútbol y NBA: probabilidades de cada línea, una por partido, cuota mínima y veredicto."""
    from predictor.models.nba_points import p_over
    fb = json.loads((DOCS / "data" / "predictions_SP1.json").read_text(encoding="utf-8"))
    nba = json.loads((DOCS / "data" / "predictions_NBA.json").read_text(encoding="utf-8"))
    fb["matches"] = [{"date": "2026-12-20", "time": "20:00", "home": "Betis", "away": "Sevilla",
                      "model": {"home": 0.5, "draw": 0.3, "away": 0.2, "over15": 0.8, "over25": 0.6, "over35": 0.35,
                                "xg_home": 1.7, "xg_away": 1.1, "top_score": "1-0"},
                      "bet365": None, "value": None, "flag": None}]
    nba["matches"] = [{"date": "2026-12-20", "tipoff": "2026-12-21T01:00:00Z", "home": "Boston Celtics",
                       "away": "LA Clippers", "postseason": False,
                       "model": {"home": 0.66, "away": 0.34, "spread": 5.2, "spread_sd": 14.4, "elo_home": 1600,
                                 "elo_away": 1500, "b2b_home": False, "b2b_away": False},
                       "points": {"home": 115.6, "away": 110.4, "total": 226.0, "sd": 18.0, "line": None, "over": None},
                       "pinnacle": None, "value": None, "flag": None}]
    page, problems = open_page(browser, server, width=390)
    page.clock.set_fixed_time("2026-12-20T12:00:00Z")
    page.route("**/data/predictions_SP1.json", lambda r: r.fulfill(json=fb))
    page.route("**/data/predictions_NBA.json", lambda r: r.fulfill(json=nba))
    page.goto(f"{server}/index.html#calc")
    page.reload()
    page.wait_for_selector("#view-calc [data-add]")
    pick = lambda k, v: page.select_option(f"#view-calc [data-k='{k}']", v)  # noqa: E731
    legs = page.locator(".calc-legs li")
    pick("id", "SP1/2026-12-20/Betis")
    pick("market", "total")
    pick("line", "1.5")
    page.click("[data-add]")
    assert "80 %" in legs.first.inner_text()
    # Otra del mismo partido sustituye a la anterior: están relacionadas
    pick("side", "under")
    pick("line", "3.5")
    page.click("[data-add]")
    assert legs.count() == 1 and "65 %" in legs.first.inner_text()
    pick("id", "NBA/2026-12-20/Boston Celtics")
    pick("market", "spread")
    pick("side", "away")
    pick("line", "15.5")
    page.click("[data-add]")
    p = float(p_over(-5.2, 14.4, -15.5))
    assert legs.count() == 2 and f"{p * 100:.0f} %" in legs.nth(1).inner_text()
    total = 0.65 * p
    big = page.locator("#view-calc .kpi .big").all_inner_texts()
    assert big[0] == f"{total * 100:.0f} %" and big[1] == f"{1 / total:.2f}".replace(".", ",")
    # Con buena cuota pero menos del 65 % no se da por buena; con mala cuota, no compensa
    page.fill("[data-odds]", "2,30")
    assert page.locator(".calc-verdict.unlikely").count() == 1
    page.fill("[data-odds]", "4")
    assert page.locator(".calc-verdict.review").count() == 1
    page.fill("[data-odds]", "1.5")
    assert page.locator(".calc-verdict.bad").count() == 1
    # Las mismas cuentas que en Python, también en la cola y con línea entera; ganar nunca es más fácil que cubrir +
    js = page.evaluate("""async () => { const v = document.querySelector('script[src^="app.js"]').src.split('?')[1];
      const c = await import(`${location.origin}/js/calc.js?${v}`);
      const m = { model: { home: 0.66, away: 0.34, spread: 5.2, spread_sd: 14.4 } };
      return [c.pOver(226, 18, 221.5), c.pOver(226, 18, 230), c.pOver(5.2, 14.4, 40.5), c.verdict(0.7, 1.5, 1.6, 0.65, 0.12),
        c.legProb("NBA", m, { market: "spread", side: "home", line: 0.5 }),
        ["home", "draw", "away"].map((side) => c.legProb("SP1", { flag: "home", hit_prob: 0.68,
          model: { home: 0.75, draw: 0.15, away: 0.10 } }, { market: "win", side }))]; }""")
    assert js[:3] == pytest.approx([float(p_over(226, 18, 221.5)), float(p_over(226, 18, 230)),
                                    float(p_over(5.2, 14.4, 40.5))], abs=1e-5)
    assert js[3] == "good" and js[4] >= 0.66
    # Marcado como valor en fútbol: la probabilidad corregida de la tarjeta, y los tres resultados suman 1
    assert js[5] == pytest.approx([0.68, 0.192, 0.128])
    # Se guarda al recargar y se quita sola cuando empieza el partido
    page.reload()
    page.wait_for_selector(".calc-legs")
    assert legs.count() == 2
    page.clock.set_fixed_time("2026-12-20T22:00:00Z")
    page.reload()
    page.wait_for_selector(".calc-legs")
    assert legs.count() == 1
    assert problems == []
    page.context.close()
