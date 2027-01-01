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

El Dixon-Coles del fútbol no se ajusta solo a los goles. Un 85 % del objetivo (`model.market_weight`) son los goles que
Bet365 esperaba de cada equipo en sus partidos **anteriores**, sacados de las cuotas de cierre
(`src/predictor/market_goals.py`), y el 15 % restante lo que pasó: 70 % goles y 30 % tiros a puerta por la conversión
media. La cuota del partido que se predice no entra nunca. Elegido con 2023-25, baja el log loss 1X2 de 0,9747 a 0,9643;
fuera de esa muestra, de 0,9825 a 0,9774 en 2025-27 (Bet365 0,9737) y de 0,9896 a 0,9835 en 2021-23 (0,9779). Esas
cifras incluyen la corrección de empates de Dixon-Coles fija (`model.rho`): con tan poca memoria, ajustarla era ruido. El
precio es que el modelo ya no es una opinión independiente de la casa y marca menos «valor» (detalle en `config.yaml` → `model`).

El 1X2 cuenta también el **juego ofensivo** (`model.style_weight`): lo que ataca cada equipo menos lo que le atacan en
remates, tiros a puerta y córners, descontando a los rivales (`src/predictor/style.py`). Elegido con 2023-25 y medido en
2025-27, antes de usar las cuotas de partidos anteriores bajaba el log loss 1X2 de 0,9871 a 0,9831; ahora pesa menos (0,25), porque
esas cuotas ya recogen casi todo. El más/menos 2,5 y la NBA no mejoran con él.

Un partido se marca como **«valor»** si se cumplen las dos cosas: la cuota es mejor de lo que le corresponde (en fútbol, el
modelo da al favorito de Bet365 más de 3 puntos que la casa sin margen; 5 en la NBA y 10 en la NFL) y es probable
acertar (el modelo le da al menos un 65 %, `odds.min_prob`). En el backtest de fútbol 2023-27, las 328 marcadas en
1X2 aciertan el 70 % (ROI −1,8 %: −7,3 % en 2023-25 y +6,7 % en 2025-27); el modelo anterior a enero de 2027 marcaba 622, con un
70 % y +0,7 %. Son diferencias dentro del ruido: ninguna versión gana dinero con claridad. En
esas marcadas el modelo exagera (dice un 75 %), así que la etiqueta de las tarjetas de fútbol enseña la probabilidad
corregida, `odds.football_value.hit_weight`: la de Bet365 sin margen más un 10 % de la diferencia con el modelo. Queda en
torno al 68 %, casi la de la casa: «valor» no quiere decir rentable. No cambia qué partidos se marcan. La
probabilidad ya incluye las bajas donde hay fuente (Premier, NBA y el quarterback en la NFL). El árbitro no cuenta: no se
ha encontrado efecto en los goles.

Las tarjetas de fútbol comparan la cuota de Bet365 con Bwin, la media y la mejor del mercado (`prices`, columnas `BW*`,
`Avg*` y `Max*` de `fixtures.csv`; `docs/js/prices.js`) y avisan si un pick marcado no llega a la cuota mínima para no
perder a la larga (1 / probabilidad de acertar). En las 622 marcadas de 2023-27, Bet365 llega en el 4 % y la mejor cuota
en el 80 %. Con la mejor cuota el ROI pasa de +0,7 % a +3,3 % (± 2,8, dentro del ruido). El aviso sirve para no aceptar
un mal precio, no para elegir picks: los que no llegaban no acertaron menos.

Las de la **NBA** comparan Pinnacle con otras casas (`nba.odds.compare`: William Hill, 888sport, Betsson, Winamax...) y dicen la cuota
mínima del pick marcado. Se piden en la misma consulta a The Odds API: hasta 10 casas cuestan lo mismo que una. Bet365 no
está en la API. Puntos y hándicap solo se comparan entre casas con la misma línea. El valor se sigue calculando contra Pinnacle.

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
extra para quien llega de la semana libre y una resta para quien juega con un quarterback suplente. El modelo de
puntos se ajusta un 85 % a lo que esperaba el mercado de cada equipo en sus partidos anteriores (`points.market_weight`, la
misma idea que en el fútbol) y la diferencia esperada es mitad suya y mitad del Elo. Los
parámetros se eligieron con 2012-2019 y se miden en 2020-2026 (1.927 partidos): log loss 0,6245 (0,6285 con el Elo solo) frente a
0,6064 del mercado; las 110 marcadas dan un ROI de +3,6 %, dentro del ruido. Para repetir la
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

