"""Punto de entrada: descarga → entrena → predice → backtest → exporta JSON para la web.

Fútbol (football-data.co.uk), NBA (balldontlie + Pinnacle vía The Odds API) y NFL (nflverse, sin clave). La NBA
necesita las claves BALLDONTLIE_API_KEY y ODDS_API_KEY; si faltan o falla su fuente,
se omite con un aviso y se conserva su último JSON, sin romper el fútbol.

Uso: python scripts/run_pipeline.py [--today AAAA-MM-DD] [--skip-backtest] [--no-refresh] [--skip-nba] [--skip-nfl]
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

import pandas as pd

from predictor.backtest import BacktestSettings, evaluate, walk_forward
from predictor.config import load_config
from predictor.data import nba as nba_data
from predictor.data import nfl as nfl_data
from predictor.data import nfl_snaps
from predictor.data import espn_form, espn_injuries, espn_players, fpl_injuries, nba_boxscores, odds_api
from predictor.data.football_data import (FootballDataError, FootballDataSettings, cached_fixtures,
                                          load_fixtures, load_history)
from predictor.export import iso, league_payload, leagues_payload, write_json
from predictor.schema import SchemaError
from predictor.data.quienpita import (RefereeDataError, RefereeSource, attach_referees, fetch_designations,
                                      read_log, update_log)
from predictor.referees import RefereeSettings, corner_multipliers, fixture_referees, has_referees, projections
from predictor.forecast import ModelSettings, add_market, fit_current, predict_fixtures
from predictor.env import MissingApiKeyError, require_key
from predictor.models.elo import EloModel
from predictor.models.nba_points import PointsModel
from predictor.models.nba_win import WinModel
from predictor.nba_backtest import evaluate_clv, evaluate_nba, evaluate_points, evaluate_spreads
from predictor.nba_forecast import SpreadSettings, nba_payload, odds_since, predict_nba
from predictor import nfl_forecast as nfl
from predictor.nfl_standings import nfl_standings_payload
from predictor import nba_injuries as nba_inj
from predictor import football_injuries as fb_inj
from predictor import live_tracking as live
from predictor import style
from predictor import value_matrix as vm
from predictor.provisional import drop_finished, lag_days, provisional_results
from predictor.next_match import keep_previous, next_from_games, next_info
from predictor.source_status import StatusSettings, StatusTracker
from predictor.timing import PhaseTimer
from predictor.standings import StandingsSettings, football_standings_payload, nba_standings_payload
from predictor.calendar import build_calendars
from predictor.teams import TeamSettings, attach_injuries, football_teams_payload, nba_teams_payload

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("pipeline")
TIMER = PhaseTimer()
POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="descarga")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--today", type=date.fromisoformat, default=None,
                    help="fecha de referencia (por defecto, hoy en UTC)")
    ap.add_argument("--skip-backtest", action="store_true",
                    help="no recalcular el backtest (conserva backtest_summary.json)")
    ap.add_argument("--no-refresh", action="store_true",
                    help="usar la caché también para la temporada actual")
    ap.add_argument("--skip-nba", action="store_true", help="no actualizar la NBA")
    ap.add_argument("--skip-nfl", action="store_true", help="no actualizar la NFL")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    now = datetime.now(timezone.utc)
    status = StatusTracker()
    try:
        return run(args, cfg, now, status)
    except SchemaError as exc:
        # Un JSON roto no se publica: la Action falla con el fichero y el campo.
        log.error("%s", exc)
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::error title=Esquema JSON::{exc}", flush=True)
        return 1
    finally:
        POOL.shutdown(wait=True, cancel_futures=True)
        TIMER.report()
        # Siempre, también si el fútbol falla o hay una excepción: la Action lo lee para avisar.
        write_status(cfg, status, now)


def write_status(cfg: dict[str, Any], status: StatusTracker, now: datetime) -> None:
    path = ROOT / cfg["output"]["dir"] / "status.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    write_json(path, status.payload(StatusSettings.from_config(cfg), previous, now))
    log.info("Estado de las fuentes exportado")


def run(args: argparse.Namespace, cfg: dict[str, Any], now: datetime, status: StatusTracker) -> int:
    today = args.today or now.date()
    ref = pd.Timestamp(today)

    fd = FootballDataSettings.from_config(cfg, root=ROOT)
    ms = ModelSettings.from_config(cfg)
    b = cfg["backtest"]
    fv = cfg["odds"]["football_value"]
    # Regla de «valor» del fútbol: umbral y, opcionalmente, solo el favorito de la casa
    vrule = {"value_threshold": float(fv["threshold"]),
             "market_favorite_only": bool(fv["market_favorite_only"]),
             "min_prob": float(cfg["odds"]["min_prob"]), "hit_weight": float(fv["hit_weight"])}
    margin = cfg["odds"]["margin_method"]
    out_dir = ROOT / cfg["output"]["dir"]
    # Solo depende de config.yaml: la web saca de aquí las pestañas de las ligas.
    write_json(out_dir / "leagues.json", leagues_payload(cfg["football"]))
    n_recent = int(cfg["output"]["recent_matches"])
    model_info = settings_info(ms, vrule, margin)

    # La descarga de la NBA (la más lenta) va en paralelo con todo el fútbol.
    nba_games = None if args.skip_nba else POOL.submit(download_nba_games, cfg, not args.no_refresh)
    try:
        with TIMER.phase("fútbol · descarga football-data"):
            histories = {lg: load_history(fd, lg, refresh_current=not args.no_refresh) for lg in fd.leagues}
            all_results = pd.concat(histories.values(), ignore_index=True)
            fixtures = load_fixtures(fd, all_results, today)
    except FootballDataError as exc:
        log.error("Fallo en la fuente de datos: %s", exc)
        status.fail("football_data", exc)
        return 1
    status.ok("football_data", upcoming=len(fixtures))
    all_fixtures = cached_fixtures(fd)
    lag_limit = int(cfg["status"]["results_lag_days"])
    log.info("Partidos pendientes: %d", len(fixtures))

    summary: dict[str, Any] = {"generated_at": iso(now), "model": model_info,
                               "seasons": list(b["seasons"]), "leagues": {}}
    all_bt = []
    upcoming_by_league: dict[str, pd.DataFrame] = {}
    provisional_by_league: dict[str, pd.DataFrame] = {}
    injury_perf: dict[str, dict[str, Any]] = {}
    corner_refs: dict[str, dict[tuple[str, str, str], float]] = {}
    for league, name in fd.leagues_named.items():
        hist = histories[league]
        fx = fixtures[fixtures.league == league]
        lms = ModelSettings.from_config(cfg, league)   # con los parámetros propios de la liga, si tiene
        bt = BacktestSettings(seasons=tuple(b["seasons"]), window_days=lms.window_days,
                              refit_days=b["refit_days"], min_train_matches=b["min_train_matches"],
                              xi=lms.xi)
        lg_info = settings_info(lms, vrule, margin)
        with TIMER.phase("fútbol · modelo actual"):
            model = fit_current(hist, fx, lms, ref)
        log.info("%s: modelo ajustado (local=%.3f%s)", league, model.home_adv,
                 f", rho={model.rho:.3f}" if hasattr(model, "rho") else "")
        upcoming = predict_fixtures(model, fx, **vrule, margin_method=margin)
        with TIMER.phase("fútbol · bajas"):
            fpl = load_football_injuries(cfg, league, hist, status)
        impacts, adj_info = None, None
        if fpl.stats is not None:
            upcoming, impacts, adj_info = adjust_football_injuries(cfg, league, model, upcoming, fpl.stats,
                                                                   hist, vrule, margin, now)
        if adj_info is not None or fpl.source is not None:
            ev = football_injury_eval(cfg, league, hist, margin)
            if ev is not None:
                injury_perf[league] = ev
        upcoming_by_league[league] = upcoming

        recent = pd.DataFrame()
        if not args.skip_backtest:
            with TIMER.phase("fútbol · backtest"):
                preds = walk_forward(hist, lms.build, bt)
            all_bt.append(preds)
            summary["leagues"][league] = league_summary(name, preds, vrule, margin, b)
            if lg_info != model_info:
                summary["leagues"][league]["model_params"] = lg_info
            current = preds[preds.season == preds.season.max()]
            recent = add_market(current.tail(n_recent), **vrule,
                                margin_method=margin).iloc[::-1]

        with TIMER.phase("fútbol · forma ESPN"):
            form, form_source, form_df = load_football_form(cfg, league, hist, today, status)
        prov = provisional(league, model, hist, all_fixtures, form_df, vrule, margin, today,
                           lag_limit, status)
        provisional_by_league[league] = prov
        if len(prov):
            recent = pd.concat([prov, recent], ignore_index=True) if len(recent) else prov
            upcoming = drop_finished(upcoming, prov)
            upcoming_by_league[league] = upcoming
        with TIMER.phase("fútbol · árbitros"):
            refs, corner_refs[league] = load_referees(cfg, league, hist, upcoming, ref)
        payload = league_payload(league, name, lg_info, upcoming, recent, now, fpl.by_team, fpl.source,
                                 form, form_source, impacts=impacts, injury_adjustment=adj_info,
                                 referees=refs, referees_source=cfg["football"]["referees"].get("sources", {}).get(league),
                                 referees_corners=bool(corner_refs[league]))
        path = out_dir / f"predictions_{league}.json"
        with TIMER.phase("fútbol · próxima jornada"):
            payload["next"] = football_next(cfg, league, now, read_previous(path))
        write_json(path, payload)
        log.info("%s: %d próximos partidos exportados", league, len(upcoming))
        with TIMER.phase("fútbol · fichas y clasificación"):
            run_football_extras(cfg, league, name, hist, prov, model, fx, lms, payload, form_df, fpl.by_team,
                                ref, now, out_dir)

    summary_path = out_dir / "backtest_summary.json"
    previous = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    if all_bt:
        summary["leagues"]["ALL"] = league_summary("Total", pd.concat(all_bt, ignore_index=True),
                                                   vrule, margin, b)
    else:
        # Sin backtest de fútbol se conserva el anterior y solo se actualiza la NBA.
        summary = previous or summary

    nba = None
    if not args.skip_nba:
        with TIMER.phase("NBA · cuotas, bajas, modelo y backtest"):
            nba = run_nba(cfg, now, out_dir, status, refresh=not args.no_refresh, games_future=nba_games)
    nba_summary = nba.summary if nba is not None else None
    nfl_run = None
    if not args.skip_nfl:
        with TIMER.phase("NFL · descarga, modelo y backtest"):
            nfl_run = optional_step("NFL", "NFL", run_nfl, cfg, now, out_dir, status, refresh=not args.no_refresh)
    with TIMER.phase("estilo de los equipos"):
        optional_step("Estilo de los equipos", "Estilo", run_styles, cfg, histories, ref, now, out_dir, status,
                      refresh=not args.no_refresh, with_history=not args.skip_backtest, with_nba=not args.skip_nba)
    with TIMER.phase("matriz de valor"):
        run_value_matrix(cfg, fd, histories, upcoming_by_league, all_bt, summary, now, out_dir, nba, corner_refs)
    with TIMER.phase("seguimiento en vivo"):
        run_live_tracking(cfg, fd, histories, provisional_by_league, nba, now, out_dir, nfl_run)
    with TIMER.phase("calendarios .ics"):
        teams = {lg: sorted(set(h[h.season == h.season.max()].home)) for lg, h in histories.items()}
        if nba is not None:
            cur = nba.games[nba.games.season == nba.games.season.max()]
            teams["NBA"] = sorted(set(cur.home) | set(cur.away))
        teams["NFL"] = sorted(set(cfg["nfl"]["teams"].values()))
        optional_step("Calendarios", "Calendario", run_calendars, cfg, {**fd.leagues_named, "NBA": "NBA", "NFL": "NFL"},
                      teams, now, out_dir)

    if nba_summary is not None:
        summary["nba"] = nba_summary
    elif "nba" in previous:
        summary["nba"] = previous["nba"]
    if nfl_run is not None:
        summary["nfl"] = nfl_run.summary
    elif "nfl" in previous:
        summary["nfl"] = previous["nfl"]
    for league, ev in injury_perf.items():
        if league in summary.get("leagues", {}):
            summary["leagues"][league]["injuries"] = ev
    if all_bt or nba_summary is not None or nfl_run is not None or injury_perf:
        write_json(summary_path, summary)
        log.info("Resumen de rendimiento exportado")
    return 0


def optional_step(what: str, title: str, fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Ejecuta una parte opcional: si falla, aviso y se conserva su JSON anterior (salvo un JSON que no
    cumple el esquema, que sí para la Action)."""
    try:
        return fn(*args, **kwargs)
    except SchemaError:
        raise
    except Exception as exc:  # noqa: BLE001 - una parte opcional rota no debe tumbar el resto
        warn(f"{what}: fallo ({exc}); se conserva el JSON anterior", title)
        return None


