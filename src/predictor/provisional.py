"""Resultados provisionales: partidos ya terminados según ESPN que football-data.co.uk aún no ha publicado.

football-data publica los resultados con unos días de retraso. Mientras tanto, la tabla de últimos
resultados se completa con el marcador de ESPN (el mismo marcador que ya se descarga para la forma
reciente) y, si siguen en fixtures.csv, la hora y las cuotas Bet365 previas al partido. La predicción
es la del modelo ajustado con los resultados oficiales, todos anteriores a estos partidos: la misma que
se publicó antes de jugarse (sin el ajuste por bajas, igual que el resto de la tabla). Cuando
football-data publica la jornada, estos partidos pasan a ser oficiales y dejan de ser provisionales.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

ODDS_COLUMNS = ("b365_home", "b365_draw", "b365_away", "b365_over25", "b365_under25")


def provisional_results(espn: pd.DataFrame, fixtures: pd.DataFrame, hist: pd.DataFrame,
                        league: str) -> pd.DataFrame:
    """Partidos de ``espn`` posteriores al último resultado oficial de ``hist``, con el formato
    de ``fixtures`` (hora y cuotas si el partido sigue en fixtures.csv) más goles y resultado.

    Solo se incluyen partidos entre equipos de la temporada en curso (si un nombre de ESPN no
    cruza, el pipeline ya avisa de que falta un alias) y que no estén ya en ``hist``.
    """
    current = hist[hist.season == hist.season.max()]
    teams = set(current.home) | set(current.away)
    last_official = current.date.max()
    e = espn[(espn.date > last_official) & espn.home.isin(teams) & espn.away.isin(teams)]
    played = set(zip(current.home, current.away))
    e = e[[(h, a) not in played for h, a in zip(e.home, e.away)]]
    cols = list(fixtures.columns)
    if e.empty:
        return pd.DataFrame(columns=[*cols, "home_goals", "away_goals", "result", "provisional"])

    fx = fixtures[fixtures.league == league].drop_duplicates(["home", "away"], keep="last")
    merged = e[["date", "home", "away", "home_goals", "away_goals"]].merge(
        fx, on=["home", "away"], how="left", suffixes=("_espn", ""))
    # La fecha de fixtures.csv es la del Reino Unido (la de ESPN, UTC); si el partido ya no está
    # en fixtures.csv se usa la de ESPN.
    merged["date"] = merged["date"].fillna(merged["date_espn"])
    merged["league"] = league
    for c in cols:
        if c not in merged:
            merged[c] = pd.NA
    for c in ODDS_COLUMNS:
        if c in merged:
            merged[c] = pd.to_numeric(merged[c], errors="coerce")
    out = merged[cols].copy()
    out["home_goals"] = merged["home_goals"].astype(int).to_numpy()
    out["away_goals"] = merged["away_goals"].astype(int).to_numpy()
    diff = out.home_goals - out.away_goals
    out["result"] = ["H" if d > 0 else "A" if d < 0 else "D" for d in diff]
    out["provisional"] = True
    return out.sort_values(["date", "time", "home"], ascending=[False, False, True], na_position="last",
                           ignore_index=True)


def lag_days(provisional: pd.DataFrame, today: date) -> int:
    """Días desde el partido provisional más antiguo (0 si no hay)."""
    if provisional.empty:
        return 0
    return (pd.Timestamp(today) - pd.Timestamp(provisional.date.min())).days


def drop_finished(upcoming: pd.DataFrame, provisional: pd.DataFrame) -> pd.DataFrame:
    """Quita de los próximos partidos los que ESPN ya da por terminados (p. ej. los de hoy)."""
    if provisional.empty or upcoming.empty:
        return upcoming
    done = set(zip(provisional.home, provisional.away))
    keep = [(h, a) not in done for h, a in zip(upcoming.home, upcoming.away)]
    return upcoming[keep].reset_index(drop=True)
