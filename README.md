# Predictor deportivo

Modelo estadístico (Poisson / Dixon-Coles para fútbol, Elo para NBA y NFL) que calcula probabilidades para los próximos partidos de **LaLiga**, **Premier League**, **Bundesliga**, **Serie A**, **Ligue 1**, **NBA** y **NFL**, y las compara con las probabilidades implícitas (sin margen) en las cuotas de Bet365 (fútbol) y Pinnacle (NBA; Bet365 no está disponible para la NBA en The Odds API); en la NFL, con la línea del mercado que publica nflverse.

Los resultados se publican en GitHub Pages (carpeta `docs/`) y se actualizan a diario con GitHub Actions (`update.yml`).

> ⚠️ Proyecto de aprendizaje y curiosidad estadística. **No es asesoramiento de apuestas.**

## Uso local

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
python scripts/run_pipeline.py
python -m http.server -d docs
```

La NBA necesita dos claves gratuitas: `BALLDONTLIE_API_KEY` ([balldontlie](https://www.balldontlie.io/)) y
`ODDS_API_KEY` ([The Odds API](https://the-odds-api.com/)). En local van en un fichero `.env` en la raíz
(`CLAVE=valor`, ignorado por git); en Actions, en GitHub Secrets. Sin ellas el pipeline omite la NBA con
un aviso y actualiza solo el fútbol.

El Dixon-Coles del fútbol no se ajusta solo a los goles: el objetivo de la parte de Poisson es un 70 % goles
y un 30 % tiros a puerta por la conversión media (football-data trae `HST`/`AST`), y al predecir se estira
un 25 % la diferencia entre los goles esperados de los dos equipos, porque el modelo se quedaba corto con
los favoritos. Un partido se marca como «valor» si el modelo da al favorito de Bet365 más de 3 puntos que la
casa sin margen. Los tres parámetros se eligieron con las temporadas 2023-24 y 2024-25 y se midieron en
2025-26 y 2026-27 (detalle en `config.yaml` → `model` y `odds.football_value`).

El Elo de los próximos partidos NBA se ajusta por las bajas (`src/predictor/nba_injuries.py`): con las
bajas y las estadísticas de la temporada de cada jugador de ESPN (JSON sin clave, no oficial), cada baja
resta puntos según su Game Score por encima de un suplente, la probabilidad de que no juegue y la parte de
la temporada que ha jugado. Los parámetros (`config.yaml` → `nba.injury_adjustment`) se eligieron
acercándose a Pinnacle, no con resultados; `data/nba/injury_history.csv` (versionado) guarda el ajuste de
cada partido antes de jugarse, y la pestaña Rendimiento compara Elo solo frente a Elo con bajas a medida
que hay partidos terminados.

Los puntos de cada equipo en la NBA salen de un modelo como el de los goles del fútbol
(`src/predictor/models/nba_points.py`): ataque y defensa por equipo, ventaja de local y back-to-back,
ajustados por mínimos cuadrados con decaimiento temporal y reentrenados cada día. De él se toma el total
esperado; el reparto entre los dos equipos usa la diferencia esperada del modelo (con bajas). P(más de la línea de
puntos totales de Pinnacle) sale de una normal con la desviación típica de los errores pasados. En el
backtest 2023-24 a 2025-26 el error medio del total es de 14,9 puntos (16,0 con la media de la liga).
Parámetros en `config.yaml` → `nba.points`.

La probabilidad de victoria NBA no sale solo del Elo (`src/predictor/models/nba_win.py`): la diferencia
de puntos esperada mezcla un 75 % la del Elo y un 25 % la del modelo de puntos, y se pasa a probabilidad
con la logística del Elo un 10 % más pronunciada. Elegido con 2023-24 y medido en 2024-25 y 2025-26:
log loss 0,6036 (Elo solo) → 0,6024 (`config.yaml` → `nba.win`).

Las cuotas se quitan de margen con el método de la potencia (`odds.margin_method`; también hay `shin` y
`proportional`): la normalización proporcional deja demasiada probabilidad a las sorpresas. Con Bet365, el
log loss 1X2 baja de 0,9452 a 0,9431 en 2023-25 y de 0,9897 a 0,9892 en 2025-27.

La pestaña Rendimiento da, para el seguimiento en vivo, la diferencia de log loss entre el modelo y la casa
en los mismos partidos con su intervalo de confianza del 95 % (t de Student): mientras incluya el 0, la
diferencia no se distingue de la suerte.

**NFL** (`src/predictor/data/nfl.py`, `src/predictor/nfl_forecast.py`): resultados, calendario y cuotas salen
de un único CSV público de nflverse (`games.csv`), sin clave y sin gastar créditos de The Odds API. nflverse no
dice de qué casa son las cuotas, así que la web las llama «Mercado». El modelo reutiliza el Elo y el modelo de
puntos de la NBA con sus propios parámetros (`config.yaml` → `nfl`): sin ventaja de campo en sede neutral, un
extra para quien llega de la semana libre y una resta para quien juega con un quarterback suplente. Los
parámetros se eligieron con 2012-2019 y se miden en 2020-2026 (1.926 partidos): log loss 0,6286 frente a
0,6066 del mercado, y apostar a las diferencias de más de 10 puntos habría perdido un 5,3 %. Para repetir la
búsqueda de parámetros: `python scripts/run_backtest.py --nfl`; para omitir la NFL en el pipeline: `--skip-nfl`.

- **Bajas**: JSON de ESPN sin clave. Se enseñan solo las de jugadores habituales, según el porcentaje de jugadas
  que publica nflverse (`src/predictor/data/nfl_snaps.py`). Solo la del quarterback titular cambia el modelo.
- **Clasificación** (`src/predictor/nfl_standings.py`): orden de playoffs con las reglas de desempate de la NFL y
  proyección de lo que queda. Con los resultados de 2006-2025 acierta los clasificados, los descansos y los
  emparejamientos de la primera ronda de las 40 conferencias.
- **Fuera de temporada**: la pestaña se oculta cuando la Super Bowl tiene resultado y vuelve sola una semana antes
  del primer partido de la siguiente (`nfl.tab`). El backtest sigue en Rendimiento.

`data/nba/odds_history.csv` guarda cada consulta de cuotas NBA y está versionado a propósito: The Odds API
no ofrece histórico gratis, así que ese fichero es el único registro para comparar el Elo con Pinnacle.

La web abre en la pestaña **Hoy**: todas las ligas de fútbol, la NBA y la NFL juntas en una lista por hora (zona horaria del
navegador; las horas de football-data, que son del Reino Unido, se convierten), con ventana de 24 h / 48 h /
7 días y un filtro de destacados (VALOR o REVISAR en la matriz de valor, o 3+ bajas en un equipo de fútbol).
Se genera en el navegador a partir de los mismos JSON; no hay fichero nuevo.

La pestaña **Matriz de valor** (`docs/data/value_matrix.json`, `src/predictor/value_matrix.py`) se calcula
de forma determinista en el pipeline: más/menos 2,5 goles del Dixon-Coles frente a Bet365 sin margen (EV,
estado VALOR / REVISAR / SIN VALOR y stake de 1/4 de Kelly con tope, reglas en `config.yaml` →
`value_matrix`), una segunda proyección por xG, córners esperados con binomial negativa (sin cuotas) y el
ganador de cada partido NBA (Elo frente a Pinnacle sin margen, con las mismas reglas; SIN CUOTA hasta que
Pinnacle publica, ~1 día antes). Debajo muestra el historial de cada estado en el backtest (en la NBA, solo
los partidos con cuotas guardadas) y la calibración de la proyección de córners.

**Árbitros** (`src/predictor/referees.py`): en la Premier (árbitro de football-data) y LaLiga (designaciones de
[Quién Pita](https://quienpita.com/designaciones/designaciones-arbitrales/), que salen la víspera; registro en
`data/football/referees_SP1.csv`), cada próximo partido muestra al designado, si deja jugar o es estricto, y las
faltas y tarjetas esperadas con él. No cambia los goles. En LaLiga ajusta un poco los córners esperados
(menos con los árbitros que pitan más faltas); en la Premier no, porque en 6.630 partidos no se ve efecto (números en
`config.yaml`).

**Resultados provisionales** (`src/predictor/provisional.py`): football-data.co.uk publica los resultados con
unos días de retraso. Mientras tanto, la tabla de últimos resultados de cada liga añade los partidos que ESPN
ya da por terminados (el mismo marcador que se descarga para la forma reciente), con la hora y las cuotas
Bet365 de `fixtures.csv` si siguen ahí y la predicción del modelo ajustado solo con resultados oficiales
anteriores. Se marcan como *provisional* y se sustituyen solos cuando football-data publica la jornada; esos
partidos también salen de la lista de próximos.

**Estado de las fuentes** (`docs/data/status.json`, `src/predictor/source_status.py`): el pipeline anota la
última descarga correcta de cada fuente (y los créditos que quedan en The Odds API) y el pie de la web lo
muestra con un semáforo (ámbar si la última consulta falló, pasan 30 h sin datos o football-data
lleva `results_lag_days` días sin publicar partidos que ESPN ya da por terminados; rojo a partir de 48 h,
en `config.yaml` → `status`). Al final de cada ejecución, `scripts/check_sources.py` abre una única issue
con la etiqueta `bug` si la Action ha fallado o hay alguna fuente en rojo, la actualiza mientras siga el
problema (comenta solo si cambia lo que falla) y la cierra cuando todo vuelve a estar al día. Para ver qué
haría sin tocar GitHub: `python scripts/check_sources.py --dry-run`.

**Resumen diario por Telegram** (`scripts/send_telegram.py`, `src/predictor/telegram_summary.py`): después
del pipeline, la Action envía un mensaje con los partidos de las próximas 24 h (modelo frente a la casa),
las selecciones VALOR / REVISAR de la matriz de valor, las bajas nuevas respecto a la ejecución anterior y
cuántos favoritos acertaron el modelo y la casa en las últimas 24 h, con enlace a la web. Solo lee
`docs/data`. Se envía como mucho una vez al día (hora de Madrid, desde las 06:00) en la primera ejecución
que llega; la fecha queda en `data/telegram/last_sent.txt` (versionado). Necesita dos secretos:
`TELEGRAM_BOT_TOKEN` (de [@BotFather](https://t.me/BotFather)) y `TELEGRAM_CHAT_ID` (escribe al bot y
búscalo en `https://api.telegram.org/bot<TOKEN>/getUpdates`); sin ellos se omite con un aviso. Para ver el
mensaje sin enviarlo: `python scripts/send_telegram.py --dry-run`. Para reenviarlo a mano: ejecuta `update`
desde la pestaña Actions marcando la opción *telegram*.