La pestaña **Combinadas** (`docs/js/calc.js`) calcula la probabilidad conjunta de apuestas de partidos distintos, su cuota
justa y la cuota mínima que compensa (3 % de margen por selección). Incluye más/menos 1,5, 2,5 y 3,5 goles y cualquier
hándicap o total de la NBA y la NFL. Solo admite una apuesta por partido, porque dos del mismo están relacionadas.

La pestaña **Matriz de valor** (`docs/data/value_matrix.json`, `src/predictor/value_matrix.py`) se calcula
de forma determinista en el pipeline: más/menos 2,5 goles del Dixon-Coles frente a Bet365 sin margen (EV,
estado VALOR / POCO PROBABLE / REVISAR / SIN VALOR y stake de 1/4 de Kelly con tope, reglas en `config.yaml` →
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

`python scripts/compare_variants.py` (unos 2 minutos) prueba cada variante con el backtest walk-forward de las
cinco ligas. Se elige con 2023-24 y 2024-25 y se mide en 2025-26 y 2026-27, que no se usan para elegir nada
(2 516 partidos de prueba). Log loss 1X2 (más bajo es mejor); «valor» = regla de la web (favorito de Bet365,
más de 3 pp y al menos un 65 % de probabilidad), apuesta plana de 1 unidad. Resultados del 1-ene-2027:

| Variante | Log loss 2023-25 (elección) | Log loss 2025-27 (prueba) | Apuestas «valor» 2025-27 | ROI 2025-27 |
|---|---|---|---|---|
| Poisson simple, sin decaimiento | 0,9859 | 0,9898 | 104 | −4,3 % |
| Dixon-Coles, sin decaimiento | 0,9845 | 0,9895 | 96 | −4,6 % |
| Dixon-Coles + decaimiento (ξ 0,002) | 0,9793 | 0,9901 | 61 | −15,4 % |
| + tiros a puerta (30 %) | 0,9803 | 0,9890 | 26 | −18,7 % |
| + favoritos ×1,25 (sharpen) | 0,9780 | 0,9867 | 198 | −1,8 % |
| + juego ofensivo (modelo hasta el 1-ene-2027) | 0,9762 | 0,9828 | 282 | +5,1 % |
| + cuotas de partidos anteriores, sin fijar ρ | 0,9664 | 0,9803 | 146 | +5,9 % |
| **Actual** (cuotas de partidos anteriores y ρ fija) | 0,9643 | 0,9774 | 128 | +6,7 % |
| Actual mezclada con Bet365 | 0,9584 | 0,9737 | – | – |
| Bet365 sin margen (referencia) | 0,9584 | 0,9737 | – | – |

Qué se saca:
- Las dos mayores mejoras en la prueba son el juego ofensivo (0,0039 de log loss) y las cuotas de partidos anteriores
  con la corrección de empates fija (0,0054). La distancia a Bet365 queda en ≈ 0,4 pp. Con 128 apuestas, el ROI no demuestra que se gane dinero.
- La sobreconfianza con los favoritos se corregía con el `sharpen`; con las cuotas de partidos anteriores ya no hace falta
  (cuando el modelo dice 74 %, ganan el 75 %).
- **Mezcla con el mercado**: con las temporadas de elección, el mejor peso del modelo es 0 (todo Bet365); cualquier
  peso del modelo empeora el log loss (0,9586 con un 10 %). El modelo no aporta información que las cuotas no
  tengan ya, así que mezclar solo serviría para copiar a la casa y el «valor» dejaría de tener sentido.
  Por eso no se mezcla con la cuota del propio partido; las de partidos anteriores sí entran, como un dato más de cada equipo.