def run_styles(cfg: dict[str, Any], histories: dict[str, pd.DataFrame], today: pd.Timestamp, now: datetime,
               out_dir: Path, status: StatusTracker, *, refresh: bool, with_history: bool, with_nba: bool) -> None:
    """styles.json: estilo ofensivo o defensivo de cada equipo (informativo, no cambia los pronósticos)."""
    settings = {s: style.StyleSettings.from_config(cfg, s) for s in ("football", "nba")}
    path = out_dir / "styles.json"
    fs, ns = settings["football"], settings["nba"]
    teams = {lg: style.team_styles(h, today, fs) for lg, h in histories.items()}
    history: dict[str, Any] = {}
    if with_history:
        played = [style.walk_forward(h, cfg["backtest"]["seasons"], fs) for h in histories.values()]
        history["football"] = style.history(pd.concat(played, ignore_index=True), fs, "goals")
    if with_nba:
        try:
            box = nba_boxscores.load_boxscores(nba_boxscores.BoxscoreSettings.from_config(cfg, root=ROOT), refresh=refresh)
        except nba_boxscores.BoxscoreError as exc:
            warn(f"Estilo de la NBA sin actualizar: {exc}")
            status.fail("hoopr", exc)
        else:
            status.ok("hoopr", games=len(box))
            teams["NBA"] = style.team_styles(box, today, ns)
            if with_history:
                history["nba"] = style.history(style.walk_forward(box, cfg["nba"]["backtest"]["seasons"], ns), ns, "points")
    write_json(path, style.styles_payload(teams, history, settings, now, read_previous(path)))
    log.info("Estilo de los equipos exportado (%d competiciones)", len(teams))


