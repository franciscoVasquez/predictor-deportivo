# Predictor deportivo — LaLiga, Premier League, NBA y NFL

## Objetivo

Proyecto personal y pequeño: un modelo estadístico que calcula probabilidades para los próximos partidos de **LaLiga**, **Premier League** y (en una segunda fase) **NBA**, y las compara con las probabilidades implícitas en las cuotas de **Bet365**. Los resultados se publican como web estática en **GitHub Pages**, actualizada automáticamente con **GitHub Actions**.

No hay backend ni base de datos: todo se genera en la Action y se sirve como ficheros estáticos (JSON + HTML/JS).

> Proyecto de aprendizaje y curiosidad estadística, no una herramienta de apuestas. La web debe mostrar un aviso en ese sentido.

---

## Alcance por fases

### Fase 1 — Fútbol (LaLiga + Premier)
- Ingesta de datos históricos y próximos partidos desde football-data.co.uk.
- Modelo de goles (Poisson / Dixon-Coles) → probabilidades 1/X/2, más/menos 2.5, marcador más probable.
- Comparación con las cuotas de Bet365 (sin margen).
- Backtest de temporadas anteriores con métricas de calidad.
- Web estática con próximos partidos y rendimiento histórico.
- GitHub Action programada que lo actualiza todo.

### Fase 2 — NBA
- Fuente de resultados + fuente de cuotas (ver abajo).
- Modelo Elo (con ventaja de campo y ajuste por back-to-back) → probabilidad de victoria y diferencia de puntos esperada.
- Misma web, nueva pestaña.

### Fuera de alcance (por ahora)
- Scraping de Bet365 (va contra sus términos de uso; **no hacerlo**).
- Apuestas automáticas, cuentas de usuario, backend.

---

## Fuentes de datos

### Fútbol — football-data.co.uk (gratis, CSV)
- Resultados por temporada: `https://www.football-data.co.uk/mmz4281/{TEMPORADA}/{LIGA}.csv`
  - `{LIGA}`: `SP1` (LaLiga), `E0` (Premier League), `D1` (Bundesliga), `I1` (Serie A), `F1` (Ligue 1). Activar una liga = añadirla en `config.yaml` (`football.leagues`); la web saca sus pestañas de `docs/data/leagues.json`
  - `{TEMPORADA}`: dos dígitos de cada año, p. ej. `2526` para 2025/26, `2627` para 2026/27
- Próximos partidos con cuotas: `https://www.football-data.co.uk/fixtures.csv` (filtrar por `Div` = `SP1` / `E0` / `D1` / `I1` / `F1`)
- Columnas clave: `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`, `FTR`, cuotas Bet365 `B365H`, `B365D`, `B365A` (y de cierre `B365CH`, `B365CD`, `B365CA` si existen), más/menos 2.5 `B365>2.5`, `B365<2.5`.
- ⚠️ **Verificar primero**: descargar los CSV reales y confirmar las URLs, el formato de fecha y los nombres de columna antes de escribir el parser. Las columnas han cambiado entre temporadas.
- Árbitro de LaLiga: designaciones de `https://quienpita.com/designaciones/designaciones-arbitrales/` (salen la víspera; citar
  la fuente en la web) y registro versionado `data/football/referees_SP1.csv`. La Premier lo trae en la columna `Referee`.
- Usar al menos 3–5 temporadas para entrenar y hacer backtest.

### NBA (fase 2)
- Resultados: API de **balldontlie** (clave gratuita) como opción principal. `nba_api` (stats.nba.com) suele bloquear IPs de GitHub Actions, así que no usarlo en la Action.
- Cuotas: **The Odds API** (plan gratuito limitado). Comprobar si incluye Bet365 para la región elegida; si no, usar la casa europea disponible y dejarlo indicado en la web.
- Claves en **GitHub Secrets**, nunca en el repo.

### NFL
- `https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv` (nflverse, sin clave): resultados,
  calendario y cuotas en un solo CSV. No indica la casa: en la web es «Mercado», nunca Bet365 ni Pinnacle.
- Bajas: JSON de ESPN sin clave, filtradas por el % de jugadas (`snap_counts_{año}.csv` de nflverse).
- No gastar créditos de The Odds API en la NFL.

---

## Modelos

### Fútbol
1. **Base**: Poisson independiente con fuerza de ataque/defensa por equipo + ventaja de local.
2. **Mejora**: Dixon-Coles (corrección de marcadores bajos) con **ponderación temporal** (decaimiento exponencial, parámetro ξ a ajustar en el backtest).
3. **Cuotas de partidos anteriores** (`market_goals.py`, `model.market_weight`): la fuerza de cada equipo se ajusta un 85 % a los goles que
   esperaba de él el cierre de Bet365 en los partidos ya jugados. La cuota del partido que se predice **nunca** entra en el modelo.
4. Salida por partido: matriz de marcadores (0–10 × 0–10) → P(1), P(X), P(2), P(>2.5), marcador más probable, goles esperados.
5. Equipos recién ascendidos: prior razonable (p. ej. media de ascendidos en temporadas anteriores).

