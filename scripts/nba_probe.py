"""Descarga de prueba de los datos NBA (resultados de balldontlie y cuotas de Pinnacle).

Pensado para ejecutarse en GitHub Actions con las claves en Secrets. Deja los CSV en
data/nba/ e imprime un resumen para verificar el formato real de las fuentes.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

from predictor.config import load_config
from predictor.data import nba
from predictor.data import odds_api as oa
from predictor.env import require_key

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    s = nba.NbaSettings.from_config(cfg, root=ROOT)
    client = nba.BalldontlieClient(s, require_key("BALLDONTLIE_API_KEY"))
    games = nba.load_history(client)

    print("\n== Resultados balldontlie")
    print("Partidos por temporada:", games.groupby("season").size().to_dict())
    print("Postseason por temporada:", games[games.postseason].groupby("season").size().to_dict())
    print("Estados distintos (top 15):", games["status"].value_counts().head(15).to_dict())
    final = nba.is_final(games)
    print("Terminados:", int(final.sum()), "| pendientes:", int((~final).sum()))
    print("Equipos:", sorted(set(games.home) | set(games.away)))
    print("Ejemplo datetime:", games["datetime"].dropna().head(3).tolist())
    print("Últimos terminados:\n", games[final].tail(5).to_string(index=False))
    print("Próximos:\n", games[~final].head(5).to_string(index=False))
    fg = games[final]
    print("Victoria local:", round((fg.home_score > fg.away_score).mean(), 4),
          "| puntos medios:", round((fg.home_score + fg.away_score).mean(), 1))

    o = oa.OddsSettings.from_config(cfg, root=ROOT)
    events = oa.fetch_odds(o, require_key("ODDS_API_KEY"))
    snap = oa.parse_odds(events, o.bookmaker, pd.Timestamp.now(tz="UTC"), o.team_aliases)
    oa.append_history(snap, o.history_path)
    print("\n== Cuotas The Odds API")
    print("Eventos:", len(events), "| con", o.bookmaker, ":", len(snap))
    print("Casas en el primer evento:", [b["key"] for b in events[0]["bookmakers"]] if events else [])
    print(snap.head(10).to_string(index=False))
    odds_teams = set(snap.home) | set(snap.away)
    print("Equipos de las cuotas que no están en balldontlie:",
          sorted(odds_teams - (set(games.home) | set(games.away))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