def read_previous(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def run_calendars(cfg: dict[str, Any], names: dict[str, str], teams: dict[str, list[str]], now: datetime,
                  out_dir: Path) -> None:
    """docs/calendar/*.ics (desde los predictions_*.json ya escritos) y su índice calendars.json."""
    c = cfg["calendar"]
    payloads = {code: json.loads((out_dir / f"predictions_{code}.json").read_text(encoding="utf-8"))
                for code in names if (out_dir / f"predictions_{code}.json").is_file()}
    files, index = build_calendars(payloads, names, c["site_url"], now, teams)
    cal_dir = ROOT / c["dir"]
    for rel, text in files.items():
        path = cal_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))   # CRLF tal cual (write_text lo cambiaría en Windows)
    write_json(out_dir / "calendars.json", index)
    log.info("Calendarios: %d ficheros .ics (%d eventos en el combinado)", len(files), index["calendars"][0]["events"])


def run_football_extras(cfg: dict[str, Any], league: str, name: str, hist: pd.DataFrame, prov: pd.DataFrame,
                        model: Any, fx: pd.DataFrame, lms: ModelSettings, payload: dict[str, Any],
                        espn: pd.DataFrame | None, injuries: dict[str, Any] | None, ref: pd.Timestamp,
                        now: datetime, out_dir: Path) -> None:
    """Fichas de equipo (teams_<liga>.json) y clasificación proyectada (standings_<liga>.json)."""
    ts = TeamSettings.from_config(cfg)

    def teams_json() -> None:
        data = football_teams_payload(league, name, hist, prov, model,
                                      lambda day: fit_current(hist, fx, lms, day), payload["matches"],
                                      espn, now, ts, ref)
        write_json(out_dir / f"teams_{league}.json", attach_injuries(data, injuries))
        log.info("%s: fichas de %d equipos exportadas", league, len(data["teams"]))

    def standings_json() -> None:
        ss = StandingsSettings.from_config(cfg, league)
        season = hist.season.max()
        current = hist[hist.season == season]
        played = pd.concat([current, prov], ignore_index=True) if len(prov) else current
        teams = sorted(set(current.home) | set(current.away))
        path = out_dir / f"standings_{league}.json"
        data = football_standings_payload(league, name, played, teams, model.score_matrix, ss, now,
                                          read_previous(path))
        write_json(path, data)
        leader = data["table"][0]
        log.info("%s: clasificación con %d partidos por jugar (%d simulaciones); líder %s con %d puntos",
                 league, data["remaining"], ss.simulations, leader["team"], leader["points"])

    optional_step(f"Fichas de equipo {league}", league, teams_json)
    optional_step(f"Clasificación {league}", league, standings_json)


def run_nba_extras(cfg: dict[str, Any], preds: pd.DataFrame, injuries: dict[str, Any] | None,
                   win: WinModel, model: EloModel, now: datetime, out_dir: Path) -> None:
    """Fichas de equipo y clasificación proyectada de la NBA."""
    def teams_json() -> None:
        data = nba_teams_payload(preds, win.prob, model.home_adv, win.points_per_elo, now,
                                 TeamSettings.from_config(cfg))
        write_json(out_dir / "teams_NBA.json", attach_injuries(data, injuries))
        log.info("NBA: fichas de %d equipos exportadas", len(data["teams"]))

    def standings_json() -> None:
        conf = {t: c for c, teams in (cfg["nba"].get("conferences") or {}).items() for t in teams}
        path = out_dir / "standings_NBA.json"
        data = nba_standings_payload(preds, conf, StandingsSettings.from_config(cfg, "NBA"), now,
                                     read_previous(path))
        if data["unknown_conference"]:
            warn(f"Equipos sin conferencia en nba.conferences: {data['unknown_conference']}")
        write_json(path, data)
        log.info("NBA: clasificación con %d partidos por jugar", data["remaining"])

    optional_step("Fichas de equipo NBA", "NBA", teams_json)
    optional_step("Clasificación NBA", "NBA", standings_json)


def settings_info(ms: ModelSettings, vrule: dict[str, Any], margin: str) -> dict[str, Any]:
    """Parámetros del modelo de fútbol que se publican en los JSON."""
    return {"type": ms.kind, "ridge": ms.ridge, "time_decay_xi": ms.xi,
            "train_window_days": ms.window_days, "shots_weight": ms.shots_weight,
            "sharpen": ms.sharpen, "style_weight": ms.style_weight, "style_scale": ms.style_scale,
            "market_weight": ms.market_weight, "rho": ms.rho, **vrule, "margin_method": margin}


def warn(msg: str, title: str = "NBA") -> None:
    """Aviso en el log y, en GitHub Actions, como anotación visible en el resumen del run."""
    log.warning(msg)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title={title}::{msg}", flush=True)


class NbaRun(NamedTuple):
    """Lo que deja la NBA para el resto del pipeline."""
    summary: dict[str, Any]     # resumen de backtest
    upcoming: pd.DataFrame      # próximos partidos con cuotas cruzadas
    preds: pd.DataFrame         # todas las predicciones previas a cada partido
    games: pd.DataFrame         # partidos de balldontlie (resultados del seguimiento en vivo)