**Seguimiento en vivo** (`src/predictor/live_tracking.py`): en cada ejecución el pipeline guarda en
`data/predictions_log.csv` (versionado) la predicción publicada de cada partido que aún no ha empezado, con
las probabilidades sin margen de la casa (Bet365 en fútbol, Pinnacle en la NBA). Solo cuenta lo guardado
antes del inicio, y si un partido se publica varias veces se queda la última versión. Cuando el partido
termina, lo cruza con el resultado oficial (football-data y balldontlie) y escribe
`docs/data/live_tracking.json`. Ese fichero lleva el log loss, el Brier y el porcentaje de aciertos del
favorito, del modelo y de la casa. La comparación con la casa se hace solo en los partidos con cuota. El
fichero añade una evolución semanal acumulada y los últimos aciertos y fallos. La pestaña **Rendimiento**
lo muestra arriba («En vivo esta temporada»), separado del backtest. El registro empieza el 4 de diciembre
de 2026: se reconstruyó desde el historial de git de los JSON publicados con
`python scripts/backfill_predictions_log.py` (`--dry-run` para ver qué añadiría).

Datos: [football-data.co.uk](https://www.football-data.co.uk/) (fútbol), balldontlie y The Odds API (NBA), [hoopR](https://github.com/sportsdataverse/hoopR-nba-data) (canastas y tiros de la NBA, CC BY 4.0), [nflverse](https://github.com/nflverse/nfldata) (NFL). Detalles de diseño en [CLAUDE.md](CLAUDE.md).

## Variantes del modelo de fútbol (issue #16)

`python scripts/compare_variants.py` (unos 8 minutos) prueba cada variante con el backtest walk-forward de las
cinco ligas. Se elige con 2023-24 y 2024-25 y se mide en 2025-26 y 2026-27, que no se usan para elegir nada
(2 457 partidos de prueba). Log loss 1X2 (más bajo es mejor); «valor» = regla de la web (favorito de Bet365,
más de 5 pp), apuesta plana de 1 unidad. Resultados del 20-dic-2026:

| Variante | Log loss 2023-25 (elección) | Log loss 2025-27 (prueba) | Apuestas «valor» 2025-27 | ROI 2025-27 |
|---|---|---|---|---|
| Poisson simple, sin decaimiento | 0,9859 | 0,9918 | 592 | −9,8 % |
| Dixon-Coles, sin decaimiento | 0,9845 | 0,9915 | 553 | −11,2 % |
| Dixon-Coles + decaimiento (ξ 0,002) | 0,9793 | 0,9920 | 455 | −8,9 % |
| + tiros a puerta (30 %) | 0,9803 | 0,9910 | 356 | −11,1 % |
| + favoritos ×1,25 (sharpen) | 0,9780 | 0,9892 | 724 | −6,9 % |
| **Actual** (`config.yaml`, con ajustes por liga) | 0,9769 | 0,9891 | 653 | −7,9 % |
| Actual mezclada con Bet365 | 0,9584 | 0,9763 | – | – |
| Bet365 sin margen (referencia) | 0,9584 | 0,9763 | – | – |

Qué se saca:
- Cada mejora del modelo resta poco (≈ 0,003 de log loss en la prueba) y la distancia a Bet365 sigue en
  ≈ 1,3 pp. Ninguna variante gana dinero con la regla de «valor».
- La sobreconfianza con los favoritos se corrige con el `sharpen` (cuando el modelo dice 75 %, ganan el 73 %),
  salvo en la Bundesliga, que va sin él.
- **Mezcla con el mercado**: con las temporadas de elección, el mejor peso del modelo es 0 (todo Bet365); cualquier
  peso del modelo empeora el log loss (0,9592 con un 10 %). El modelo no aporta información que las cuotas no
  tengan ya, así que mezclar solo serviría para copiar a la casa y el «valor» dejaría de tener sentido.
  **No se cambia el modelo.**