### NBA
- Elo con K-factor, ventaja de campo y regresión a la media entre temporadas; ajuste por back-to-back opcional.
- Convertir diferencia de Elo → probabilidad de victoria y diferencia de puntos esperada.

### NFL
- Las mismas clases que la NBA (`EloModel`, `PointsModel`) con los parámetros de `config.yaml` → `nfl`. Sede neutral
  sin ventaja de campo, extra por semana libre, resta por quarterback suplente, empate = medio punto en el Elo y fuera de las métricas.
- El modelo de puntos aprende también de las líneas de partidos anteriores (`points.market_weight`) y se mezcla a medias con el Elo.
- Parámetros: elegir con 2012-2019, medir en 2020-2026; un cambio se queda solo si mejora en los dos.
- La pestaña se oculta al acabar la Super Bowl (`season_active` en `predictions_NFL.json`) y vuelve con la temporada siguiente.

### Estilo de los equipos (`style.py` → `styles.json`)
- Ofensivo o defensivo por volumen de ataque, no por goles: remates, tiros a puerta y córners en fútbol; tiros de campo y
  canastas en la NBA (CSV diario de hoopR, `data/nba_boxscores.py`, sin clave). El dominio (ataque − concedido) **entra en el 1X2 del
  fútbol** (`model.style_weight`); en los goles y en la NBA es solo informativo. Umbrales en `config.yaml` → `style`; la web lo pinta en `js/style.js`.

### Probabilidades de la casa
- Probabilidad implícita = 1 / cuota; **eliminar el margen** (normalización proporcional como mínimo; opcionalmente el método de Shin).
- "Valor" = P_modelo − P_casa_sin_margen. Marcar partidos con diferencia > umbral configurable (p. ej. 5 pp) **y**
  P_modelo ≥ `odds.min_prob` (65 %): buena cuota y acierto probable, en todos los deportes y en la matriz.
- En las marcadas del 1X2 de fútbol el modelo exagera: la etiqueta enseña `hit_prob` = P_justa + `football_value.hit_weight` × valor.

---

## Evaluación (backtest)

Entrenamiento walk-forward: para cada jornada, entrenar solo con datos anteriores y predecir esa jornada.

Métricas a reportar, del modelo **y** de Bet365 como referencia:
- Log loss
- Brier score (multiclase)
- Curva de calibración
- ROI simulado con apuesta plana de 1 unidad en los partidos marcados como "valor" (solo informativo)

El listón realista es acercarse a Bet365, no superarlo. Documentar los resultados con honestidad en la web.

---

## Estructura del repo

```
.
├── CLAUDE.md
├── README.md
├── pyproject.toml            # o requirements.txt
├── config.yaml               # ligas, temporadas, umbral de valor, parámetros del modelo
├── src/predictor/
│   ├── data/
│   │   ├── football_data.py  # descarga + limpieza CSV
│   │   └── nba.py            # fase 2
│   ├── models/
│   │   ├── poisson.py
│   │   ├── dixon_coles.py
│   │   └── elo.py            # fase 2
│   ├── odds.py               # quitar margen, cálculo de valor
│   ├── backtest.py
│   └── export.py             # genera los JSON para la web
├── scripts/
│   └── run_pipeline.py       # punto de entrada: descarga → entrena → predice → exporta
├── data/                     # caché de CSV (en .gitignore salvo lo necesario)
├── tests/                    # pytest
├── docs/                     # raíz de GitHub Pages
│   ├── index.html
│   ├── app.js
│   ├── styles.css
│   └── data/
│       ├── predictions_SP1.json
│       ├── predictions_E0.json
│       └── backtest_summary.json
└── .github/workflows/
    ├── update.yml            # cron: ejecuta el pipeline y hace commit de docs/data
    └── tests.yml             # pytest en cada push/PR
```

---

## Formato de los JSON (borrador)

```json
{
  "league": "SP1",
  "generated_at": "2026-12-04T06:00:00Z",
  "model": "dixon-coles",
  "matches": [
    {
      "date": "2026-12-06",
      "home": "Real Betis",
      "away": "Sevilla",
      "model": { "home": 0.46, "draw": 0.27, "away": 0.27, "over25": 0.52,
                 "xg_home": 1.55, "xg_away": 1.10, "top_score": "1-1" },
      "bet365": { "odds": { "home": 2.20, "draw": 3.30, "away": 3.40 },
                  "fair_prob": { "home": 0.44, "draw": 0.29, "away": 0.28 } },
      "value": { "home": 0.02, "draw": -0.02, "away": -0.01 },
      "flag": null
    }
  ]
}
```

---

## Web (GitHub Pages)

- HTML + JS vanilla (sin build). Chart.js desde CDN para las gráficas.
- Pestañas: LaLiga · Premier · NBA (fase 2) · NFL · Combinadas · Rendimiento del modelo.
- Combinadas (`js/calc.js`): probabilidad conjunta y cuota mínima. Una apuesta por partido (dos del mismo están relacionadas y no se
  multiplican). Goles 1,5/2,5/3,5 salen de la matriz de marcadores (`over15`, `over25`, `over35`); en NBA y NFL, cualquier línea con la misma
  normal que `p_over` (`spread_sd`, `points.sd`): si cambia una, cambiar la otra. Fiabilidad: `lines_calibration` en `backtest_summary.json`.