def download_nba_games(cfg: dict[str, Any], refresh: bool) -> pd.DataFrame:
    """Partidos de balldontlie (lanza MissingApiKeyError o NbaDataError). Corre en segundo plano
    mientras se calcula el fútbol: es la descarga más lenta (4 peticiones por minuto)."""
    with TIMER.phase("NBA · descarga balldontlie (en paralelo)"):
        bdl_key = require_key("BALLDONTLIE_API_KEY")
        settings = nba_data.NbaSettings.from_config(cfg, root=ROOT)
        return nba_data.load_history(nba_data.BalldontlieClient(settings, bdl_key), refresh_current=refresh)


def run_nba(cfg: dict[str, Any], now: datetime, out_dir: Path, status: StatusTracker, *,
            refresh: bool, games_future: Future[pd.DataFrame] | None = None) -> NbaRun | None:
    """Actualiza la NBA. Devuelve su resumen y predicciones, o None si se ha omitido.

    ``games_future``: la descarga de balldontlie ya lanzada en segundo plano (si no, se hace aquí).
    """
    n = cfg["nba"]
    try:
        games = games_future.result() if games_future is not None else download_nba_games(cfg, refresh)
    except MissingApiKeyError as exc:
        warn(f"NBA omitida: {exc}")
        status.fail("balldontlie", exc)
        return None
    except nba_data.NbaDataError as exc:
        warn(f"NBA omitida: fallo en balldontlie: {exc}")
        status.fail("balldontlie", exc)
        return None
    status.ok("balldontlie", games=len(games))

    o = odds_api.OddsSettings.from_config(cfg, root=ROOT)
    houses: pd.DataFrame | None = None
    try:
        usage: dict[str, int] = {}
        events = odds_api.fetch_odds(o, require_key("ODDS_API_KEY"), usage=usage)
        snap = odds_api.parse_odds(events, o.bookmaker, pd.Timestamp(now), o.team_aliases)
        odds_history = odds_api.append_history(snap, o.history_path)
        houses = odds_api.parse_houses(events, o, pd.Timestamp(now))
        status.ok("odds_api", events=len(snap), **usage)
        log.info("NBA: cuotas de otras casas para comparar: %s",
                 houses["name"].value_counts().to_dict() or "ninguna")
        if usage.get("credits_last", 0) > len(o.market.split(",")):
            warn(f"The Odds API ha cobrado {usage['credits_last']} créditos por una consulta (se esperaban "
                 f"{len(o.market.split(','))}): revisar nba.odds.compare")
        log.info("NBA: %d eventos con cuotas de %s guardados (%d en el histórico)",
                 len(snap), o.bookmaker, len(odds_history))
    except (MissingApiKeyError, odds_api.OddsApiError) as exc:
        warn(f"NBA sin cuotas nuevas de {o.bookmaker}: {exc}")
        status.fail("odds_api", exc)
        odds_history = (pd.read_csv(o.history_path) if o.history_path and o.history_path.is_file()
                        else pd.DataFrame(columns=odds_api.ODDS_COLUMNS))
    unknown = (set(odds_history.home) | set(odds_history.away)) - (set(games.home) | set(games.away))
    if unknown:
        warn(f"Equipos de las cuotas sin equivalente en balldontlie (añadir a nba.team_aliases): "
             f"{sorted(unknown)}")

    threshold, min_prob = float(cfg["odds"]["value_threshold"]), float(cfg["odds"]["min_prob"])
    margin = cfg["odds"]["margin_method"]
    model = EloModel.from_config(cfg)
    points = PointsModel.from_config(cfg)
    win = WinModel.from_config(cfg)
    preds, upcoming, recent = predict_nba(
        games, odds_history, model, pd.Timestamp(now), days_ahead=int(n["upcoming_days"]),
        n_recent=int(cfg["output"]["recent_matches"]), threshold=threshold, min_prob=min_prob, margin_method=margin,
        points=points, win=win, spread=SpreadSettings.from_config(cfg))
    model_info = {"type": "elo", **{k: n["elo"][k] for k in ("k", "home_adv", "carryover",
                                                              "b2b_penalty", "points_per_elo")},
                  "travel_per_1000km": model.travel_per_1000km,
                  "early_season": {"games": model.early_games, "k_mult": model.early_k_mult},
                  "points": {k: n["points"][k] for k in ("time_decay_xi", "ridge", "window_days")},
                  "win": {"elo_weight": win.elo_weight, "prob_scale": win.prob_scale},
                  "value_threshold": threshold, "min_prob": min_prob, "margin_method": margin, "bookmaker": "Pinnacle"}
    injuries, injuries_updated = load_injuries(cfg, status)
    unknown = set(injuries or {}) - (set(games.home) | set(games.away))
    if unknown:
        warn(f"Equipos de las bajas de ESPN sin equivalente en balldontlie (añadir a nba.team_aliases): "
             f"{sorted(unknown)}")
    impacts, adj_info = None, None
    adj = nba_inj.InjuryAdjustment.from_config(cfg, root=ROOT)
    if injuries is not None:
        upcoming, impacts, adj_info = adjust_for_injuries(cfg, adj, games, upcoming, injuries, win,
                                                          threshold, now, status)
    preds = nba_inj.attach_history(preds, nba_inj.read_history(adj.history_path), win, adj.total_factor)
    run_nba_extras(cfg, preds, injuries, win, model, now, out_dir)
    payload = nba_payload(model_info, upcoming, recent, odds_history, now, injuries, injuries_updated,
                          impacts, adj_info, houses)
    payload["next"] = next_from_games(games, now, int(cfg["breaks"]["min_gap_days"]["NBA"]))
    write_json(out_dir / "predictions_NBA.json", payload)
    log.info("NBA: %d próximos partidos exportados", len(upcoming))

    bt = n["backtest"]
    res = evaluate_nba(preds, bt["seasons"], bins=int(bt["calibration_bins"]), value_threshold=threshold,
                       early_games=int(bt.get("early_games", 10)), min_prob=min_prob)
    res["points"] = evaluate_points(preds, bt["seasons"])
    res["spreads"] = evaluate_spreads(preds, bt["seasons"], bins=int(bt["calibration_bins"]))
    res["clv"] = evaluate_clv(preds, threshold, min_prob)
    res.update(name="NBA", seasons=list(bt["seasons"]), tune_seasons=list(bt.get("tune_seasons") or []),
               params=model_info,
               odds_since=odds_since(odds_history))
    return NbaRun(res, upcoming, preds, games)


class NflRun(NamedTuple):
    """Lo que deja la NFL para el resto del pipeline."""
    summary: dict[str, Any]     # resumen de backtest
    games: pd.DataFrame         # partidos de nflverse (resultados del seguimiento en vivo)


def run_nfl(cfg: dict[str, Any], now: datetime, out_dir: Path, status: StatusTracker, *,
            refresh: bool) -> NflRun | None:
    """Actualiza la NFL (predicciones, fichas de equipo, clasificación y backtest). None si falla su fuente."""
    n = cfg["nfl"]
    try:
        games = nfl_data.load_games(nfl_data.NflSettings.from_config(cfg, root=ROOT), refresh=refresh)
    except nfl_data.NflDataError as exc:
        warn(f"NFL omitida: fallo en nflverse: {exc}", title="NFL")
        status.fail("nflverse", exc)
        return None
    status.ok("nflverse", games=len(games))
    active = nfl.season_active(games, pd.Timestamp(now), show_before_days=int(n["tab"]["show_before_days"]),
                               stale_days=int(n["tab"]["stale_days"]))
    if not active:
        log.info("NFL: temporada terminada o sin empezar; la web no enseña la pestaña")
    threshold, margin = float(n["value_threshold"]), cfg["odds"]["margin_method"]
    models = nfl.NflModels.from_config(cfg)
    inj = n["injuries"]
    injuries, relevant = load_nfl_injuries(cfg, int(games["season"].max()), status)
    preds = nfl.predict_all(games, models, threshold=threshold, margin_method=margin, min_prob=float(cfg["odds"]["min_prob"]),
                            qb_out=nfl.outs(injuries or {}, inj["out_statuses"]))
    upcoming, recent = nfl.split_upcoming(preds, pd.Timestamp(now), int(n["upcoming_days"]),
                                          int(cfg["output"]["recent_matches"]))
    if relevant is not None:
        relevant = nfl.add_qb_impact(relevant, injuries, upcoming, models.qb_penalty / models.elo.points_per_elo,
                                     inj["out_statuses"])
    info = nfl.model_info(cfg, models, threshold, margin)
    payload = nfl.nfl_payload(info, upcoming, recent, now, models.bye_days, active=active, injuries=relevant)
    payload["next"] = next_from_games(games, now, int(cfg["breaks"]["min_gap_days"]["NFL"]))
    write_json(out_dir / "predictions_NFL.json", payload)

    def teams_json() -> None:
        data = nfl.nfl_teams(preds, models, now, TeamSettings.from_config(cfg))
        write_json(out_dir / "teams_NFL.json", attach_injuries(data, relevant))

    def standings_json() -> None:
        path = out_dir / "standings_NFL.json"
        write_json(path, nfl_standings_payload(preds, n["divisions"], StandingsSettings.from_config(cfg, "NFL"), now,
                                               read_previous(path)))

    if active:
        optional_step("Fichas de equipo NFL", "NFL", teams_json)
        optional_step("Clasificación NFL", "NFL", standings_json)
    log.info("NFL: %d próximos partidos exportados", len(upcoming))
    bt = n["backtest"]
    res = nfl.evaluate_nfl(preds, bt["seasons"], bins=int(bt["calibration_bins"]), threshold=threshold,
                           early_games=int(bt["early_games"]), min_prob=float(cfg["odds"]["min_prob"]))
    res.update(name="NFL", seasons=list(bt["seasons"]), tune_seasons=list(bt["tune_seasons"]), params=info)
    return NflRun(res, games)


Injuries = dict[str, list[dict[str, Any]]]


def load_nfl_injuries(cfg: dict[str, Any], season: int, status: StatusTracker) -> tuple[Injuries | None, Injuries | None]:
    """Bajas de la NFL: todas las de ESPN y, de ellas, las de jugadores habituales (las que se enseñan).
    (None, None) si falla ESPN; (todas, None) si falla la participación de nflverse."""
    n, i = cfg["nfl"], cfg["nfl"]["injuries"]
    settings = espn_injuries.InjurySettings.from_config(cfg, "nfl")
    try:
        df = espn_injuries.parse_injuries(espn_injuries.fetch_injuries(settings), settings.team_aliases)
    except espn_injuries.InjuryDataError as exc:
        warn(f"NFL sin bajas: fallo en el JSON de lesiones de ESPN: {exc}", title="NFL")
        status.fail("espn_nfl_injuries", exc)
        return None, None
    df = df[df["status"] != "Active"]
    status.ok("espn_nfl_injuries", injuries=len(df))
    unknown = set(df["team"]) - set(n["teams"].values())
    if unknown:
        warn(f"Equipos de ESPN que no coinciden con nflverse: {sorted(unknown)}", title="NFL")
    by_team = espn_injuries.injuries_by_team(df)
    try:
        snaps = nfl_snaps.load_snaps(i["snaps_url"], season, n["teams"], timeout=float(i["timeout"]))
    except nfl_data.NflDataError as exc:
        warn(f"NFL sin bajas en las tarjetas: {exc}", title="NFL")
        return by_team, None
    relevant = nfl_snaps.relevant_injuries(by_team, snaps, min_share=float(i["min_share"]),
                                           max_missed=int(i["max_missed"]), max_players=int(i["max_players"]))
    log.info("NFL: %d bajas en ESPN, %d de jugadores habituales", len(df), sum(map(len, relevant.values())))
    return by_team, relevant


def adjust_for_injuries(cfg: dict[str, Any], adj: nba_inj.InjuryAdjustment, games: pd.DataFrame,
                        upcoming: pd.DataFrame, injuries: dict[str, list[dict[str, Any]]], model: WinModel,
                        threshold: float, now: datetime, status: StatusTracker
                        ) -> tuple[pd.DataFrame, dict[str, Any] | None, dict[str, Any] | None]:
    """Ajusta los próximos partidos por las bajas. Si ESPN falla, los deja como estaban."""
    settings = espn_players.PlayerSettings.from_config(cfg)
    try:
        players = espn_players.parse_players(espn_players.fetch_players(settings))
    except espn_players.PlayerDataError as exc:
        warn(f"NBA sin ajuste por bajas: fallo en las estadísticas de jugadores de ESPN: {exc}")
        status.fail("espn_players", exc)
        return upcoming, None, None
    status.ok("espn_players", players=len(players))
    impacts = nba_inj.team_impacts(injuries, players, nba_inj.team_games_played(games), adj)
    adjusted = nba_inj.apply_injuries(upcoming, impacts, model, threshold, adj.total_factor,
                                      min_prob=float(cfg["odds"]["min_prob"]))
    nba_inj.append_history(adjusted, pd.Timestamp(now), adj.history_path)
    gap = nba_inj.market_gap(adjusted)
    n_inj = sum(len(v) for v in injuries.values())
    n_val = sum(len(v["players"]) for v in impacts.values())
    log.info("NBA: %d jugadores con estadísticas (ESPN); %d de %d bajas valoradas (el resto no ha jugado "
             "esta temporada)", len(players), n_val, n_inj)
    if gap:
        log.info("NBA: distancia media a la casa en %d partidos: Elo %.1f pp, Elo con bajas %.1f pp",
                 gap["games"], 100 * gap["elo"], 100 * gap["elo_injuries"])
    info = {"source": "ESPN", "points_per_game_score": adj.points_per_game_score,
            "replacement_game_score": adj.replacement, "availability": dict(adj.availability),
            "offense_share": adj.offense_share,
            "market_gap": gap}
    return adjusted, impacts, info