- Tabla de próximos partidos: probabilidades del modelo vs Bet365, con los partidos de "valor" resaltados.
- Comparar cuotas (`js/prices.js`, fútbol y NBA). Fútbol: Bet365, Bwin, media y mejor del mercado (`prices` en el JSON, de `fixtures.csv`).
  Los picks marcados cuya cuota en Bet365 es menor que 1 / `hit_prob` (la mínima para no perder) llevan un aviso; qué se marca no cambia.
  NBA: `houses` en el JSON, las casas de `nba.odds.compare` (con Pinnacle, 10 como máximo: así cuestan lo mismo que una). Solo para comparar
  precios: el valor y el histórico de cuotas siguen siendo de Pinnacle, y puntos y hándicap se comparan con la misma línea.
- Página de rendimiento: métricas del backtest y gráfico de calibración.
- Responsive (se consultará desde el móvil).
- Aviso visible: proyecto estadístico, no asesoramiento de apuestas.
- Parones: si una liga no tiene partidos publicados, la web dice cuándo vuelve (`next` en `predictions_*.json`, `next_match.py`
  y `js/next.js`). La fecha sale del calendario de ESPN (fútbol), balldontlie (NBA) o nflverse (NFL); umbrales en `config.yaml` → `breaks`.
- Módulos ES nativos, sin build: `app.js` (entrada, navegación) importa `i18n.js` y `js/*.js` (`util.js`
  formatos y estado, `football.js`, `nba.js`, `nfl.js`, `vm.js`, `perf.js`, `today.js`, `status.js`...). Test de humo
  con Playwright en `tests/test_web_smoke.py` (abre cada pestaña con los JSON de `docs/data`).
- Caché: `index.html` carga `styles.css` y `app.js` con `?v=N`, y cada `import` lleva el mismo `?v=N`. Al cambiar cualquier fichero,
  subir `N` en todos a la vez: GitHub Pages deja que el navegador guarde los ficheros unos 10 minutos y, sin
  eso, puede juntar el `index.html` nuevo con un `app.js` viejo.
- Idiomas: español e inglés con un selector ES/EN en la cabecera (se guarda en `localStorage`; la primera vez,
  `navigator.language`, con el español por defecto). Todos los textos de interfaz viven en `docs/i18n.js`
  (`t("clave", ...)`), nunca fijos en los `.js` / `index.html`; los formatos (decimales, %, fechas con
  `es-ES` / `en-GB`) salen de los helpers de `js/util.js` según el idioma. Los datos de las fuentes (equipos,
  jugadores, lesiones) se muestran tal cual. Los estados del JSON (`VALOR`, `REVISAR`...) son claves en español
  y la web los traduce al pintarlos.
- «El porqué» de la matriz de valor lo monta la web (`whyText` en `js/vm.js`) a partir de los números de
  `value_matrix.json` y sus reglas, en el idioma activo. El campo `why` que sigue generando
  `value_matrix.py` (en español) queda para leer el JSON y para los tests; si cambia una de las dos frases,
  cambiar también la otra.

---

## GitHub Actions

- `update.yml`: cron dos veces por semana (p. ej. lunes y jueves 06:00 UTC) + `workflow_dispatch` manual. Pasos: setup Python → instalar dependencias → `python scripts/run_pipeline.py` → commit de `docs/data/` solo si hay cambios.
- `tests.yml`: pytest en push y PR.
- Permisos mínimos (`contents: write` solo en `update.yml`).
- GitHub Pages servido desde `/docs` en `main`.

---

## Stack y convenciones

- Python 3.12, pandas, numpy, scipy (optimización del modelo), pyyaml, requests, pytest.
- Código tipado, funciones pequeñas y testeables; parámetros en `config.yaml`, nada hardcodeado.
- Normalizar nombres de equipos (mapa en config) para cruzar fuentes.
- Logs claros en el pipeline: si falla una fuente, que la Action falle con un mensaje entendible.

---

## Cómo empezar (instrucciones para Claude Code)

1. **Explorar las fuentes antes de programar**: descargar `SP1.csv` y `E0.csv` de las últimas temporadas y `fixtures.csv`, inspeccionar columnas y formatos, y resumir lo que hay.
2. Crear la estructura del repo y `config.yaml`.
3. Implementar la ingesta de fútbol + tests.
4. Implementar Poisson → backtest → Dixon-Coles con decaimiento temporal → comparar métricas.
5. Quitar el margen de las cuotas y calcular el valor.
6. Exportar los JSON y construir la web; probar en local con `python -m http.server -d docs`.
7. Workflows de GitHub Actions y activar Pages.
8. Fase 2: NBA.

Ir paso a paso, ejecutando y verificando cada parte con datos reales antes de pasar a la siguiente.