def load_injuries(cfg: dict[str, Any], status: StatusTracker) -> tuple[dict[str, list[dict[str, Any]]] | None, str | None]:
    """Bajas por equipo desde ESPN y la hora de la consulta, o (None, None) si falla."""
    settings = espn_injuries.InjurySettings.from_config(cfg)
    try:
        data = espn_injuries.fetch_injuries(settings)
        df = espn_injuries.parse_injuries(data, settings.team_aliases)
    except espn_injuries.InjuryDataError as exc:
        warn(f"NBA sin bajas: fallo en el JSON de lesiones de ESPN: {exc}")
        status.fail("espn_injuries", exc)
        return None, None
    status.ok("espn_injuries", injuries=len(df))
    log.info("NBA: %d bajas de %d equipos (ESPN)", len(df), df["team"].nunique())
    stamp = data.get("timestamp")
    return espn_injuries.injuries_by_team(df), stamp if isinstance(stamp, str) else None


class FootballInjuries(NamedTuple):
    """Bajas de una liga de fútbol. Todo None si la liga no tiene fuente o si falla."""
    by_team: dict[str, list[dict[str, Any]]] | None   # para las tarjetas
    source: str | None                                # fuente configurada (None = sin fuente)
    stats: pd.DataFrame | None                        # minutos, xG y xA por jugador (ajuste)


def load_football_injuries(cfg: dict[str, Any], league: str, hist: pd.DataFrame,
                           status: StatusTracker) -> FootballInjuries:
    """Bajas por equipo de una liga, el nombre de su fuente y las estadísticas por jugador.

    Sin fuente configurada: todo None. Si la descarga falla: solo la fuente. Si fallan solo
    las estadísticas por jugador, se publican las bajas sin ajustar el modelo.
    """
    icfg = (cfg["football"].get("injuries") or {}).get(league)
    if not icfg:
        return FootballInjuries(None, None, None)
    settings = fpl_injuries.FplSettings.from_config(icfg)
    try:
        data = fpl_injuries.fetch_bootstrap(settings)
        df = fpl_injuries.parse_bootstrap(data, settings.team_aliases)
    except espn_injuries.InjuryDataError as exc:
        warn(f"{league} sin bajas: fallo en {settings.source}: {exc}", title=league)
        status.fail("fpl", f"{league}: {exc}")
        return FootballInjuries(None, settings.source, None)
    status.ok("fpl", injuries=len(df))
    log.info("%s: %d bajas de %d equipos (%s)", league, len(df), df["team"].nunique(), settings.source)
    current = hist[hist.season == hist.season.max()]
    unknown = set(df["team"]) - (set(current.home) | set(current.away))
    if unknown:
        warn(f"Equipos de las bajas de {settings.source} sin equivalente en football-data "
             f"(añadir a football.injuries.{league}.team_aliases): {sorted(unknown)}", title=league)
    stats = None
    if icfg.get("adjustment"):
        try:
            stats = fpl_injuries.parse_player_stats(data, settings.team_aliases)
        except espn_injuries.InjuryDataError as exc:
            warn(f"{league} sin ajuste por bajas: {exc}", title=league)
    return FootballInjuries(fpl_injuries.injuries_by_team(df), settings.source, stats)


def adjust_football_injuries(cfg: dict[str, Any], league: str, model: Any, upcoming: pd.DataFrame,
                             stats: pd.DataFrame, hist: pd.DataFrame, vrule: dict[str, Any], margin: str,
                             now: datetime) -> tuple[pd.DataFrame, dict[str, Any], dict[str, Any]]:
    """Ajusta los goles esperados de los próximos partidos por las bajas y guarda el registro."""
    icfg = cfg["football"]["injuries"][league]
    adj = fb_inj.FootballInjuryAdjustment.from_config(icfg["adjustment"], root=ROOT)
    impacts = fb_inj.team_impacts(stats, adj, fb_inj.team_games_played(hist))
    adjusted = fb_inj.apply_injuries(upcoming, impacts, model, adj, **vrule,
                                     margin_method=margin)
    fb_inj.append_history(adjusted, now, adj.history_path)
    gap = fb_inj.market_gap(adjusted)
    n_val = sum(len(v["players"]) for v in impacts.values())
    log.info("%s: %d bajas con minutos esta temporada valoradas (%s)", league, n_val,
             icfg.get("source", "FPL"))
    if gap:
        log.info("%s: distancia media a Bet365 sin margen (1X2) en %d partidos: modelo %.2f pp, "
                 "modelo con bajas %.2f pp", league, gap["matches"], 100 * gap["model"],
                 100 * gap["model_injuries"])
    info = {"source": icfg.get("source", "Fantasy Premier League"), "scale": adj.scale,
            "max_reduction": adj.max_reduction, "keep_total": adj.keep_total, "market_gap": gap}
    return adjusted, impacts, info


def football_injury_eval(cfg: dict[str, Any], league: str, hist: pd.DataFrame,
                         margin: str) -> dict[str, Any] | None:
    """Modelo con y sin bajas en los partidos ya jugados con el ajuste registrado antes."""
    acfg = ((cfg["football"].get("injuries") or {}).get(league) or {}).get("adjustment")
    if not acfg:
        return None
    adj = fb_inj.FootballInjuryAdjustment.from_config(acfg, root=ROOT)
    ev = fb_inj.evaluate_history(fb_inj.read_history(adj.history_path), hist, margin)
    if ev:
        log.info("%s: con bajas registradas, %d partidos jugados: log loss %.4f con bajas, %.4f sin bajas",
                 league, ev["matches"], ev["model_injuries"]["log_loss"], ev["model"]["log_loss"])
    return ev


def provisional(league: str, model: Any, hist: pd.DataFrame, all_fixtures: pd.DataFrame,
                espn: pd.DataFrame | None, vrule: dict[str, Any], margin: str, today: date, lag_limit: int,
                status: StatusTracker) -> pd.DataFrame:
    """Resultados que ESPN ya tiene y football-data aún no, con la predicción del modelo (vacío si no hay).

    Si football-data lleva ``lag_limit`` días o más sin publicar un partido que ESPN da por
    terminado, la fuente queda en ámbar en el estado de las fuentes.
    """
    last = hist[hist.season == hist.season.max()].date.max()
    status.ok("football_data", **{f"results_until_{league}": last.strftime("%Y-%m-%d")})
    if espn is None or espn.empty:
        return pd.DataFrame()
    prov = provisional_results(espn, all_fixtures, hist, league)
    if prov.empty:
        return prov
    prov = predict_fixtures(model, prov, **vrule, margin_method=margin)
    days = lag_days(prov, today)
    log.info("%s: %d resultados provisionales de ESPN (football-data publica hasta el %s)",
             league, len(prov), last.date())
    if days >= lag_limit:
        status.lag("football_data", f"{league}: sin resultados después del {last.date()}; "
                                    f"ESPN ya tiene {len(prov)} partidos terminados (hace {days} días el primero)")
    return prov


def with_designations(source: RefereeSource, league: str, season: str, hist: pd.DataFrame,
                      upcoming: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Historial y próximos partidos con el árbitro del registro, puesto al día con la fuente si responde."""
    try:
        new = fetch_designations(source, season)
        current = hist[hist.season == season]
        unknown = (set(new.home) | set(new.away)) - (set(current.home) | set(current.away))
        if unknown:
            warn(f"Equipos de {source.name} sin equivalente en football-data (añadir a "
                 f"football.referees.sources.{league}.team_aliases): {sorted(unknown)}", title=league)
            new = new[~new.home.isin(unknown) & ~new.away.isin(unknown)]
        register = update_log(source.log_path, new)
    except RefereeDataError as exc:
        warn(f"{league}: designaciones sin actualizar: {exc}", title=league)
        register = read_log(source.log_path)
    return attach_referees(hist, register), attach_referees(upcoming, register, season)


def load_referees(cfg: dict[str, Any], league: str, hist: pd.DataFrame, upcoming: pd.DataFrame,
                  ref: pd.Timestamp) -> tuple[dict[tuple[str, str], dict[str, Any]] | None,
                                              dict[tuple[str, str, str], float]]:
    """Árbitro designado de cada próximo partido y su tendencia (None si la liga no los publica o falla), y
    multiplicadores de los córners por (temporada, local, visitante) (vacío si la liga no los ajusta)."""
    try:
        source = RefereeSource.from_config(cfg, league, ROOT)
        if source is not None:
            season = hist["season"].max()
            hist, upcoming = with_designations(source, league, season, hist, upcoming)
        rs, ps = RefereeSettings.from_config(cfg), vm.ProjectionSettings.from_config(cfg)
        if not has_referees(hist):
            return None, {}
        proj = projections(hist, rs, ps)
        refs = fixture_referees(hist, upcoming, rs, ps, ref, proj) or {}
        corners: dict[tuple[str, str, str], float] = {}
        exponent = (rs.corners_exponent or {}).get(league)
        if exponent is not None:
            corners = corner_multipliers(proj, rs, exponent)
            season = hist["season"].max()
            corners.update({(season, h, a): r["fouls"]["factor"] ** exponent for (h, a), r in refs.items()})
    except Exception as exc:  # noqa: BLE001 - es informativo: no debe tumbar la liga
        warn(f"{league} sin árbitros: {exc}", title=league)
        return None, {}
    log.info("%s: árbitro designado en %d de %d próximos partidos", league, len(refs), len(upcoming))
    return refs, corners


def load_football_form(cfg: dict[str, Any], league: str, hist: pd.DataFrame, today: date,
                       status: StatusTracker
                       ) -> tuple[dict[str, dict[str, Any]] | None, str | None, pd.DataFrame | None]:
    """Últimos partidos con estadísticas de cada equipo de una liga, el nombre de su fuente y los
    partidos de ESPN (para los resultados provisionales).

    (None, None, None) si la liga no tiene fuente configurada; (None, fuente, None) si la descarga falla.
    """
    fcfg = cfg["football"].get("form") or {}
    lcfg = (fcfg.get("leagues") or {}).get(league)
    if not lcfg:
        return None, None, None
    settings = espn_form.FormSettings.from_config(fcfg, lcfg, root=ROOT)
    try:
        df = espn_form.collect_matches(settings, today)
    except espn_form.FormDataError as exc:
        warn(f"{league} sin forma reciente: fallo en {settings.source}: {exc}", title=league)
        status.fail("espn_form", f"{league}: {exc}")
        return None, settings.source, None
    status.ok("espn_form")
    log.info("%s: forma reciente de %d partidos desde %s (%s)", league, len(df),
             df.date.min().date() if len(df) else "-", settings.source)
    current = hist[hist.season == hist.season.max()]
    unknown = (set(df.home) | set(df.away)) - (set(current.home) | set(current.away))
    if unknown:
        warn(f"Equipos de {settings.source} sin equivalente en football-data "
             f"(añadir a football.form.leagues.{league}.team_aliases): {sorted(unknown)}", title=league)
    return espn_form.form_by_team(df, settings.matches), settings.source, df


def football_next(cfg: dict[str, Any], league: str, now: datetime,
                  previous: dict[str, Any] | None) -> dict[str, Any] | None:
    """Cuándo vuelve a jugarse la liga, según el calendario de ESPN. Es informativo: si falla, se conserva la
    fecha del JSON anterior mientras no haya pasado."""
    fcfg = cfg["football"].get("form") or {}
    lcfg = (fcfg.get("leagues") or {}).get(league)
    if not lcfg:
        return None
    try:
        found = espn_form.next_matchday(espn_form.FormSettings.from_config(fcfg, lcfg, root=ROOT), now)
    except espn_form.FormDataError as exc:
        warn(f"{league} sin fecha del próximo partido: fallo en ESPN: {exc}", title=league)
        return keep_previous(previous, now)
    if found is None:
        return None
    day, kickoff, last = found
    return next_info(day, kickoff, last, int(cfg["breaks"]["min_gap_days"]["football"]))


def run_value_matrix(cfg: dict[str, Any], fd: FootballDataSettings, histories: dict[str, pd.DataFrame],
                     upcoming: dict[str, pd.DataFrame], bt_preds: list[pd.DataFrame],
                     summary: dict[str, Any], now: datetime, out_dir: Path,
                     nba: NbaRun | None = None,
                     corner_refs: dict[str, dict[tuple[str, str, str], float]] | None = None) -> None:
    """Exporta value_matrix.json. Cada parte va por separado: si una falla (o se omite el
    backtest o la NBA), se conserva esa parte del JSON anterior y el resto se actualiza."""
    path = out_dir / "value_matrix.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    prev_leagues = previous.get("leagues", {})
    rules = vm.ValueRules.from_config(cfg)
    ps = vm.ProjectionSettings.from_config(cfg)
    margin = cfg["odds"]["margin_method"]
    out: dict[str, Any] = {"generated_at": iso(now), "rules": dict(rules.__dict__),
                           "projection": {k: v for k, v in ps.__dict__.items()},
                           "leagues": {}, "history": previous.get("history")}

    for league, name in fd.leagues_named.items():
        hist, prev = histories[league], prev_leagues.get(league, {})
        entry: dict[str, Any] = {"name": name}
        try:
            entry["goals"] = vm.league_goals(hist, upcoming[league], rules, ps, margin)
        except Exception as exc:  # noqa: BLE001 - una parte rota no debe tumbar el resto
            warn(f"Matriz de valor {league}: fallo en goles ({exc}); se conserva la anterior", "Matriz")
            entry["goals"] = prev.get("goals", [])
        try:
            entry["corners"], entry["corners_backtest"] = vm.league_corners(
                hist, upcoming[league], ps, (corner_refs or {}).get(league))
        except Exception as exc:  # noqa: BLE001
            warn(f"Matriz de valor {league}: fallo en córners ({exc}); se conserva la anterior", "Matriz")
            entry["corners"] = prev.get("corners", [])
            entry["corners_backtest"] = prev.get("corners_backtest")
        out["leagues"][league] = entry

    if bt_preds:
        try:
            hist_out = vm.status_history(pd.concat(bt_preds, ignore_index=True), rules, margin)
            total = summary["leagues"].get("ALL", {})
            hist_out.update(
                seasons=summary.get("seasons"),
                roi_1x2_value=total.get("model", {}).get("roi_value_bets"),
                ou_log_loss={"model": total.get("model", {}).get("log_loss_over25"),
                             "bet365": total.get("bet365_open", {}).get("log_loss_over25")})
            out["history"] = hist_out
        except Exception as exc:  # noqa: BLE001
            warn(f"Matriz de valor: fallo en el historial ({exc}); se conserva el anterior", "Matriz")

    out["nba"] = previous.get("nba")
    if nba is not None:
        try:
            out["nba"] = {"name": "NBA", "bookmaker": nba.summary["params"]["bookmaker"],
                          "moneyline": vm.nba_rows(nba.upcoming, rules, margin),
                          "history": vm.nba_status_history(nba.preds, rules, margin),
                          "totals": vm.nba_total_rows(nba.upcoming, rules, margin),
                          "totals_history": vm.nba_total_status_history(nba.preds, rules, margin),
                          "spreads": vm.nba_spread_rows(nba.upcoming, rules, margin),
                          "spreads_history": vm.nba_spread_status_history(nba.preds, rules, margin)}
        except Exception as exc:  # noqa: BLE001
            warn(f"Matriz de valor NBA: fallo ({exc}); se conserva la anterior", "Matriz")
    write_json(path, out)
    log.info("Matriz de valor exportada")


def run_live_tracking(cfg: dict[str, Any], fd: FootballDataSettings, histories: dict[str, pd.DataFrame],
                      provisional_by_league: dict[str, pd.DataFrame], nba: NbaRun | None, now: datetime,
                      out_dir: Path, nfl_run: NflRun | None = None) -> None:
    """Apunta en el registro las predicciones recién publicadas y exporta live_tracking.json.

    En fútbol cuentan también los resultados provisionales de ESPN (los que football-data aún no ha
    publicado), para que los últimos aciertos y fallos no se queden días atrás.

    Lee los predictions_*.json que hay en docs/data (si la NBA se ha omitido, su JSON anterior: lo
    que ya estaba apuntado no cambia). Sin resultados NBA nuevos se conserva su bloque anterior.
    """
    lc = cfg["live_tracking"]
    path = ROOT / lc["log_path"]
    log_df = live.read_log(path)
    names = {**fd.leagues_named, "NBA": "NBA", "NFL": "NFL"}
    for league in names:
        f = out_dir / f"predictions_{league}.json"
        if f.is_file():
            log_df = live.update_log(log_df, live.log_rows(json.loads(f.read_text(encoding="utf-8")), league))
    live.write_log(log_df, path)

    results = [live.football_results(histories[lg], lg, provisional_by_league.get(lg)) for lg in fd.leagues]
    if nba is not None:
        results.append(live.nba_results(nba.games))
    if nfl_run is not None:
        results.append(live.nba_results(nfl_run.games, "NFL"))
    payload = live.live_payload(log_df, results, names, iso(now), int(lc["recent_matches"]))
    out_path = out_dir / "live_tracking.json"
    skipped = [code for code, ran in (("NBA", nba), ("NFL", nfl_run)) if ran is None]
    if skipped and out_path.is_file():
        prev = json.loads(out_path.read_text(encoding="utf-8")).get("leagues", {})
        payload["leagues"].update({code: prev[code] for code in skipped if code in prev})
    write_json(out_path, payload)
    for lg, b in payload["leagues"].items():
        wb = b["with_book"]
        log.info("Seguimiento %s: %d partidos desde el %s; log loss modelo %.4f, %s %s (%d con cuota)",
                 lg, b["model"]["matches"], b["since"], b["model"]["log_loss"], b["book"] or "casa",
                 "-" if wb["book"]["log_loss"] is None else f"{wb['book']['log_loss']:.4f}",
                 wb["book"]["matches"])
    log.info("Seguimiento en vivo: %d predicciones registradas, %d jugadas, %d pendientes",
             payload["logged"], payload["played"], payload["pending"])


def league_summary(name: str, preds: pd.DataFrame, vrule: dict[str, Any], margin: str,
                   b: dict[str, Any]) -> dict[str, Any]:
    res = evaluate(preds, **vrule, margin_method=margin,
                   bins=b["calibration_bins"])
    res["name"] = name
    res["by_season"] = []
    for season, grp in preds.groupby("season"):
        r = evaluate(grp, **vrule, margin_method=margin, bins=b["calibration_bins"])
        res["by_season"].append({"season": season, "matches": r["matches"],
                                 "model_log_loss": r["model"]["log_loss"],
                                 "bet365_log_loss": r["bet365_open"]["log_loss"],
                                 "model_brier": r["model"]["brier"],
                                 "bet365_brier": r["bet365_open"]["brier"]})
    return res


if __name__ == "__main__":
    sys.exit(main())
