// Textos de la interfaz en español e inglés. Sin librerías: t("clave", ...args) devuelve el texto del idioma
// activo; las entradas que dependen de datos son funciones. Los formatos (decimales, %, fechas) están en app.js
// (js/util.js: pct, dec, num...); estas funciones solo reciben los valores ya formateados.
// Los datos (equipos, jugadores, lesiones de FPL/ESPN) se muestran tal como llegan de las fuentes.

export const LANGS = { es: "es-ES", en: "en-GB" };

export const I18N = {
  es: {
    // ---------------------------------------------------------------- página fija (index.html)
    "doc.title": "Predictor deportivo · fútbol europeo, NBA y NFL",
    "doc.description": "Modelos estadísticos para LaLiga, Premier League, Bundesliga, Serie A y Ligue 1 (Dixon-Coles frente a Bet365), NBA (Elo frente a Pinnacle) y NFL (Elo frente al mercado), comparados con las probabilidades sin margen de las casas.",
    "head.title": "Predictor deportivo",
    "head.subtitle": "Modelos estadísticos frente a las cuotas sin margen de las casas (Bet365 en fútbol, Pinnacle en la NBA, línea del mercado en la NFL)",
    "head.summaryLabel": "Resumen de los próximos días",
    "head.notice": `<strong>Aviso:</strong> proyecto de aprendizaje y curiosidad estadística.
      No es asesoramiento de apuestas. El modelo acierta menos que las casas de apuestas.`,
    "head.langLabel": "Idioma",
    "tabs.label": "Secciones",
    "tabs.hoy": "Hoy",
    "tabs.vm": "Matriz de valor",
    "tabs.perf": "Rendimiento",
    "foot.sources": `Datos: <a href="https://www.football-data.co.uk/" rel="noopener">football-data.co.uk</a> (fútbol),
      <a href="https://www.balldontlie.io/" rel="noopener">balldontlie</a> y
      <a href="https://the-odds-api.com/" rel="noopener">The Odds API</a> (NBA), y
      <a href="https://github.com/nflverse/nfldata" rel="noopener">nflverse</a> (NFL).
      Modelos: Dixon-Coles con decaimiento temporal (fútbol) y Elo (NBA y NFL). Código en
      <a href="https://github.com/franciscoVasquez/predictor-deportivo" rel="noopener">GitHub</a>.`,
    "foot.updated": (when) => `Actualizado: ${when}`,
    "status.title": "Estado de las fuentes",
    "status.names": {},   // en español se usan los nombres de config.yaml (status.sources)
    "status.allOk": "todas al día",
    "status.issues": (n) => (n === 1 ? "1 con problemas" : `${n} con problemas`),
    "status.level": { green: "al día", amber: "con retraso", red: "sin datos" },
    "status.never": "sin ninguna descarga correcta",
    "status.lastOk": (ago) => `última descarga correcta ${ago}`,
    "status.lastFailed": (err) => `la última consulta falló: ${err}`,
    "status.lag": (msg) => `va con retraso: ${msg}`,
    "status.credits": (n) => `quedan ${n} créditos este mes`,
    "status.help": (warn, alert) => `Ámbar: la última consulta falló, la fuente va con retraso o pasan más de ${warn} h sin datos. Rojo: más de ${alert} h; se abre una alerta automática en GitHub.`,

    // ---------------------------------------------------------------- comunes
    "side.home": "local",
    "side.away": "visitante",
    "legend.home": "Local",
    "legend.draw": "Empate",
    "legend.away": "Visitante",
    "legend.home1": "1 local",
    "legend.drawX": "X empate",
    "legend.away2": "2 visitante",
    "legend.localTime": "Horas en tu zona horaria",
    "model": "Modelo",
    "and": "y",
    "loadError": (what) => `No se han podido cargar los datos de ${what}.`,
    "theNBA": "la NBA",
    "perfLink": `<a href="#perf">Rendimiento</a>`,
    "hoverHint": "Pasa el ratón (o mantén pulsado) sobre un jugador para ver el detalle.",
    "lastResults": "Últimos resultados",
    "th.date": "Fecha",
    "th.match": "Partido",
    "th.result": "Resultado",
    "th.season": "Temporada",
    "th.matches": "Partidos",
    "th.status": "Estado",
    "th.hits": "Aciertos",
    "th.flat": "plano",
    "seasonsRange": (a, b) => `Temporadas ${a} a ${b} (la última, en curso).`,
    "oddsSince": (date) => `desde el ${date}`,
    "oddsFromNow": "a partir de ahora",
    "unitBets": (n, profit, hits) => `${n} apuestas de 1 unidad · ${hits ? `${hits} de aciertos · ` : ""}${profit} u.`,
    "lowerBetter": "(menor es mejor)",
    "random": "azar",

    // ---------------------------------------------------------------- fútbol: tarjetas
    "card.badgeTitle": (v) => `El modelo da ${v} más que Bet365 sin margen`,
    "card.badge": (o, v, p) => `Valor en ${o}: ${p} (${v})`,
    "card.badgeHit": (o, p) => `Valor en ${o}: acierta el ${p}`,
    "card.badgeHitTitle": (hit, model, house) => `El modelo da un ${model} y Bet365 sin margen un ${house}. En partidos así el modelo suele exagerar: lo que se acierta de verdad ronda el ${hit}`,
    "card.diff": "Modelo − Bet365:",
    "card.noOdds": "Sin cuotas de Bet365 para este partido.",
    "card.xg": "Goles esp.",
    "card.topScore": "Marcador",
    "card.over25": (line) => `Más de ${line}`,
    "card.goalImpactTitle": "Parte de los goles esperados del equipo que el modelo resta por esta baja",
    "card.goalImpact": (v) => `−${v} goles`,
    "card.raw": (probs, goals, lost) => `Sin bajas: ${probs} · goles ${goals} · ${lost
      ? `bajas: ${lost} de los goles esperados` : "sin bajas que cuenten"}`,

    // ---------------------------------------------------------------- comparar cuotas
    "price.title": "Comparar cuotas",
    "price.avg": "Media",
    "price.best": "Mejor",
    "price.goals": (over, line) => `${over ? "Más" : "Menos"} de ${line}`,
    "price.tag": (pick, min) => `${pick}: por debajo de la mínima (${min})`,
    "price.ok": (pick, b365, min) => `<b>${pick}: llega a la mínima.</b> Bet365 paga ${b365} y hace falta ${min} para no perder a la larga.`,
    "price.other": (pick, b365, min, best) => `<b>${pick}: en Bet365 no llega a la mínima.</b> Paga ${b365} y hace falta ${min} para no perder a la larga. La mejor cuota del mercado es ${best}.`,
    "price.low": (pick, b365, min, best, compared) => `<b>${pick}: no llega a la mínima.</b> Hace falta ${min} para no perder a la larga. Bet365 paga ${b365}${compared ? ` y la mejor cuota del mercado es ${best}` : ""}.`,
    "price.raw": " En los goles se usa la probabilidad del modelo sin corregir, que suele ser optimista.",
    "price.points": (over, line) => `${over ? "Más" : "Menos"} de ${line}`,
    "price.nba.win": "Ganador",
    "price.nba.total": "Puntos",
    "price.nba.spread": "Hándicap",
    "price.nba.ok": (pick, min, best, house) => `<b>${pick}: la cuota mínima es ${min}.</b> La que más paga de la lista es ${house}, a ${best}. Bet365 no está en ella: si te paga menos de ${min}, pierdes a la larga aunque la probabilidad del modelo sea correcta.`,
    "price.nba.low": (pick, min, best, house) => `<b>${pick}: ninguna casa llega a la mínima.</b> Hace falta ${min} para no perder a la larga y la que más paga es ${house}, a ${best}.`,
    "price.nba.note": "Cuotas de The Odds API. En verde, la mejor de cada columna; en pequeño, la línea de las casas que tienen otra. Pueden haber cambiado, y algunas son de la web de la casa en otro país: compruébala antes de apostar. La mínima usa la probabilidad del modelo sin corregir, que puede ser optimista.",
    "price.note": "Cuotas recogidas por football-data.co.uk. Pueden haber cambiado, y la mejor puede ser de una casa que no opera en España: compruébala antes de apostar.",

    // ---------------------------------------------------------------- forma reciente
    "form.letter": { W: "V", D: "E", L: "D" },
    "form.result": { W: "victoria", D: "empate", L: "derrota" },
    "form.possession": (v) => `posesión ${v}`,
    "form.shots": (n, on) => `tiros ${n}${on != null ? ` (${on} a puerta)` : ""}`,
    "form.corners": (n) => `córners ${n}`,
    "form.venue": { H: "en casa", A: "fuera" },
    "form.noData": "sin datos",
    "form.rows": ["Posesión", "Tiros", "A puerta", "Tiros recibidos", "Córners", "Goles a favor", "Goles en contra"],
    "form.lastN": (n) => `Últimos ${n} partidos`,
    "form.avg": "Media por partido",
    "form.home": "Local",
    "form.away": "Visit.",
    "form.short": "forma",
    // ---------------------------------------------------------------- árbitros
    "ref.title": (name) => `Árbitro: ${name}`,
    "ref.style": { strict: "Estricto", lenient: "Deja jugar", average: "En la media", fouls_not_cards: "Muchas faltas, pocas tarjetas", cards_not_fouls: "Pocas faltas, muchas tarjetas", new: "Pocos partidos" },
    "ref.styleTitle": "Faltas y tarjetas que pita frente a lo esperado por los equipos que ha arbitrado",
    "ref.matches": (n) => `${n} partidos`,
    "ref.avg": "Su media",
    "ref.expected": "Este partido",
    "ref.rows": ["Faltas", "Tarjetas"],

    // ---------------------------------------------------------------- fútbol: últimos resultados
    "recent.empty": "Todavía no hay partidos de esta temporada evaluados.",
    "recent.pModel": "P. modelo",
    "recent.pBet365": "P. Bet365*",
    "recent.topScore": "Marcador previsto",
    "recent.until": (date) => `Resultados hasta el <b>${date}</b>. football-data.co.uk publica los resultados con
      unos días de retraso; la web los recoge en la siguiente actualización diaria.`,
    "recent.untilProv": (date, n) => `Resultados oficiales hasta el <b>${date}</b>. football-data.co.uk publica los
      resultados con unos días de retraso; mientras tanto, los ${n} partidos marcados como <i>provisional</i> llevan
      el marcador de ESPN, con la predicción y las cuotas previas al partido. Se sustituyen solos por los oficiales.`,
    "recent.prov": "provisional",
    "recent.provTitle": "Marcador de ESPN: football-data.co.uk aún no ha publicado este resultado",
    "recent.note": `P. = probabilidad que cada uno daba al resultado que se produjo (en verde, quien le daba más).
      Predicciones hechas solo con datos anteriores a cada jornada.`,

    // ---------------------------------------------------------------- fútbol: pestaña de liga
    "league.title": (name) => `Próximos partidos de ${name}`,
    "league.noMatches": `No hay próximos partidos publicados todavía. football-data.co.uk publica cada jornada
      con unos días de antelación; la web se actualiza automáticamente.`,
    "legend.bet365": "* Bet365 sin margen",
    "league.flagged": (thr, fav, min, usesStyle, hasInjuries, corrected) => fav
      ? `<b>Valor</b>: el modelo da al favorito de Bet365 más de ${thr} puntos por encima de la casa${min
          ? ` y, además, al menos un ${min} de probabilidad: no basta con que la cuota sea buena` : ""}.
        ${usesStyle ? `Esa probabilidad ya cuenta el juego ofensivo de los dos equipos (remates, tiros a puerta y
        córners, a favor y en contra)${hasInjuries ? " y las bajas" : ""}. El árbitro no cuenta: no se ha encontrado efecto en los goles.` : ""}
        ${corrected ? `La etiqueta enseña la probabilidad de acertar corregida con el backtest, porque en estos partidos el modelo
        exagera; queda muy cerca de la de Bet365, así que «valor» no quiere decir que la apuesta sea rentable.` : ""}
        Ninguna regla ha ganado dinero con claridad en el backtest (ver <a href="#perf">Rendimiento</a>).`
      : `Se marcan los partidos en los que el modelo da a un resultado más de
        ${thr} puntos por encima de Bet365. En el backtest, apostar a esas diferencias
        ha dado pérdidas: casi siempre acierta la casa (ver <a href="#perf">Rendimiento</a>).`,
    "league.injuries": (src) => `<b>Bajas</b>: lesionados, sancionados y dudosos (con su probabilidad de jugar) según
      ${src}. Pasa el ratón (o mantén pulsado) sobre un jugador para ver el detalle.`,
    "league.injuriesFailed": "No se han podido descargar las bajas en esta actualización: el modelo va sin ajustar.",
    "league.injuriesNone": "Las bajas solo están disponibles para la Premier: no hay fuente gratuita para esta liga.",
    "league.form": (src) => `<b>Últimos partidos</b>: resultados (V/E/D, el más reciente a la izquierda) y medias de posesión,
      tiros y córners en los partidos de liga, según ${src}. Pasa el ratón (o mantén
      pulsado) sobre cada letra para ver el partido. Son informativos: el modelo no los usa.`,
    "league.formFailed": "No se han podido descargar los últimos partidos en esta actualización.",
    "league.referees": (src, corners) => `<b>Árbitro</b>: sus faltas y tarjetas (amarillas y rojas) por partido en la liga y las que se esperan en
      este, según los equipos y él. ${corners ? "También ajusta un poco los córners esperados (menos con los que pitan más faltas), pero no los goles." : "No cambia los goles ni los córners."}${src ? ` Designaciones: ${src}.` : ""}`,
    "league.adjNone": "Son informativas: el modelo no las tiene en cuenta en esta actualización.",
    "league.adj": (a) => `<b>Modelo</b> = Dixon-Coles ajustado por bajas: cada baja resta a los goles esperados de su equipo
      ${a.scale} × su parte de los xG + xA del equipo en la temporada (que ya pesa los minutos
      jugados: si apenas ha jugado, su ausencia ya está en el modelo) × la probabilidad de que no juegue${a.keepTotal
        ? ". Se conserva el total de goles del partido: las bajas cambian quién domina, no cuántos goles hay" : ""}.
      Porteros y defensas cuentan solo por su aporte en ataque. Es una aproximación: no sabe de rotaciones ni de
      quién sustituye a quién.${a.gap ? ` Hoy, en ${a.gap.matches} partido${a.gap.matches === 1 ? "" : "s"} con cuota, el modelo con
      bajas queda a ${a.gap.withInj} pp de media de Bet365 (1X2), frente a ${a.gap.without} pp
      sin bajas.` : ""} Los parámetros se eligieron acercándose al mercado, no a resultados; si mejora de verdad se
      verá en <a href="#perf">Rendimiento</a>.`,

    // ---------------------------------------------------------------- bajas
    "inj.title": "Bajas",
    "inj.none": "sin bajas",
    "inj.status": { "Out": "baja", "Suspended": "sancionado", "Injured Reserve": "lesionado (IR)", "Day-To-Day": "en duda", "Doubtful": "dudoso", "Questionable": "en duda" },
    "inj.return": (d) => `Vuelta estimada: ${d}`,
    "inj.pointsTitle": "Puntos que el modelo resta al equipo por esta baja",
    "inj.points": (v) => `−${v} pts`,

    // ---------------------------------------------------------------- NBA
    "nba.barLabel": (h, a) => `Local ${h}, visitante ${a}`,
    "nba.badgeTitle": (v) => `El modelo da ${v} más que Pinnacle sin margen`,
    "nba.badge": (side, v, p) => `Valor en ${side}: ${p} (${v})`,
    "nba.diff": (model) => `${model} − Pinnacle:`,
    "nba.odds": (h, a) => `(cuotas ${h} / ${a})`,
    "nba.noOdds": "Sin cuotas de Pinnacle para este partido todavía.",
    "nba.eloOnly": (home, lost) => `Sin bajas: local ${home} · ${lost ? `bajas: ${lost}` : "sin bajas que cuenten"}`,
    "nba.lostPts": (v, team) => `−${v} pts ${team}`,
    "nba.playoffs": "playoffs",
    "nba.spreadTitle": "Diferencia de puntos esperada",
    "nba.spread": "Dif. esperada",
    "nba.eloTitle": "Elo local – visitante",
    "nba.b2bTitle": "Equipos que jugaron el día anterior",
    "nba.no": "no",
    "nba.recentEmpty": "Todavía no hay partidos de esta temporada.",
    "nba.pElo": "P. Elo",
    "nba.pPinnacle": "P. Pinnacle*",
    "nba.spreadPred": "Dif. prevista",
    "nba.spreadReal": "Dif. real",
    "nba.recentNote": `P. = probabilidad que cada uno daba al ganador (en verde, quien le daba más).
      Diferencias de puntos desde el punto de vista del local. El Elo de cada partido se calcula solo con los
      resultados anteriores.`,
    "nba.adjFailed": "El Elo no se ha podido ajustar por bajas en esta actualización.",
    "nba.adj": (a) => `<b>Modelo</b> = Elo y modelo de puntos, ajustados por bajas: cada jugador de baja resta
      ${a.ppgs} puntos por cada punto de Game Score (estadísticas de ${a.source}) por
      encima de un suplente (${a.repl}), según la probabilidad de que no juegue y la parte de la
      temporada que ha jugado: si apenas ha jugado, su ausencia ya está en el Elo. Es una aproximación: no sabe de
      rotaciones ni de quién sustituye a quién.${a.offense ? ` Las bajas también restan puntos: el ${a.offense} de lo que cuesta cada una son puntos que su equipo deja de anotar y el resto, puntos de más del rival, así que el total esperado baja.` : ""}${a.gap ? ` Hoy, en ${a.gap.games} partidos con cuota, el ajuste deja al modelo
      a ${a.gap.withInj} pp de media de Pinnacle, frente a ${a.gap.without} pp del Elo solo.` : ""}
      Esos parámetros se eligieron acercándose al mercado; si mejoran de verdad se verá en
      <a href="#perf">Rendimiento</a> cuando haya partidos jugados con bajas registradas.`,
    "nba.pts": "Puntos esp.",
    "nba.ptsTitle": "Puntos esperados de cada equipo (local – visitante): total del modelo de puntos repartido con la diferencia esperada del modelo",
    "nba.total": "Total esp.",
    "nba.totalNoInj": (v) => `sin bajas ${v}`,
    "nba.totalTitle": (sd) => `Puntos totales esperados (modelo de ataque y defensa por equipo). Desviación típica ≈ ${sd} puntos`,
    "nba.over": (line) => `Más de ${line}`,
    "nba.overTitle": "Probabilidad del modelo de que se supere la línea de puntos totales de Pinnacle (y Pinnacle sin margen)",
    "nba.line": "Línea",
    "nba.noLine": "sin cuota",
    "nba.totalPred": "Total prev.",
    "nba.totalReal": "Total real",
    "nba.pointsNote": (days) => `<b>Puntos esperados</b>: como los goles del fútbol, cada equipo tiene una fuerza de ataque y otra de
      defensa (más la ventaja de local y el back-to-back), ajustadas con sus partidos de los últimos ${days ?? 730} días;
      los recientes pesan más. De ahí sale el <b>total</b>; el reparto entre los dos equipos usa la diferencia esperada del
      modelo (Elo mezclado con este modelo de puntos, con bajas), la misma que da la probabilidad de victoria. <b>Más de</b>: probabilidad de pasar la línea de puntos totales de
      Pinnacle, con una normal de la desviación típica de los errores pasados del modelo.`,
    "nba.title": "Próximos partidos de la NBA",
    "next.break": (name, when) => `<b>${name}</b> está de parón: vuelve el ${when}.`,
    "next.match": (name, when) => `<b>${name}</b>: próximo partido el ${when}.`,
    "next.soon": "Los pronósticos aparecerán aquí en cuanto se publiquen los partidos.",
    "next.title": "Ligas sin partidos publicados todavía",
    "next.itemBreak": (name, when) => `<b>${name}</b> vuelve el ${when}`,
    "next.itemMatch": (name, when) => `<b>${name}</b> juega el ${when}`,
    "nba.noMatches": "No hay partidos de la NBA en los próximos días.",
    "nba.reference": (since) => `La referencia es <b>Pinnacle</b> sin margen: Bet365 no está disponible para la NBA en
      The Odds API. No hay cuotas históricas gratuitas, así que la comparación con Pinnacle solo cubre los
      partidos con cuotas guardadas ${since}.`,
    "legend.pinnacle": "* Pinnacle sin margen",
    "nba.flagged": (thr, b2b, min) => `<b>Valor</b>: el modelo da a un equipo más de
      ${thr} puntos por encima de Pinnacle${min ? ` y al menos un ${min} de probabilidad de ganar` : ""}. Pinnacle es de las casas más afinadas: lo
      normal es que la diferencia sea un error del modelo (lesiones, descansos, rotaciones), no una oportunidad.
      También se resaltan los que la <a href="#vm">matriz de valor</a> marca como VALOR o REVISAR.
      <b>Dif. esperada</b>: puntos por los que se espera que gane el favorito. <b>Back-to-back</b>: equipo que jugó
      el día anterior (el Elo le resta ${b2b} puntos).`,
    "nba.injuries": (src, updated) => `<b>Bajas</b>: lesionados y descansos según ${src}${updated
      ? ` (actualizado ${updated})` : ""}. Pasa el ratón (o mantén pulsado) sobre
      un jugador para ver el detalle.`,
    "nba.injuriesFailed": "No se han podido descargar las bajas en esta actualización.",

    // ---------------------------------------------------------------- matriz de valor
    "status": { "VALOR": "VALOR", "REVISAR": "REVISAR", "SIN VALOR": "SIN VALOR", "POCO PROBABLE": "POCO PROBABLE", "SIN DATOS": "SIN DATOS", "SIN CUOTA": "SIN CUOTA" },
    "vm.side": { over: "Más de", under: "Menos de" },
    "vm.overUnder": "Más/menos",
    "vm.over": "más",
    "vm.margin": (m) => `margen ${m}`,
    "vm.noMatches": `No hay próximos partidos publicados todavía. football-data.co.uk
      publica cada jornada con unos días de antelación.`,
    "vm.th.market": "Mercado",
    "vm.th.line": "Línea",
    "vm.th.odds": (b) => `Cuota (${b})`,
    "vm.th.projection": "Proyección",
    "vm.th.projSub": "modelo / xG",
    "vm.th.pModel": "P. modelo",
    "vm.th.pFair": "P. justa mercado",
    "vm.th.ev": "EV",
    "vm.th.stake": "Stake",
    "vm.th.winner": "Ganador",
    "vm.th.spread": "Dif. esperada",
    "vm.th.spreadSub": "favorito del Elo, puntos",
    "vm.th.projCorners": "local + visitante",
    "vm.th.pOver": "P. más",
    "vm.th.pUnder": "P. menos",
    "vm.b2b": (teams) => `2.º día seguido: ${teams}`,
    "vm.favourite": "favorito",
    "vm.nbaHistTitle": (b) => `NBA · ganador frente a ${b}`,
    "vm.nbaHistNote": (n, since) => `Solo ${n} partidos terminados con cuotas guardadas${since
      ? ` (desde el ${since})` : ""}: no hay cuotas históricas gratis de la NBA, así que este
      historial empieza cuando el proyecto empezó a guardarlas. Con tan pocos partidos las cifras son puro ruido y no
      dicen nada todavía sobre si las señales funcionan; irán ganando sentido con los meses.`,
    "vm.whyTitle": "El porqué",
    "vm.whyWins": (team) => `gana ${team}`,
    "vm.whyNone": "Ningún partido cumple ahora las condiciones de VALOR.",
    "vm.reviewTitle": "¿Qué significa REVISAR?",
    "vm.reviewText": `Cuando el modelo se separa del mercado más de 12 puntos, o da más de un 75 % a algo que el
      mercado deja por debajo del 65 %, lo más probable es que al modelo le falte información (bajas, rotaciones,
      motivación, el tiempo…) que la casa sí tiene. En la NBA pasa a menudo: el Elo no sabe quién está lesionado ni
      quién descansa. No se propone stake: hay que mirar qué pasa antes de fiarse.`,
    "vm.historyTitle": "Historial",
    "vm.historyEmpty": "Todavía no hay historial calculado.",
    "vm.historyBacktest": (range) => `Historial (backtest ${range})`,
    "vm.range": (a, b) => `${a} a ${b}`,
    "vm.historyText1": (v, u, review) => `Cada partido del backtest de fútbol con cuotas de más/menos 2,5 se ha clasificado con las mismas
      reglas que la tabla, con predicciones hechas solo con datos anteriores a cada jornada y apostando 1 unidad al
      lado elegido. Los picks VALOR aciertan un ${v.hits} (ROI ${v.roi})${u ? ` y los POCO PROBABLE, un ${u.hits} (ROI ${u.roi})` : ""}.
      Exigir probabilidad sube los aciertos, pero no demuestra beneficios: con esta muestra, un ROI de unos pocos puntos es azar.
      ${review != null ? `Los REVISAR salen en positivo, pero son solo ${review} picks: con esa muestra el resultado es
      compatible con el azar y no conviene leer nada en él.` : ""}`,
    "vm.historyText2": (llModel, llB365, roi, bets) => `En el backtest el modelo queda algo por detrás de Bet365 en más/menos 2,5 (log loss ${llModel} frente a
      ${llB365}; más bajo es mejor), y las "valuebets" de 1X2 dieron un ROI de
      ${roi}${bets != null ? ` en ${bets} apuestas` : ""}. Cuando el modelo se separa mucho de la casa,
      casi siempre se equivoca el modelo.`,
    "vm.cornersTitle": "¿Funciona la proyección de córners?",
    "vm.th.league": "Liga",
    "vm.th.llNB": "Log loss BN",
    "vm.th.base": "Frecuencia base",
    "vm.th.dispersion": "Dispersión r",
    "vm.th.meanPred": "Media prevista / real",
    "vm.cornersText": (line) => `Backtest walk-forward de P(más de ${line} córners): cada semana se proyecta solo
      con partidos anteriores. Se compara con la frecuencia base (el porcentaje de partidos con más de ${line} en
      temporadas anteriores) y con una Poisson de la misma media; más bajo es mejor. La mejora es pequeña o nula:
      la proyección apenas añade información a "lo normal en la liga". La dispersión r alta (varianza = μ + μ²/r)
      indica que los córners totales están cerca de una Poisson una vez se conoce la media. Para que la proyección
      no empeore a la frecuencia base hay que encoger mucho los factores de cada equipo hacia la media; esos
      parámetros se eligieron con este mismo backtest, así que las cifras son algo optimistas.
      No hay cuotas de córners en la fuente, así que aquí no se calcula valor (SIN CUOTA).`,
    "vm.loadError": "No se ha podido cargar la matriz de valor.",
    "vm.th.projPts": "total (local – visitante)",
    "vm.nbaTotalsTitle": "NBA · puntos totales (más/menos)",
    "vm.nbaTotalsNote": (b) => `Línea de puntos totales de ${b} frente al modelo de puntos. Mismas reglas que el más/menos
      de goles; sin línea guardada el partido aparece como SIN CUOTA con la proyección.`,
    "vm.nbaTotalsHistTitle": (b) => `NBA · puntos totales frente a ${b}`,
    "vm.whyPoints": (side, line) => `${side} ${line} puntos`,
    "why.nbaTotalMarket": (side, line) => `${side} ${line} puntos`,
    "why.nbaTotalContext": (total, home, h, away, a) => `El modelo espera ${total} puntos (${home} ${h}, ${away} ${a}).`,
    "why.nbaTotalInjuries": (v) => `Las bajas le restan ${v} puntos al total.`,
    "vm.nbaTitle": "NBA · ganador del partido",
    "vm.nbaNote": (b) => `${b} publica las cuotas de la NBA más o menos un día antes de cada
      partido; hasta entonces el partido aparece como SIN CUOTA y solo se muestra el favorito del Elo.`,
    "vm.goalsTitle": (name, line) => `${name} · más/menos ${line} goles`,
    "vm.cornersSub": (name) => `${name} · córners (sin cuotas)`,
    "vm.intro": (r) => `Matriz calculada de forma automática y determinista a partir de los modelos y las cuotas sin
      margen de Bet365 (fútbol)${r.nbaBook ? ` y ${r.nbaBook} (NBA)` : ""}. <b>VALOR</b>: EV &gt; ${r.evMin}, el modelo entre ${r.edgeMin} y
      ${r.edgeMax} puntos por encima del mercado${r.minProb ? ` y una probabilidad de acierto de al menos el ${r.minProb}. <b>POCO PROBABLE</b>: la cuota es buena, pero no llega a esa probabilidad` : ""}. <b>REVISAR</b>: diferencia &gt; ${r.edgeMax}
      puntos, o modelo &gt; ${r.reviewModel} con mercado &lt; ${r.reviewMarket}.
      <b>Stake</b>: 1/4 de Kelly con tope del ${r.cap} del bankroll. No es asesoramiento de apuestas: en el
      backtest estas señales no han ganado dinero (ver el historial más abajo).`,
    "vm.legendEv": "EV = P. modelo × cuota − 1",
    "vm.legendProj": "Proyección: goles esperados del modelo / por xG de la temporada (— si no hay xG)",
    "vm.legendScroll": "Desliza la tabla en horizontal en el móvil",

    // El porqué (se monta aquí a partir de los números de value_matrix.json).
    "why.goalsMarket": (side, line) => `${side} ${line} goles`,
    "why.goalsContext": (total, xg) => `La proyección del modelo es de ${total} goles${xg != null
      ? ` y la de xG de esta temporada, ${xg}` : ""}.`,
    "why.nbaMarket": (team) => `la victoria de ${team}`,
    "why.nbaSpread": (fav, pts) => `El modelo espera que gane ${fav} por ${pts} puntos.`,
    "why.nbaB2b": (teams) => `Juega el segundo día seguido: ${teams}.`,
    "why.nbaInjuries": (parts) => `Por sus bajas se restan ${parts}.`,
    "why.nbaInjury": (pts, team) => `${pts} puntos a ${team}`,
    "why.base": (pm, market, book, pf, diff) => `El modelo da un ${pm} a ${market} y ${book} sin margen un ${pf} (${diff} puntos).`,
    "why.value": (odds, ev, stake, cap) => `Con cuota ${odds}, el valor esperado es ${ev} por unidad;
      1/4 de Kelly sugiere un ${stake} del bankroll (tope ${cap}).`,
    "why.reasonEdge": (pts) => `la diferencia supera los ${pts} puntos`,
    "why.reasonExtreme": (model, market) => `el modelo pasa del ${model} donde el mercado no llega al ${market}`,
    "why.review": (reasons) => `Se marca para revisar porque ${reasons}: lo más probable es que al modelo le falte
      información, no que el mercado se equivoque.`,

    // ---------------------------------------------------------------- rendimiento
    "perf.loadError": "No se ha podido cargar el resumen del backtest.",
    "perf.btTitle": "Backtest: temporadas anteriores",
    "live.title": "En vivo esta temporada",
    "live.loadError": "No se ha podido cargar el seguimiento en vivo.",
    "live.empty": `Todavía no hay partidos terminados con una predicción guardada antes del inicio. Se guardan
      desde el 4 de diciembre de 2026; las cifras irán apareciendo según se jueguen.`,
    "live.intro": (n, since, book) => `Lo que de verdad se publicó: la última predicción de la web antes de cada
      partido, guardada desde el ${since} y cruzada con el resultado oficial (o el de ESPN, marcado como provisional, mientras football-data no lo publica). ${n} partidos jugados. No es un
      backtest: aquí no hay reajustes a posteriori. ${book ? `La casa es ${book} sin margen.` : ""}`,
    "live.noBook": "Sin cuotas de la casa guardadas",
    "live.sameMatches": (n, v) => `modelo ${v} en esos ${n}`,
    "live.sample": `Muestra todavía pequeña: con pocas decenas de partidos las diferencias entre el modelo y la casa
      son sobre todo ruido. Lo útil es ver la tendencia según pasan las semanas.`,
    "live.diff": (book, n, d, lo, hi) => `<b>Modelo − ${book}</b> en log loss, en los mismos ${n} partidos: ${d}
      (intervalo de confianza del 95 %: de ${lo} a ${hi}). Negativo = el modelo va mejor.`,
    "live.diffNoise": `El intervalo incluye el 0: con estos partidos, la diferencia todavía no se distingue de la suerte.`,
    "live.diffBetter": `El intervalo queda por debajo de 0: el modelo va mejor que la casa con bastante seguridad.`,
    "live.diffWorse": `El intervalo queda por encima de 0: la casa va mejor que el modelo con bastante seguridad.`,
    "margin.proportional": "normalización proporcional",
    "margin.shin": "método de Shin, que quita más margen a las sorpresas",
    "margin.power": "método de la potencia, que quita más margen a las sorpresas",
    "live.chartLabel": "Log loss acumulado del modelo y de la casa por semana",
    "live.chartX": "Semana (lunes)",
    "live.chartY": "Log loss acumulado (menor es mejor)",
    "live.chartFooter": (n) => `${n} partidos esa semana`,
    "live.recentTitle": "Últimos aciertos y fallos",
    "live.recentNote": `Favorito de cada uno (resultado más probable) y su probabilidad; ✓ si acertó. Con empates el
      favorito falla a menudo aunque la probabilidad fuera razonable: por eso cuentan más el log loss y el Brier.`,
    "live.hit": "Acierto",
    "live.miss": "Fallo",
    "live.book": "Casa",
    "perf.title": "Rendimiento del modelo",
    "perf.intro": (n) => `Cada semana el modelo se entrena solo con los partidos anteriores y predice los de esa semana.
      ${n} partidos evaluados.`,
    "perf.ll1x2": "Log loss 1X2 (menor es mejor)",
    "perf.brier1x2": "Brier 1X2 (menor es mejor)",
    "perf.llOu": (line) => `Log loss más/menos ${line}`,
    "perf.roi": "ROI simulado (solo informativo)",
    "perf.close": "cierre",
    "perf.hitProb": (model, shown, real) => `En los partidos marcados como valor el modelo decía un ${model} de media y se acertó el ${real}.
      Por eso la etiqueta de «valor» enseña la probabilidad corregida, que habría dicho un ${shown}.`,
    "perf.calibTitle": "Calibración",
    "perf.calibText": `Si el modelo está bien calibrado, de los resultados a los que da un 40 %
      se cumple aproximadamente el 40 %: los puntos deberían caer sobre la diagonal.`,
    "perf.calibLabel": "Curva de calibración",
    "perf.bySeason": "Por temporada",
    "perf.llModel": "Log loss modelo",
    "perf.llBet365": "Log loss Bet365",
    "perf.brierModel": "Brier modelo",
    "perf.brierBet365": "Brier Bet365",
    "perf.howTo": "Cómo leer esto",
    "perf.howItems": (p) => [
      `<b>Log loss</b> penaliza dar poca probabilidad a lo que ocurre; <b>Brier</b> es el error cuadrático de las
        probabilidades. En ambos, menor es mejor. Repartir 1/3 a cada resultado da ${p.uniform} de log loss.`,
      `<b>Bet365</b> se compara sin margen (${t("margin." + (p.margin ?? "proportional"))}) con las cuotas disponibles
        antes del partido y con las de cierre.`,
      `El modelo queda <b>por detrás de Bet365</b>, como era de esperar: la casa incorpora lesiones, alineaciones y
        mucha más información. El objetivo es acercarse, no superarla.`,
      p.fav
        ? `El <b>ROI</b> apuesta 1 unidad al favorito de Bet365 cuando el modelo le da más de ${p.threshold} puntos
          por encima de la casa${p.min ? ` y al menos un ${p.min} de probabilidad` : ""}. La regla se eligió con 2023-24 y 2024-25. En las marcadas el
          modelo suele pasarse de optimista, y un ROI de unos pocos puntos con esta muestra es azar.`
        : `El <b>ROI</b> apuesta 1 unidad a cada resultado en el que el modelo supera a Bet365 en más de
          ${p.threshold} puntos. Es negativo: esas diferencias suelen ser errores del modelo.`,
      ...(p.market ? [`La fuerza de cada equipo sale en un ${p.market} de lo que Bet365 esperaba de él en sus partidos <b>anteriores</b>
        (cuotas de cierre) y, en el resto, de sus goles y tiros a puerta. La cuota del partido que se predice no entra, pero el
        modelo ya no es una opinión del todo independiente de la casa.`] : []),
      `Parámetros: ${p.type}, decaimiento ξ = ${p.xi}/día, ventana de ${p.window} días${p.shots
        ? `, tiros a puerta con un peso del ${p.shots} %${p.sharpen ? ` y confianza en los favoritos ×${p.sharpen}` : ""}` : ""}${p.style ? ", más el juego ofensivo de cada equipo" : ""}.
        Se eligieron con las temporadas 2023-24 y 2024-25 de este mismo backtest, así que en ellas las cifras
        son algo optimistas.`,
    ],
    "perf.injTitle": "Ajuste por bajas",
    "perf.injEmptyFootball": `El ajuste por bajas de cada partido se guarda antes de jugarse desde el 14 de diciembre de 2026.
      Cuando haya partidos terminados con el ajuste registrado, aquí se comparará el modelo con y sin bajas.`,
    "perf.llWithInj": "Log loss 1X2 con bajas",
    "perf.brierWithInj": "Brier 1X2 con bajas",
    "perf.withoutInj": "Sin bajas",
    "perf.nMatches": (n) => `${n} partidos`,
    "perf.nGames": (n) => `${n} partidos`,
    "perf.injFootballNote": (adjusted, better) => `Partidos de la Premier jugados con el ajuste guardado antes del inicio
      (${adjusted} con alguna baja que cuente). ${better
        ? "Por ahora el ajuste mejora al modelo sin bajas" : "Por ahora el ajuste no mejora al modelo sin bajas"}; con pocos
      partidos la diferencia puede ser ruido.`,
    "perf.scopeLabel": "Competición",
    "perf.scopeFootball": "Fútbol",
    "perf.llWithOdds": "Log loss en partidos con cuotas",
    "perf.brierWithOdds": "Brier en partidos con cuotas",
    "perf.smallSample": `Muestra todavía pequeña: con pocos cientos de partidos las diferencias no son
      concluyentes.`,
    "perf.noPinnacle": (since) => `Aún no hay partidos terminados con cuotas de Pinnacle guardadas. Las cuotas se guardan
      ${since} en cada actualización; esta comparación irá apareciendo con el tiempo.`,
    "perf.ptsTitle": "Puntos totales",
    "perf.ptsIntro": (n) => `Modelo de puntos (ataque y defensa por equipo), reentrenado cada día solo con partidos
      anteriores. ${n} partidos evaluados.`,
    "perf.ptsMae": "Error medio del total (puntos)",
    "perf.ptsBase": "Media de la liga (30 días)",
    "perf.ptsTeam": "Error medio por equipo",
    "perf.ptsBias": (b) => `sesgo del total ${b}`,
    "perf.ptsCoverage": "Totales en el intervalo del 80 %",
    "perf.ptsCoverage50": (v) => `en el del 50 %: ${v}`,
    "perf.ptsText": (sd) => `El error medio es la diferencia absoluta media entre los puntos previstos y los reales. Si la
      incertidumbre está bien medida (desviación típica ≈ ${sd} puntos), el 80 % de los totales reales cae en el intervalo
      central del 80 % y el 50 % en el del 50 %. Los parámetros se eligieron con este mismo backtest.`,
    "perf.ptsMaeLine": "Error medio con línea guardada",
    "perf.ptsLlOver": "Log loss de más/menos",
    "perf.ptsNoPin": `Las líneas de puntos totales de Pinnacle se guardan desde diciembre de 2026. Cuando haya
      partidos terminados con línea, aquí se comparará el modelo con ella.`,
    "perf.nbaTitle": "Rendimiento del modelo NBA",
    "perf.nbaIntro": (n, w) => `El Elo se actualiza partido a partido y el modelo de puntos se reajusta cada día, así que
      cada predicción usa solo resultados anteriores. ${n} partidos evaluados.${w ? ` La probabilidad de victoria mezcla la
      diferencia de puntos esperada del Elo (${w.elo}) con la del modelo de puntos (${w.points}); el Elo solo daría
      ${w.eloLl} de log loss en los mismos partidos.` : ""}`,
    "perf.ll": "Log loss (menor es mejor)",
    "perf.brier": "Brier (menor es mejor)",
    "perf.homeRate": "Tasa local histórica",
    "perf.favHits": "Aciertos del favorito",
    "perf.alwaysHome": "Siempre el local",
    "perf.vsPinnacle": "Frente a Pinnacle",
    "perf.vsPinnacleText": (since) => `Solo partidos con cuotas guardadas ${since}
      (The Odds API no da cuotas históricas gratis; Bet365 no está disponible para la NBA, por eso se usa Pinnacle).`,
    "perf.nbaCalibText": "Probabilidad de victoria local prevista frente a la frecuencia real.",
    "perf.nbaHowItems": (p) => [
      `La <b>tasa local histórica</b> da a cada local la proporción de victorias locales de las temporadas
        anteriores: es lo mínimo que hay que mejorar. El <b>azar</b> (50 %) da ${p.coin} de log loss.`,
      `Parámetros: K = ${p.k}, ventaja de campo ${p.homeAdv} puntos Elo,
        se conserva el ${p.carry} del Elo entre temporadas, penalización por jugar el
        segundo día seguido ${p.b2b} puntos, ${p.ppe} puntos Elo ≈ 1 punto de diferencia${p.travel ? `,
        y ${p.travel} puntos Elo por cada 1.000 km de viaje más que el rival desde su partido anterior` : ""}.
        Se eligen con temporadas anteriores a las que se publican aquí.`,
      "El Elo y el modelo de puntos solo saben de resultados: no conocen lesiones (salvo el ajuste por bajas de los próximos partidos), traspasos ni motivación. Las casas sí.",
    ],
    "perf.injEmptyNBA": `Las bajas de cada partido se guardan antes de jugarse desde el 14 de diciembre de 2026. Cuando
      haya partidos terminados con bajas registradas, aquí se comparará el modelo sin bajas con el ajustado por bajas.`,
    "perf.llInj": "Log loss con bajas",
    "perf.brierInj": "Brier con bajas",
    "perf.eloOnly": "Sin bajas",
    "perf.llSavedOdds": "Log loss con cuotas guardadas",
    "perf.injNBANote": (better) => `Solo partidos con las bajas guardadas antes de jugarse. ${better
      ? "Por ahora el ajuste mejora al modelo sin bajas" : "Por ahora el ajuste no mejora al modelo sin bajas"}; con pocos
      partidos la diferencia puede ser ruido.`,
    "chart.missing": "No se ha podido cargar la librería de gráficos.",
    "chart.perfect": "Calibración perfecta",
    "chart.x": "Probabilidad prevista (%)",
    "chart.y": "Frecuencia real (%)",
    "chart.tooltip": (label, x, y, n) => `${label}: prevista ${x}, real ${y} (${n})`,

    // ---------------------------------------------------------------- resumen de cabecera
    "sum.toPlay": (n, per) => `<b>${n}</b> partidos por jugar <span class="small">(${per})</span>`,
    "sum.flagged": (n) => `<b>${n}</b> marcados como valor`,

    // ---------------------------------------------------------------- hoy
    "today.title": "Lo que se juega",
    "today.days7": "7 días",
    "today.hours": (h) => `${h} horas`,
    "today.badgeTitle": "Probabilidad según el modelo y, entre paréntesis, cuánto supera a la casa sin margen",
    "today.wins": (team) => `gana ${team}`,
    "today.over": (side, line) => `${side} ${line}`,
    "today.injTitle": (home, h, away, a) => `${home}: ${h.out} bajas, ${h.doubt} en duda · ${away}: ${a.out} bajas, ${a.doubt} en duda`,
    "today.inj": (h, a) => `Bajas ${h}–${a}`,
    "today.doubts": (n) => `(+${n} dudas)`,
    "today.b2bTitle": "Jugó el día anterior",
    "today.over25": (line, p) => `+${line} goles ${p}`,
    "today.started": "Empezado",
    "today.more": "Detalle →",
    "today.moreLabel": (match, comp) => `Ver ${match} en ${comp}`,
    "today.today": "Hoy",
    "today.tomorrow": "Mañana",
    "today.noHighlights": (win) => `Ningún partido destacado en las próximas ${win}.`,
    "today.seeAll": (n) => `Ver todos (${n})`,
    "today.noMatches": (win) => `No hay partidos en las próximas ${win}.`,
    "today.next": (match, comp, when) => `El siguiente: <b>${match}</b> (${comp}), ${when}.`,
    "today.see7": "Ver los próximos 7 días",
    "today.missing": (list) => `No se han podido cargar los datos de ${list}; se muestra el resto.`,
    "today.windowLabel": "Ventana de tiempo",
    "today.whichLabel": "Qué partidos",
    "today.all": "Todos",
    "today.highlights": "Destacados",
    "legend.house": "* Casa sin margen",
    "today.note": `<b>Destacados</b>: la <a href="#vm">matriz de valor</a> marca VALOR o REVISAR, o en fútbol
      un equipo tiene 3 o más bajas. La etiqueta amarilla «Valor en…» da la probabilidad del modelo
      y, entre paréntesis, cuánto supera a la casa (en fútbol, la probabilidad de acertar corregida con el backtest): solo sale si la cuota es buena y además es probable acertar.
      En el backtest eso sube los aciertos, pero no demuestra que se gane dinero (ver <a href="#perf">Rendimiento</a>). <b>Forma</b>: últimos partidos de
      cada equipo, el más reciente a la izquierda.`,
    "filter.search": "Buscar equipo",
    "filter.sort": "Ordenar:",
    "filter.byDate": "fecha",
    "filter.byValue": "diferencia modelo − casa",
    "filter.byOver": (line) => `más de ${line} goles`,
    "filter.byTotal": "puntos totales",
    "filter.byEdge": "diferencia con la prob. justa",
    "filter.byPOver": "P(más)",
    "filter.value": "Solo con valor",
    "filter.vmValue": "Solo VALOR o REVISAR",
    "filter.injuries": "Solo con bajas",
    "filter.today": "Solo hoy",
    "filter.fav": "Mis equipos",
    "filter.count": (n, total) => `${n} de ${total}`,
    "filter.none": "Ningún partido cumple el filtro.",
    "fav.add": (team) => `Añadir ${team} a Mis equipos`,
    "fav.remove": (team) => `Quitar ${team} de Mis equipos`,
    "fav.help": "Marca equipos con la estrella ☆ junto a su nombre: se guardan en este navegador.",
    "offline.banner": (ago) => `<strong>Sin conexión:</strong> se muestran los últimos datos guardados${ago ? `, de ${ago}` : ""}.`,
    "tabs.compare": "Comparar",
    "th.team": "Equipo",
    "st.title": "Clasificación y proyección",
    "st.played": "PJ",
    "st.playedTitle": "Partidos jugados",
    "st.points": "Pts",
    "st.gd": "DG",
    "st.gdTitle": "Diferencia de goles",
    "st.form": "Forma",
    "st.exp": "Pts final",
    "st.expTitle": "Puntos esperados al final de la temporada (media de las simulaciones)",
    "st.record": "Balance",
    "st.gb": "Dif.",
    "st.gbTitle": "Partidos de diferencia con el primero de la conferencia",
    "st.expRecord": "Balance final",
    "st.expWinsTitle": "Victorias y derrotas esperadas al final de la temporada regular",
    "st.change": "Cambio",
    "st.changeTitle": "Cambio de los puntos (o victorias) esperados frente a la proyección de hace una semana",
    "st.changeSince": (d) => `«Cambio»: frente a la proyección del ${d}.`,
    "st.noChange": "«Cambio» aparecerá cuando haya una proyección de hace una semana.",
    "st.zone.title": "Título",
    "st.zone.ucl": (a, b) => `Champions (${a}.º–${b}.º)`,
    "st.zone.europe": (a, b) => `Europa (${a}.º–${b}.º)`,
    "st.zone.relegation": "Descenso",
    "st.zone.relegation_playoff": (a) => `Promoción (${a}.º)`,
    "st.zone.best": "1.º conf.",
    "st.zone.playoffs": "Playoffs (1–6)",
    "st.zone.playin": "Play-in (7–10)",
    "st.conf.East": "Conferencia Este",
    "st.conf.West": "Conferencia Oeste",
    "st.zone.nfl.first_seed": "1.º (descansa)",
    "st.zone.nfl.division": "División",
    "st.zone.nfl.playoffs": "Playoffs",
    "st.division": "División",
    "st.div.East": "Este",
    "st.div.North": "Norte",
    "st.div.South": "Sur",
    "st.div.West": "Oeste",
    "st.pd": "DP",
    "st.pdTitle": "Diferencia de puntos",
    "st.expWinsNFL": "Vict. final",
    "st.noteNFL": (n, sims) => `Orden de playoffs si la temporada acabara hoy: del 1 al 4, los campeones de división; del 5 al 7,
      las wild cards; el 1.º descansa la primera ronda. Los empates se deshacen con las reglas de la NFL (enfrentamientos
      directos, división, rivales comunes, conferencia...). Proyección: los ${n} partidos que quedan de temporada regular se simulan ${sims}
      veces con la probabilidad del modelo.`,
    "st.note": (n, sims, tb) => `Clasificación con los resultados publicados (y los provisionales de ESPN). Proyección: los ${n} partidos que quedan se simulan ${sims} veces con el modelo (marcadores de Dixon-Coles). Desempate de la tabla actual: ${tb === "head_to_head" ? "enfrentamientos directos, como en LaLiga" : "diferencia de goles"}; en las simulaciones, puntos, diferencia de goles y goles a favor. Las plazas europeas son las habituales: no se modelan las extra por coeficiente ni por las copas.`,
    "st.noteNBA": (n, sims) => `Récord de la temporada regular (sin la final de la NBA Cup ni el play-in). Proyección: los ${n} partidos que quedan se simulan ${sims} veces con la probabilidad del modelo; los empates de la clasificación se sortean.`,
    "team.loading": "Cargando…",
    "team.noData": "Las fichas de equipo se generan en la próxima actualización de los datos.",
    "team.notFound": "Este equipo no está en los datos de la temporada.",
    "team.strength": (a, ra, d, rd) => `Ataque ×${a} (${ra}.º de la liga) y defensa ×${d} (${rd}.º): multiplican los goles a favor y en contra frente a un equipo medio (en defensa, menos es mejor).`,
    "team.eloRank": (e, r, lg) => `Elo ${e}: ${r}.º de la ${lg}.`,
    "team.attack": "Ataque",
    "team.defense": "Defensa",
    "team.rankOf": (r) => `${r}.º de la liga`,
    "team.ppgFootball": "Puntos/partido",
    "team.played": (n) => `${n} jugados`,
    "team.position": "Posición",
    "team.expPoints": (p) => `${p} pts esperados`,
    "team.ppg": "Puntos a favor",
    "team.oppg": (v) => `${v} en contra`,
    "team.oppgShort": "Puntos en contra",
    "team.homeAway": (h, a) => `casa ${h} · fuera ${a}`,
    "team.projected": "Proyección",
    "team.playoffs": (p) => `P(playoffs) ${p}`,
    "team.evo": "Fuerza del modelo en la temporada",
    "team.evoElo": "Elo en la temporada",
    "team.season": "Esta temporada (por partido)",
    "team.next": "Próximos partidos",
    "team.recent": (n) => `Últimos ${n} partidos`,
    "team.h2h": "Cara a cara (últimas temporadas)",
    "team.h2hWith": "Rival:",
    "team.injuries": "Bajas",
    "team.noInjuries": "Sin bajas comunicadas.",
    "team.gf": "Goles a favor",
    "team.ga": "Goles en contra",
    "team.shots": "Tiros (a favor / en contra)",
    "team.shotsAgainst": "Tiros en contra",
    "team.sot": "Tiros a puerta",
    "team.corners": "Córners",
    "team.possession": "Posesión",
    "team.last10": "Últimos 10",
    "team.home": "En casa",
    "team.away": "Fuera",
    "team.opponent": "Rival",
    "team.possShort": "Pos. %",
    "team.shotsShort": "Tiros/puerta",
    "team.cornersShort": "Córners",
    "team.noRecent": "Aún no ha jugado esta temporada.",
    "team.noUpcoming": "Sin partidos con fecha en el calendario publicado (football-data publica la próxima jornada unos días antes).",
    "team.noH2h": "No se han enfrentado en las últimas temporadas.",
    "team.h2hSummary": (a, wa, d, b, wb) => `${a} ${wa} victorias · ${d} empates · ${b} ${wb} victorias`,
    "team.h2hSummaryNBA": (a, wa, b, wb) => `${a} ${wa} – ${wb} ${b}`,
    "team.note": "Datos: football-data.co.uk (resultados, tiros, córners) y ESPN (posesión, solo los partidos recientes). * resultado provisional de ESPN.",
    "team.noteNBA": "Datos: balldontlie (resultados) y ESPN (bajas). La probabilidad de los próximos partidos es la del modelo sin bajas.",
    "style.title": "Estilo",
    "style.blockTitle": "Estilo de los equipos: ofensivos y defensivos",
    "style.label": { attacking: "Ofensivo", leaky: "Concede mucho", balanced: "Equilibrado", dominant: "Domina", dominated: "Le dominan", blunt: "Ataca poco", defensive: "Defensivo" },
    "style.match": { open: "Partido abierto", normal: "Partido de ritmo normal", closed: "Partido cerrado" },
    "style.stat": { shots: "remates", sot: "tiros a puerta", corners: "córners", goals: "goles", fgm: "canastas", fga: "tiros de campo", points: "puntos" },
    "style.col": { shots: "Remates", sot: "A puerta", corners: "Córners", fgm: "Canastas", fga: "Tiros" },
    "style.history": (list) => `(en partidos así, de media: ${list})`,
    "style.explain": (a, c, nba) => `En ${nba ? "tiros de campo y canastas" : "remates, tiros a puerta y córners"}, frente a un equipo medio: ataca ${a} y permite ${c}.`,
    "style.same": "lo mismo",
    "style.diffPct": (v, more) => `un ${v} ${more ? "más" : "menos"}`,
    "style.attacks": "Ataca",
    "style.allows": "Permite",
    "style.axisDef": "← Defensivo",
    "style.axisAtt": "Ofensivo →",
    "style.note": (nba) => `Se mide por ${nba ? "tiros de campo y canastas, no por puntos" : "remates, tiros a puerta y córners, no por goles"}. «Ataca» y «Permite» comparan lo que genera cada equipo y lo que deja generar con la media de la liga, teniendo en cuenta a sus rivales. Las demás columnas son la media por partido de esta temporada, a favor / en contra. «Concede mucho» y «Ataca poco» son los que están a un lado por su punto débil. «Domina» y «Le dominan», los que atacan mucho más o mucho menos de lo que les atacan. ${nba ? "Es informativo: no cambia los pronósticos." : "La diferencia entre lo que ataca y lo que le atacan a cada equipo cuenta en el 1X2; que el partido sea abierto o cerrado es informativo."}${nba ? ` Datos: <a href="https://github.com/sportsdataverse/hoopR-nba-data" rel="noopener">hoopR</a> (ESPN), CC BY 4.0.` : ""}`,
    "style.noteHistory": (o, no, c, nc, nba) => `En las temporadas del backtest, los partidos abiertos tuvieron de media ${o} (${no} partidos) y los cerrados, ${c} (${nc})${nba ? "" : ", sumando todas las ligas"}.`,
    "tabs.calc": "Combinadas",
    "calc.title": "Calculadora de combinadas",
    "calc.intro": "Elige una apuesta de uno o varios partidos y mira qué probabilidad le da el modelo y a partir de qué cuota compensa. Sirve también para una apuesta simple.",
    "calc.match": "Partido",
    "calc.market": "Apuesta",
    "calc.pick": "Selección",
    "calc.line": "Línea",
    "calc.m.win": (draw) => (draw ? "Resultado (1X2)" : "Ganador"),
    "calc.m.total": (goals) => (goals ? "Más / menos goles" : "Más / menos puntos"),
    "calc.m.spread": "Hándicap",
    "calc.over": "Más de",
    "calc.under": "Menos de",
    "calc.wins": (team) => `Gana ${team}`,
    "calc.draw": "Empate",
    "calc.total": (over, line, goals) => `${over ? "Más" : "Menos"} de ${line} ${goals ? "goles" : "puntos"}`,
    "calc.add": "Añadir",
    "calc.swap": "Cambiar la de este partido",
    "calc.swapHelp": "Ya tienes una apuesta de este partido. Solo se puede una por partido: dos apuestas del mismo partido están relacionadas y sus probabilidades no se pueden multiplicar.",
    "calc.slip": "Tu apuesta",
    "calc.empty": "Aún no has añadido ninguna selección.",
    "calc.noMatches": "No hay partidos por jugar en los próximos días.",
    "calc.remove": (what) => `Quitar: ${what}`,
    "calc.clear": "Vaciar",
    "calc.dropped": (n) => (n === 1 ? "Se ha quitado una selección: su partido ya ha empezado o ya no está publicado." : `Se han quitado ${n} selecciones: sus partidos ya han empezado o ya no están publicados.`),
    "calc.push": "Si el resultado cae justo en la línea, se devuelve.",
    "calc.prob": "Probabilidad de acertar",
    "calc.probAll": (n) => (n === 1 ? "Una sola selección" : `Tienen que salir las ${n}`),
    "calc.fair": "Cuota justa",
    "calc.fairSub": "Ni ganas ni pierdes a la larga",
    "calc.min": "Cuota mínima",
    "calc.minSub": (ev, n) => `Con un margen del ${ev}${n > 1 ? " por selección" : ""}`,
    "calc.minLeg": (odds) => `cuota mínima ${odds}`,
    "calc.odds": "Cuota total que te ofrece la casa",
    "calc.oddsBad": "Escribe una cuota mayor que 1, por ejemplo 1,85.",
    "calc.good": (ev) => `<b>Compensa.</b> Si el modelo acierta, a la larga ganarías un ${ev} de lo apostado.`,
    "calc.unlikely": (ev, min) => `<b>Buena cuota, pero poco probable.</b> A la larga darían un ${ev}, pero la probabilidad no llega al ${min} que pide la web para marcar valor.`,
    "calc.review": (p, house) => `<b>Revísala.</b> El modelo dice ${p} y esa cuota equivale a un ${house}. Con tanta diferencia, lo más probable es que la casa sepa algo que el modelo no (una baja, por ejemplo) o que la línea no sea la misma.`,
    "calc.bad": (min) => `<b>No compensa.</b> Tendrían que pagarte al menos ${min}.`,
    "calc.house": (p) => `Según las cuotas de las casas, sin su margen: ${p}. Suelen acertar más que el modelo.`,
    "calc.stress": (pts, p) => `Los errores se multiplican: si el modelo se pasa ${pts} puntos en cada selección, la probabilidad real sería del ${p}.`,
    "calc.rel": "¿Son fiables estas líneas?",
    "calc.relText": "Partidos ya jugados que el modelo no había visto: cuántas veces salió el lado que veía más probable, según la probabilidad que le daba. Lo ideal es que las dos cifras coincidan. En la NBA y la NFL se prueban líneas hasta 15 puntos por encima y por debajo de lo esperado.",
    "calc.relSays": "El modelo dice",
    "calc.relGoals": "Goles 1,5 / 2,5 / 3,5",
    "calc.relTotal": (c) => `${c}: puntos`,
    "calc.relSpread": (c) => `${c}: hándicap`,
    "calc.relN": (n) => `${n} líneas`,
    "calc.note": "Las probabilidades son las del modelo, con las bajas que tiene en cuenta cada deporte. En el resultado de los partidos de fútbol marcados como valor se usa la probabilidad corregida, la misma de la tarjeta. Las selecciones de partidos distintos se tratan como independientes. Tus selecciones se guardan solo en este navegador.",
    "compare.title": "Comparar dos equipos",
    "compare.comp": "Competición:",
    "compare.team": "Equipo",
    "compare.same": "Elige dos equipos distintos.",
    "compare.ifPlayed": "Si se enfrentaran (modelo, sin bajas)",
    "compare.xg": (h, a) => `Goles esperados ${h} – ${a}`,
    "compare.spread": (pts, team) => `Diferencia esperada: ${pts} puntos a favor de ${team}`,
    "compare.note": "En verde, el mejor de los dos en cada fila. Ataque y defensa: multiplicadores del modelo frente a un equipo medio (en defensa, menos es mejor).",
    "compare.noteNBA": "En verde, el mejor de los dos en cada fila. Probabilidad: Elo actual con la ventaja de campo, sin bajas.",
    "team.shotsFor": "Tiros",
    "cal.title": "📅 Partidos en tu calendario (Google, iPhone…)",
    "cal.subscribe": "Suscribirse",
    "cal.copy": "Copiar URL",
    "cal.copied": "¡Copiada!",
    "cal.all": "Todas las competiciones",
    "cal.help": "Cada partido lleva las probabilidades del modelo y de la casa, y se actualiza solo con cada actualización de la web. En Google Calendar: Otros calendarios → Desde URL, y pega la URL. Marca equipos con ☆ para tener también su calendario.",
    "perf.nbaTuned": (tune, ev) => `Sin sesgo: los parámetros se eligieron con ${tune} y aquí solo se publican ${ev}, temporadas que no se usaron para elegirlos.`,
    "perf.phaseTitle": "Fase regular y playoffs",
    "perf.phaseText": "Los playoffs (con el play-in) son pocos partidos y más igualados: el modelo usa los mismos parámetros porque una ventaja de campo propia no mejoró fuera de muestra.",
    "perf.earlyTitle": "Arranque de temporada",
    "perf.earlyText": (n, e) => `Partidos en que alguno de los dos equipos llevaba menos de ${n} partidos en la temporada, frente al resto. El Elo conserva parte del nivel de la temporada anterior${e ? ` y en los primeros ${e.games} partidos de cada equipo se mueve más deprisa (K × ${e.mult})` : ""}.`,
    "th.phase": "Fase",
    "th.eloOnly": "Elo solo",
    "th.homeRate": "Tasa local",
    "phase.regular": "Fase regular",
    "phase.playoffs": "Playoffs y play-in",
    "early.early": (n) => `Primeros ${n} partidos`,
    "early.rest": "Resto",
    "nba.cover": (team, line) => `${team} ${line}`,
    "nba.coverTitle": (sd) => `Hándicap de Pinnacle para el local y probabilidad de que lo cubra: la diferencia real se reparte como una normal alrededor de la esperada, con desviación típica ≈ ${sd} puntos`,
    "vm.th.team": "Equipo",
    "vm.th.handicap": "Hándicap",
    "vm.nbaSpreadsTitle": "NBA · hándicap",
    "vm.nbaSpreadsNote": (b) => `Hándicap de ${b} frente a la diferencia esperada del modelo (Elo con bajas y modelo de puntos), con una normal de desviación típica la del error del backtest. Mismas reglas que el resto; si el resultado cae justo en la línea, la apuesta se devuelve.`,
    "vm.nbaSpreadsHistTitle": (b) => `NBA · hándicap frente a ${b}`,
    "vm.whyHandicap": (x) => `${x}`,
    "why.nbaSpreadMarket": (x) => `que ${x} cubra el hándicap`,
    "perf.spTitle": "Hándicap",
    "perf.spIntro": (n) => `La diferencia de puntos esperada en ${n} partidos del backtest. P(cubre el hándicap) sale de una normal alrededor de la diferencia esperada; para que sea fiable, el 50 % y el 80 % de los resultados reales deben caer dentro de sus intervalos del 50 % y el 80 %.`,
    "perf.spRmse": "Error de la diferencia",
    "perf.spRmseSub": (sd) => `raíz del error cuadrático medio, en puntos · sd usada ${sd}`,
    "perf.spCoverage": "Dentro del intervalo del 80 %",
    "perf.spCoverage50": (v) => `del 50 %: ${v}`,
    "perf.spLl": "Log loss de P(cubre)",
    "perf.spNoPin": "Las líneas de hándicap de Pinnacle se guardan desde diciembre de 2026: cuando haya partidos terminados con línea, aquí se comparará P(cubre) del modelo con Pinnacle.",
    "perf.clvTitle": "CLV: ¿el mercado se mueve hacia el modelo?",
    "perf.clvIntro": (n, since) => `Cuotas de Pinnacle de la primera consulta de cada partido («apertura») frente a la última antes de empezar («cierre»), en ${n} partidos desde ${since}. El ROI con pocos partidos es casi todo suerte; el CLV es más estable: si las cuotas se mueven hacia lo que decía el modelo, el modelo ve algo antes que el mercado.`,
    "perf.clvToward": "Movimiento hacia el modelo",
    "perf.clvTowardSub": (share) => `media en puntos de probabilidad · a favor en el ${share} de los partidos`,
    "perf.clvValue": "CLV de los marcados como valor",
    "perf.clvValueSub": (n, pos) => `${n} apuestas con la cuota de apertura · mejor que el cierre en el ${pos}`,
    "perf.clvNone": "La cuota de cierre se guarda desde diciembre de 2026 (una tercera consulta diaria, cerca del inicio de los partidos). Cuando haya partidos con apertura y cierre distintos, aquí aparecerá el CLV.",

    // ---------------------------------------------------------------- NFL
    "market": "Mercado",
    "theNFL": "la NFL",
    "legend.market": "* Mercado sin margen",
    "nfl.title": "Próximos partidos de la NFL",
    "nfl.noMatches": "No hay partidos de la NFL en los próximos días.",
    "nfl.week": (n) => `semana ${n}`,
    "nfl.neutral": "campo neutral",
    "nfl.bye": "Viene de descanso",
    "nfl.byeTitle": "Equipo que llega de su semana libre (bye)",
    "nfl.badgeTitle": (v) => `El modelo da ${v} más que el mercado sin margen`,
    "nfl.diff": "Modelo − mercado:",
    "nfl.noOdds": "Sin cuotas para este partido todavía.",
    "nfl.overTitle": "Probabilidad del modelo de que se supere la línea de puntos totales (y la del mercado sin margen)",
    "nfl.coverTitle": (sd) => `Hándicap del local y probabilidad de que lo cubra: la diferencia real se reparte como una normal alrededor de la esperada, con desviación típica ≈ ${sd} puntos`,
    "nfl.qb": "Quarterbacks:",
    "nfl.qbBackup": "suplente",
    "nfl.qbUnknown": "sin confirmar",
    "nfl.qbBackupTitle": (q) => `No es el habitual esta temporada (${q}): el modelo resta puntos a su equipo`,
    "nfl.pMarket": "P. mercado*",
    "nfl.spreadMarket": "Dif. mercado",
    "nfl.reference": `La referencia es la <b>línea del mercado</b> sin margen que publica nflverse junto a los resultados.
      No indica de qué casa es, así que no es Bet365 ni Pinnacle.`,
    "nfl.note": (p) => `Se marcan los partidos en los que el modelo da a un equipo más de ${p.threshold} puntos por encima del
      mercado${p.min ? ` y al menos un ${p.min} de probabilidad de ganar` : ""}. Lo normal es que la diferencia sea un error del modelo: solo ve resultados${p.market ? ", líneas de partidos anteriores" : ""} y quién juega de
      quarterback, no las demás lesiones ni el tiempo; en el backtest esa ventaja no está demostrada
      (<a href="#perf">Rendimiento</a>). El Elo suma ${p.homeAdv} puntos al local (0 en campo neutral) y ${p.bye} al
      equipo que llega de su semana libre si el rival no, y resta ${p.qb} (unos ${p.qbPoints} puntos de marcador) al que juega
      con un quarterback suplente. Las bajas son de ESPN y solo incluyen a jugadores habituales. El <b>total</b> de puntos sale de un modelo de ataque y defensa por
      equipo, ${p.market ? `ajustado un ${p.market} a lo que esperaba el mercado de cada equipo en partidos anteriores. La diferencia esperada es un ${p.elo} la del Elo y el resto la de ese modelo` : "y se reparte con la diferencia esperada del Elo"}.`,
    "team.noteNFL": "Datos: nflverse (resultados y calendario) y ESPN (bajas de jugadores habituales). De las bajas, el modelo solo cuenta la del quarterback titular.",
    "team.noUpcomingNFL": "Sin partidos pendientes en el calendario publicado.",
    "perf.nflTitle": "Rendimiento del modelo NFL",
    "perf.nflIntro": (n, ties, w) => `El Elo se actualiza partido a partido, así que cada predicción usa solo resultados
      anteriores. ${n} partidos evaluados, todos con cuotas; los ${ties} empates no cuentan.${w ? ` La probabilidad mezcla la diferencia
      de puntos del Elo (${w.elo}) con la del modelo de puntos (${w.points}); el Elo solo daría ${w.eloLl} de log loss.` : ""}`,
    "perf.nflText": (thr, min) => `El mercado de referencia es el de cierre (la última línea antes del partido), el más difícil de
      igualar. ROI: apuesta de 1 unidad a esas cuotas cuando el modelo da más de ${thr} puntos por encima del mercado${min ? ` y al menos un ${min} de probabilidad` : ""}.`,
    "perf.nflSpread": "Error medio de la diferencia (puntos)",
    "perf.llMarket": "Log loss mercado",
    "perf.nflHowItems": (p) => [
      `La <b>tasa local histórica</b> da a cada local la proporción de victorias locales de las temporadas
        anteriores: es lo mínimo que hay que mejorar. El <b>azar</b> (50 %) da ${p.coin} de log loss.`,
      `Parámetros: K = ${p.k}, ventaja de campo ${p.homeAdv} puntos Elo, ${p.bye} por llegar de la semana libre, −${p.qb} por jugar con un quarterback suplente, se conserva
        el ${p.carry} del Elo entre temporadas y ${p.ppe} puntos Elo ≈ 1 punto de diferencia.`,
      ...(p.market ? [`El modelo de puntos se ajusta un ${p.market} a los puntos que esperaba el mercado de cada equipo en partidos <b>anteriores</b>. La línea del partido que se predice no entra.`] : []),
      "El modelo sabe de resultados y de quién juega de quarterback, pero no conoce las demás lesiones ni el tiempo. Las casas sí.",
    ],
  },

  en: {
    // ---------------------------------------------------------------- static page (index.html)
    "doc.title": "Sports predictor · European football, NBA and NFL",
    "doc.description": "Statistical models for LaLiga, the Premier League, the Bundesliga, Serie A and Ligue 1 (Dixon-Coles against Bet365), the NBA (Elo against Pinnacle) and the NFL (Elo against the market), compared with the bookmakers' margin-free probabilities.",
    "head.title": "Sports predictor",
    "head.subtitle": "Statistical models against the bookmakers' margin-free odds (Bet365 for football, Pinnacle for the NBA, market line for the NFL)",
    "head.summaryLabel": "Summary of the coming days",
    "head.notice": `<strong>Notice:</strong> a learning project driven by statistical curiosity.
      This is not betting advice. The model is less accurate than the bookmakers.`,
    "head.langLabel": "Language",
    "tabs.label": "Sections",
    "tabs.hoy": "Today",
    "tabs.vm": "Value matrix",
    "tabs.perf": "Performance",
    "foot.sources": `Data: <a href="https://www.football-data.co.uk/" rel="noopener">football-data.co.uk</a> (football),
      <a href="https://www.balldontlie.io/" rel="noopener">balldontlie</a> and
      <a href="https://the-odds-api.com/" rel="noopener">The Odds API</a> (NBA), and
      <a href="https://github.com/nflverse/nfldata" rel="noopener">nflverse</a> (NFL).
      Models: Dixon-Coles with time decay (football) and Elo (NBA and NFL). Code on
      <a href="https://github.com/franciscoVasquez/predictor-deportivo" rel="noopener">GitHub</a>.`,
    "foot.updated": (when) => `Updated: ${when}`,
    "status.title": "Data source status",
    "status.names": { espn_form: "ESPN (football form)", espn_injuries: "ESPN (NBA injuries)", espn_players: "ESPN (NBA players)" },
    "status.allOk": "all up to date",
    "status.issues": (n) => (n === 1 ? "1 with problems" : `${n} with problems`),
    "status.level": { green: "up to date", amber: "delayed", red: "no data" },
    "status.never": "no successful download yet",
    "status.lastOk": (ago) => `last successful download ${ago}`,
    "status.lastFailed": (err) => `the last request failed: ${err}`,
    "status.lag": (msg) => `running late: ${msg}`,
    "status.credits": (n) => `${n} credits left this month`,
    "status.help": (warn, alert) => `Amber: the last request failed, the source is running late or more than ${warn} h without data. Red: more than ${alert} h; an automatic alert is opened on GitHub.`,

    // ---------------------------------------------------------------- common
    "side.home": "home",
    "side.away": "away",
    "legend.home": "Home",
    "legend.draw": "Draw",
    "legend.away": "Away",
    "legend.home1": "1 home",
    "legend.drawX": "X draw",
    "legend.away2": "2 away",
    "legend.localTime": "Times in your time zone",
    "model": "Model",
    "and": "and",
    "loadError": (what) => `Could not load the ${what} data.`,
    "theNBA": "NBA",
    "perfLink": `<a href="#perf">Performance</a>`,
    "hoverHint": "Hover over (or long-press) a player to see the details.",
    "lastResults": "Latest results",
    "th.date": "Date",
    "th.match": "Match",
    "th.result": "Result",
    "th.season": "Season",
    "th.matches": "Matches",
    "th.status": "Status",
    "th.hits": "Hits",
    "th.flat": "flat",
    "seasonsRange": (a, b) => `Seasons ${a} to ${b} (the last one in progress).`,
    "oddsSince": (date) => `since ${date}`,
    "oddsFromNow": "from now on",
    "unitBets": (n, profit, hits) => `${n} bets of 1 unit · ${hits ? `${hits} hit rate · ` : ""}${profit} u.`,
    "lowerBetter": "(lower is better)",
    "random": "random",

    // ---------------------------------------------------------------- football: cards
    "card.badgeTitle": (v) => `The model gives ${v} more than margin-free Bet365`,
    "card.badge": (o, v, p) => `Value on ${o}: ${p} (${v})`,
    "card.badgeHit": (o, p) => `Value on ${o}: hits ${p}`,
    "card.badgeHitTitle": (hit, model, house) => `The model gives ${model} and margin-free Bet365 ${house}. On matches like this the model tends to overrate: the real hit rate is around ${hit}`,
    "card.diff": "Model − Bet365:",
    "card.noOdds": "No Bet365 odds for this match.",
    "card.xg": "Exp. goals",
    "card.topScore": "Score",
    "card.over25": (line) => `Over ${line}`,
    "card.goalImpactTitle": "Share of the team's expected goals the model removes for this absence",
    "card.goalImpact": (v) => `−${v} goals`,
    "card.raw": (probs, goals, lost) => `Without absences: ${probs} · goals ${goals} · ${lost
      ? `absences: ${lost} of expected goals` : "no absences that count"}`,

    // ---------------------------------------------------------------- compare odds
    "price.title": "Compare odds",
    "price.avg": "Average",
    "price.best": "Best",
    "price.goals": (over, line) => `${over ? "Over" : "Under"} ${line}`,
    "price.tag": (pick, min) => `${pick}: below the minimum (${min})`,
    "price.ok": (pick, b365, min) => `<b>${pick}: reaches the minimum.</b> Bet365 pays ${b365} and you need ${min} to break even in the long run.`,
    "price.other": (pick, b365, min, best) => `<b>${pick}: below the minimum at Bet365.</b> It pays ${b365} and you need ${min} to break even in the long run. The best odds on the market are ${best}.`,
    "price.low": (pick, b365, min, best, compared) => `<b>${pick}: below the minimum.</b> You need ${min} to break even in the long run. Bet365 pays ${b365}${compared ? ` and the best odds on the market are ${best}` : ""}.`,
    "price.raw": " For goals this uses the model's uncorrected probability, which tends to be optimistic.",
    "price.points": (over, line) => `${over ? "Over" : "Under"} ${line}`,
    "price.nba.win": "Winner",
    "price.nba.total": "Points",
    "price.nba.spread": "Handicap",
    "price.nba.ok": (pick, min, best, house) => `<b>${pick}: the minimum odds are ${min}.</b> The best on the list is ${house}, at ${best}. Bet365 is not on it: if it pays less than ${min}, you lose in the long run even if the model's probability is right.`,
    "price.nba.low": (pick, min, best, house) => `<b>${pick}: no bookmaker reaches the minimum.</b> You need ${min} to break even in the long run and the best is ${house}, at ${best}.`,
    "price.nba.note": "Odds from The Odds API. In green, the best in each column; in small print, the line of bookmakers that use a different one. They may have changed, and some are from the bookmaker's site in another country: check before betting. The minimum uses the model's uncorrected probability, which may be optimistic.",
    "price.note": "Odds collected by football-data.co.uk. They may have changed, and the best may come from a bookmaker not available in Spain: check before betting.",

    // ---------------------------------------------------------------- recent form
    "form.letter": { W: "W", D: "D", L: "L" },
    "form.result": { W: "win", D: "draw", L: "loss" },
    "form.possession": (v) => `possession ${v}`,
    "form.shots": (n, on) => `shots ${n}${on != null ? ` (${on} on target)` : ""}`,
    "form.corners": (n) => `corners ${n}`,
    "form.venue": { H: "at home", A: "away" },
    "form.noData": "no data",
    "form.rows": ["Possession", "Shots", "On target", "Shots against", "Corners", "Goals for", "Goals against"],
    "form.lastN": (n) => `Last ${n} matches`,
    "form.avg": "Average per match",
    "form.home": "Home",
    "form.away": "Away",
    "form.short": "form",
    // ---------------------------------------------------------------- referees
    "ref.title": (name) => `Referee: ${name}`,
    "ref.style": { strict: "Strict", lenient: "Lets play go on", average: "Average", fouls_not_cards: "Many fouls, few cards", cards_not_fouls: "Few fouls, many cards", new: "Few matches" },
    "ref.styleTitle": "Fouls and cards given compared with what was expected from the teams refereed",
    "ref.matches": (n) => `${n} matches`,
    "ref.avg": "Own average",
    "ref.expected": "This match",
    "ref.rows": ["Fouls", "Cards"],

    // ---------------------------------------------------------------- football: latest results
    "recent.empty": "No matches from this season have been evaluated yet.",
    "recent.pModel": "P. model",
    "recent.pBet365": "P. Bet365*",
    "recent.topScore": "Predicted score",
    "recent.until": (date) => `Results up to <b>${date}</b>. football-data.co.uk publishes results a few days
      late; the site picks them up in the next daily update.`,
    "recent.untilProv": (date, n) => `Official results up to <b>${date}</b>. football-data.co.uk publishes results a
      few days late; meanwhile, the ${n} matches marked <i>provisional</i> use ESPN's score, with the pre-match
      prediction and odds. They are replaced automatically by the official ones.`,
    "recent.prov": "provisional",
    "recent.provTitle": "ESPN score: football-data.co.uk has not published this result yet",
    "recent.note": `P. = probability each one gave to the actual result (in green, whoever gave it more).
      Predictions made only with data from before each matchday.`,

    // ---------------------------------------------------------------- football: league tab
    "league.title": (name) => `Upcoming ${name} matches`,
    "league.noMatches": `No upcoming matches published yet. football-data.co.uk publishes each matchday
      a few days in advance; the site updates automatically.`,
    "legend.bet365": "* Bet365 without margin",
    "league.flagged": (thr, fav, min, usesStyle, hasInjuries, corrected) => fav
      ? `<b>Value</b>: the model gives the Bet365 favourite more than ${thr} points above the bookmaker${min
          ? ` and also a probability of at least ${min}: a good price is not enough` : ""}.
        ${usesStyle ? `That probability already counts both teams' attacking play (shots, shots on target and corners,
        for and against)${hasInjuries ? " and the absences" : ""}. The referee does not count: no effect on goals has been found.` : ""}
        ${corrected ? `The tag shows the chance of hitting corrected with the backtest, because the model overrates these matches;
        it ends up very close to Bet365's, so «value» does not mean the bet is profitable.` : ""}
        No rule has clearly made money in the backtest (see <a href="#perf">Performance</a>).`
      : `Matches are flagged when the model gives an outcome more than
        ${thr} points above Bet365. In the backtest, betting on those gaps has lost money:
        the bookmaker is almost always right (see <a href="#perf">Performance</a>).`,
    "league.injuries": (src) => `<b>Absences</b>: injured, suspended and doubtful players (with their chance of playing)
      according to ${src}. Hover over (or long-press) a player to see the details.`,
    "league.injuriesFailed": "Absences could not be downloaded in this update: the model is unadjusted.",
    "league.injuriesNone": "Absences are only available for the Premier League: there is no free source for this league.",
    "league.form": (src) => `<b>Recent matches</b>: results (W/D/L, most recent on the left) and average possession,
      shots and corners in league matches, according to ${src}. Hover over (or long-press)
      each letter to see the match. They are for information only: the model does not use them.`,
    "league.formFailed": "Recent matches could not be downloaded in this update.",
    "league.referees": (src, corners) => `<b>Referee</b>: fouls and cards (yellow and red) per league match, and those expected in this one given
      the teams and the referee. ${corners ? "It also nudges expected corners (fewer with referees who give more fouls), but not goals." : "Goals and corners do not change."}${src ? ` Appointments: ${src}.` : ""}`,
    "league.adjNone": "They are for information only: the model does not take them into account in this update.",
    "league.adj": (a) => `<b>Model</b> = Dixon-Coles adjusted for absences: each absence takes off its team's expected goals
      ${a.scale} × its share of the team's xG + xA this season (which already weighs minutes played:
      if they have barely played, their absence is already in the model) × the probability that they do not play${a.keepTotal
        ? ". The match's total goals are preserved: absences change who dominates, not how many goals there are" : ""}.
      Goalkeepers and defenders only count for their attacking output. It is an approximation: it knows nothing of
      rotation or of who replaces whom.${a.gap ? ` Today, across ${a.gap.matches} match${a.gap.matches === 1 ? "" : "es"} with odds, the model
      with absences is on average ${a.gap.withInj} pp from Bet365 (1X2), against ${a.gap.without} pp
      without them.` : ""} The parameters were chosen by moving closer to the market, not to results; whether it really
      improves will show in <a href="#perf">Performance</a>.`,

    // ---------------------------------------------------------------- absences
    "inj.title": "Absences",
    "inj.none": "no absences",
    "inj.status": { "Out": "out", "Suspended": "suspended", "Injured Reserve": "injured (IR)", "Day-To-Day": "day-to-day", "Doubtful": "doubtful", "Questionable": "questionable" },
    "inj.return": (d) => `Expected return: ${d}`,
    "inj.pointsTitle": "Points the model takes off the team for this absence",
    "inj.points": (v) => `−${v} pts`,

    // ---------------------------------------------------------------- NBA
    "nba.barLabel": (h, a) => `Home ${h}, away ${a}`,
    "nba.badgeTitle": (v) => `The model gives ${v} more than margin-free Pinnacle`,
    "nba.badge": (side, v, p) => `Value on ${side}: ${p} (${v})`,
    "nba.diff": (model) => `${model} − Pinnacle:`,
    "nba.odds": (h, a) => `(odds ${h} / ${a})`,
    "nba.noOdds": "No Pinnacle odds for this game yet.",
    "nba.eloOnly": (home, lost) => `Without absences: home ${home} · ${lost ? `absences: ${lost}` : "no absences that count"}`,
    "nba.lostPts": (v, team) => `−${v} pts ${team}`,
    "nba.playoffs": "playoffs",
    "nba.spreadTitle": "Expected points margin",
    "nba.spread": "Exp. margin",
    "nba.eloTitle": "Home – away Elo",
    "nba.b2bTitle": "Teams that played the day before",
    "nba.no": "no",
    "nba.recentEmpty": "No games from this season yet.",
    "nba.pElo": "P. Elo",
    "nba.pPinnacle": "P. Pinnacle*",
    "nba.spreadPred": "Pred. margin",
    "nba.spreadReal": "Actual margin",
    "nba.recentNote": `P. = probability each one gave to the winner (in green, whoever gave it more).
      Points margins from the home team's point of view. Each game's Elo is computed only from earlier results.`,
    "nba.adjFailed": "Elo could not be adjusted for absences in this update.",
    "nba.adj": (a) => `<b>Model</b> = Elo and points model, adjusted for absences: each absent player takes off
      ${a.ppgs} points per Game Score point (stats from ${a.source}) above a
      replacement player (${a.repl}), weighted by the probability that they do not play and the share of the
      season they have played: if they have barely played, their absence is already in the Elo. It is an approximation:
      it knows nothing of rotation or of who replaces whom.${a.offense ? ` Absences also take points off: ${a.offense} of what each one costs is points their team stops scoring and the rest is extra points for the opponent, so the expected total drops.` : ""}${a.gap ? ` Today, across ${a.gap.games} games with odds, the adjustment
      leaves the model on average ${a.gap.withInj} pp from Pinnacle, against ${a.gap.without} pp for Elo alone.` : ""}
      Those parameters were chosen by moving closer to the market; whether they really improve it will show in
      <a href="#perf">Performance</a> once games with recorded absences have been played.`,
    "nba.pts": "Exp. points",
    "nba.ptsTitle": "Expected points for each team (home – away): total from the points model split with the model's expected margin",
    "nba.total": "Exp. total",
    "nba.totalNoInj": (v) => `without absences ${v}`,
    "nba.totalTitle": (sd) => `Expected total points (attack and defence model per team). Standard deviation ≈ ${sd} points`,
    "nba.over": (line) => `Over ${line}`,
    "nba.overTitle": "Model probability of going over Pinnacle's total points line (and margin-free Pinnacle)",
    "nba.line": "Line",
    "nba.noLine": "no odds",
    "nba.totalPred": "Pred. total",
    "nba.totalReal": "Actual total",
    "nba.pointsNote": (days) => `<b>Expected points</b>: like goals in football, each team has an attack and a defence
      strength (plus home advantage and back-to-backs), fitted on its games from the last ${days ?? 730} days, with
      recent games weighing more. That gives the <b>total</b>; the split between the two teams uses the model's expected
      margin (Elo blended with this points model, with absences), the same one behind the win probability. <b>Over</b>: probability of beating Pinnacle's total points line,
      from a normal with the standard deviation of the model's past errors.`,
    "nba.title": "Upcoming NBA games",
    "next.break": (name, when) => `<b>${name}</b> is on a break: back on ${when}.`,
    "next.match": (name, when) => `<b>${name}</b>: next match on ${when}.`,
    "next.soon": "Predictions will appear here as soon as the matches are published.",
    "next.title": "Leagues with no published matches yet",
    "next.itemBreak": (name, when) => `<b>${name}</b> is back on ${when}`,
    "next.itemMatch": (name, when) => `<b>${name}</b> plays on ${when}`,
    "nba.noMatches": "No NBA games in the coming days.",
    "nba.reference": (since) => `The reference is margin-free <b>Pinnacle</b>: Bet365 is not available for the NBA on
      The Odds API. There are no free historical odds, so the comparison with Pinnacle only covers games with
      odds saved ${since}.`,
    "legend.pinnacle": "* Pinnacle without margin",
    "nba.flagged": (thr, b2b, min) => `<b>Value</b>: the model gives a team more than
      ${thr} points above Pinnacle${min ? ` and at least a ${min} chance of winning` : ""}. Pinnacle is one of the sharpest bookmakers: the gap is
      usually a model error (injuries, rest, rotation), not an opportunity.
      Games that the <a href="#vm">value matrix</a> marks as VALUE or REVIEW are highlighted too.
      <b>Exp. margin</b>: points by which the favourite is expected to win. <b>Back-to-back</b>: a team that played
      the day before (Elo takes ${b2b} points off it).`,
    "nba.injuries": (src, updated) => `<b>Absences</b>: injuries and rest according to ${src}${updated
      ? ` (updated ${updated})` : ""}. Hover over (or long-press) a player to see the details.`,
    "nba.injuriesFailed": "Absences could not be downloaded in this update.",

    // ---------------------------------------------------------------- value matrix
    "status": { "VALOR": "VALUE", "REVISAR": "REVIEW", "SIN VALOR": "NO VALUE", "POCO PROBABLE": "UNLIKELY", "SIN DATOS": "NO DATA", "SIN CUOTA": "NO ODDS" },
    "vm.side": { over: "Over", under: "Under" },
    "vm.overUnder": "Over/under",
    "vm.over": "over",
    "vm.margin": (m) => `margin ${m}`,
    "vm.noMatches": `No upcoming matches published yet. football-data.co.uk
      publishes each matchday a few days in advance.`,
    "vm.th.market": "Market",
    "vm.th.line": "Line",
    "vm.th.odds": (b) => `Odds (${b})`,
    "vm.th.projection": "Projection",
    "vm.th.projSub": "model / xG",
    "vm.th.pModel": "P. model",
    "vm.th.pFair": "P. fair market",
    "vm.th.ev": "EV",
    "vm.th.stake": "Stake",
    "vm.th.winner": "Winner",
    "vm.th.spread": "Exp. margin",
    "vm.th.spreadSub": "Elo favourite, points",
    "vm.th.projCorners": "home + away",
    "vm.th.pOver": "P. over",
    "vm.th.pUnder": "P. under",
    "vm.b2b": (teams) => `2nd day in a row: ${teams}`,
    "vm.favourite": "favourite",
    "vm.nbaHistTitle": (b) => `NBA · winner against ${b}`,
    "vm.nbaHistNote": (n, since) => `Only ${n} finished games with saved odds${since
      ? ` (since ${since})` : ""}: there are no free historical NBA odds, so this record starts when the
      project began saving them. With so few games the figures are pure noise and say nothing yet about whether
      the signals work; they will become meaningful over the months.`,
    "vm.whyTitle": "The why",
    "vm.whyWins": (team) => `${team} to win`,
    "vm.whyNone": "No match meets the VALUE conditions right now.",
    "vm.reviewTitle": "What does REVIEW mean?",
    "vm.reviewText": `When the model departs from the market by more than 12 points, or gives more than 75% to something
      the market puts below 65%, the model is most likely missing information (absences, rotation, motivation,
      weather…) that the bookmaker does have. It happens often in the NBA: Elo does not know who is injured or
      resting. No stake is suggested: check what is going on before trusting it.`,
    "vm.historyTitle": "Track record",
    "vm.historyEmpty": "No track record computed yet.",
    "vm.historyBacktest": (range) => `Track record (backtest ${range})`,
    "vm.range": (a, b) => `${a} to ${b}`,
    "vm.historyText1": (v, u, review) => `Every football backtest match with over/under 2.5 odds has been
      classified with the same rules as the table, with predictions made only with data from before each matchday
      and betting 1 unit on the chosen side. VALUE picks hit ${v.hits} (ROI ${v.roi})${u ? ` and UNLIKELY ones ${u.hits} (ROI ${u.roi})` : ""}.
      Requiring a high probability raises the hit rate but does not prove a profit: with this sample, a ROI of a few points is chance.
      ${review != null ? `REVIEW picks come out positive, but there are only ${review} of them: with that sample the result
      is compatible with chance and should not be read into.` : ""}`,
    "vm.historyText2": (llModel, llB365, roi, bets) => `In the backtest the model is somewhat behind Bet365 on over/under 2.5 (log loss
      ${llModel} against ${llB365}; lower is better), and 1X2 "value bets" gave an ROI of
      ${roi}${bets != null ? ` over ${bets} bets` : ""}. When the model is far from the bookmaker,
      it is almost always the model that is wrong.`,
    "vm.cornersTitle": "Does the corners projection work?",
    "vm.th.league": "League",
    "vm.th.llNB": "Log loss NB",
    "vm.th.base": "Base rate",
    "vm.th.dispersion": "Dispersion r",
    "vm.th.meanPred": "Mean predicted / actual",
    "vm.cornersText": (line) => `Walk-forward backtest of P(over ${line} corners): each week the projection uses only
      earlier matches. It is compared with the base rate (the share of matches with more than ${line} in previous
      seasons) and with a Poisson of the same mean; lower is better. The improvement is small or none: the
      projection adds little to "what is normal in the league". The high dispersion r (variance = μ + μ²/r) shows
      that total corners are close to a Poisson once the mean is known. For the projection not to do worse than
      the base rate, each team's factors have to be shrunk heavily towards the mean; those parameters were chosen
      with this same backtest, so the figures are somewhat optimistic.
      The source has no corners odds, so no value is computed here (NO ODDS).`,
    "vm.loadError": "Could not load the value matrix.",
    "vm.th.projPts": "total (home – away)",
    "vm.nbaTotalsTitle": "NBA · total points (over/under)",
    "vm.nbaTotalsNote": (b) => `${b}'s total points line against the points model. Same rules as the goals over/under;
      without a saved line the game shows as NO ODDS with the projection.`,
    "vm.nbaTotalsHistTitle": (b) => `NBA · total points against ${b}`,
    "vm.whyPoints": (side, line) => `${side} ${line} points`,
    "why.nbaTotalMarket": (side, line) => `${side} ${line} points`,
    "why.nbaTotalContext": (total, home, h, away, a) => `The model expects ${total} points (${home} ${h}, ${away} ${a}).`,
    "why.nbaTotalInjuries": (v) => `Absences take ${v} points off the total.`,
    "vm.nbaTitle": "NBA · game winner",
    "vm.nbaNote": (b) => `${b} publishes NBA odds roughly a day before each game; until then the game shows
      as NO ODDS and only the Elo favourite is shown.`,
    "vm.goalsTitle": (name, line) => `${name} · over/under ${line} goals`,
    "vm.cornersSub": (name) => `${name} · corners (no odds)`,
    "vm.intro": (r) => `Matrix computed automatically and deterministically from the models and the margin-free
      odds of Bet365 (football)${r.nbaBook ? ` and ${r.nbaBook} (NBA)` : ""}. <b>VALUE</b>: EV &gt; ${r.evMin}, the model between
      ${r.edgeMin} and ${r.edgeMax} points above the market${r.minProb ? ` and a probability of at least ${r.minProb}. <b>UNLIKELY</b>: the price is good but the probability falls short of that` : ""}. <b>REVIEW</b>: gap &gt; ${r.edgeMax}
      points, or model &gt; ${r.reviewModel} with market &lt; ${r.reviewMarket}.
      <b>Stake</b>: quarter Kelly capped at ${r.cap} of the bankroll. This is not betting advice: in the
      backtest these signals have not made money (see the track record below).`,
    "vm.legendEv": "EV = P. model × odds − 1",
    "vm.legendProj": "Projection: model expected goals / from this season's xG (— if no xG)",
    "vm.legendScroll": "Swipe the table sideways on mobile",

    // The why (built here from the numbers in value_matrix.json).
    "why.goalsMarket": (side, line) => `${side} ${line} goals`,
    "why.goalsContext": (total, xg) => `The model projects ${total} goals${xg != null
      ? ` and this season's xG ${xg}` : ""}.`,
    "why.nbaMarket": (team) => `a ${team} win`,
    "why.nbaSpread": (fav, pts) => `The model expects ${fav} to win by ${pts} points.`,
    "why.nbaB2b": (teams) => `Playing the second day in a row: ${teams}.`,
    "why.nbaInjuries": (parts) => `Absences take off ${parts}.`,
    "why.nbaInjury": (pts, team) => `${pts} points from ${team}`,
    "why.base": (pm, market, book, pf, diff) => `The model gives ${pm} to ${market} and margin-free ${book} ${pf} (${diff} points).`,
    "why.value": (odds, ev, stake, cap) => `At odds of ${odds}, the expected value is ${ev} per unit;
      quarter Kelly suggests ${stake} of the bankroll (cap ${cap}).`,
    "why.reasonEdge": (pts) => `the gap exceeds ${pts} points`,
    "why.reasonExtreme": (model, market) => `the model is above ${model} where the market is below ${market}`,
    "why.review": (reasons) => `Flagged for review because ${reasons}: most likely the model is missing information,
      not the market being wrong.`,

    // ---------------------------------------------------------------- performance
    "perf.loadError": "Could not load the backtest summary.",
    "perf.btTitle": "Backtest: previous seasons",
    "live.title": "Live this season",
    "live.loadError": "Could not load the live tracking.",
    "live.empty": `No finished matches with a prediction saved before kick-off yet. They are saved from
      4 December 2026; figures will appear as matches are played.`,
    "live.intro": (n, since, book) => `What was actually published: the site's last prediction before each match,
      saved since ${since} and checked against the official result (or ESPN's, marked provisional, until football-data publishes it). ${n} matches played. Not a backtest: nothing
      is refitted after the fact. ${book ? `The bookmaker is ${book} without margin.` : ""}`,
    "live.noBook": "No bookmaker odds saved",
    "live.sameMatches": (n, v) => `model ${v} on those ${n}`,
    "live.sample": `Still a small sample: with a few dozen matches the gap between model and bookmaker is mostly
      noise. What matters is the trend over the weeks.`,
    "live.diff": (book, n, d, lo, hi) => `<b>Model − ${book}</b> in log loss, on the same ${n} matches: ${d}
      (95% confidence interval: ${lo} to ${hi}). Negative = the model is doing better.`,
    "live.diffNoise": `The interval includes 0: with these matches the gap cannot yet be told apart from luck.`,
    "live.diffBetter": `The interval is below 0: the model is doing better than the bookmaker with reasonable confidence.`,
    "live.diffWorse": `The interval is above 0: the bookmaker is doing better than the model with reasonable confidence.`,
    "margin.proportional": "proportional normalisation",
    "margin.shin": "Shin's method, which takes more margin off the underdogs",
    "margin.power": "power method, which takes more margin off the underdogs",
    "live.chartLabel": "Cumulative log loss of the model and the bookmaker by week",
    "live.chartX": "Week (Monday)",
    "live.chartY": "Cumulative log loss (lower is better)",
    "live.chartFooter": (n) => `${n} matches that week`,
    "live.recentTitle": "Latest hits and misses",
    "live.recentNote": `Each side's favourite (most likely result) and its probability; ✓ if it came true. With draws
      the favourite often misses even when the probability was sensible, which is why log loss and Brier matter more.`,
    "live.hit": "Hit",
    "live.miss": "Miss",
    "live.book": "Bookmaker",
    "perf.title": "Model performance",
    "perf.intro": (n) => `Each week the model is trained only on earlier matches and predicts that week's matches.
      ${n} matches evaluated.`,
    "perf.ll1x2": "Log loss 1X2 (lower is better)",
    "perf.brier1x2": "Brier 1X2 (lower is better)",
    "perf.llOu": (line) => `Log loss over/under ${line}`,
    "perf.roi": "Simulated ROI (for information only)",
    "perf.close": "closing",
    "perf.hitProb": (model, shown, real) => `On matches flagged as value the model said ${model} on average and ${real} hit.
      That is why the «value» tag shows the corrected probability, which would have said ${shown}.`,
    "perf.calibTitle": "Calibration",
    "perf.calibText": `If the model is well calibrated, of the outcomes it gives 40% to, roughly 40% happen:
      the points should fall on the diagonal.`,
    "perf.calibLabel": "Calibration curve",
    "perf.bySeason": "By season",
    "perf.llModel": "Log loss model",
    "perf.llBet365": "Log loss Bet365",
    "perf.brierModel": "Brier model",
    "perf.brierBet365": "Brier Bet365",
    "perf.howTo": "How to read this",
    "perf.howItems": (p) => [
      `<b>Log loss</b> penalises giving little probability to what happens; <b>Brier</b> is the squared error of the
        probabilities. For both, lower is better. Giving 1/3 to each outcome scores ${p.uniform} log loss.`,
      `<b>Bet365</b> is compared without margin (${t("margin." + (p.margin ?? "proportional"))}) using the odds available
        before the match and the closing odds.`,
      `The model is <b>behind Bet365</b>, as expected: the bookmaker factors in injuries, line-ups and
        much more information. The goal is to get close, not to beat it.`,
      p.fav
        ? `The <b>ROI</b> bets 1 unit on the Bet365 favourite when the model gives it more than ${p.threshold}
          points above the bookmaker${p.min ? ` and at least a ${p.min} probability` : ""}. The rule was chosen with 2023-24 and 2024-25. On flagged matches the
          model tends to be too optimistic, and with this sample a ROI of a few points is chance.`
        : `The <b>ROI</b> bets 1 unit on every outcome where the model beats Bet365 by more than
          ${p.threshold} points. It is negative: those gaps are usually model errors.`,
      ...(p.market ? [`${p.market} of each team's strength comes from what Bet365 expected of it in its <b>previous</b> matches
        (closing odds), and the rest from its goals and shots on target. The odds of the match being predicted are not used, but the
        model is no longer a fully independent opinion from the bookmaker's.`] : []),
      `Parameters: ${p.type}, decay ξ = ${p.xi}/day, ${p.window}-day window${p.shots
        ? `, shots on target weighted at ${p.shots}%${p.sharpen ? ` and confidence in favourites ×${p.sharpen}` : ""}` : ""}${p.style ? ", plus each team's attacking play" : ""}.
        They were chosen with the 2023-24 and 2024-25 seasons of this same backtest, so the figures for those
        seasons are somewhat optimistic.`,
    ],
    "perf.injTitle": "Absence adjustment",
    "perf.injEmptyFootball": `Each match's absence adjustment has been saved before kick-off since 14 December 2026.
      Once there are finished matches with the adjustment recorded, the model with and without absences will be compared here.`,
    "perf.llWithInj": "Log loss 1X2 with absences",
    "perf.brierWithInj": "Brier 1X2 with absences",
    "perf.withoutInj": "Without absences",
    "perf.nMatches": (n) => `${n} matches`,
    "perf.nGames": (n) => `${n} games`,
    "perf.injFootballNote": (adjusted, better) => `Premier League matches played with the adjustment saved before kick-off
      (${adjusted} with at least one absence that counts). ${better
        ? "So far the adjustment improves on the model without absences" : "So far the adjustment does not improve on the model without absences"};
      with few matches the difference may be noise.`,
    "perf.scopeLabel": "Competition",
    "perf.scopeFootball": "Football",
    "perf.llWithOdds": "Log loss in games with odds",
    "perf.brierWithOdds": "Brier in games with odds",
    "perf.smallSample": `Still a small sample: with a few hundred games the differences are not conclusive.`,
    "perf.noPinnacle": (since) => `No finished games with saved Pinnacle odds yet. Odds are saved
      ${since} on every update; this comparison will fill in over time.`,
    "perf.ptsTitle": "Total points",
    "perf.ptsIntro": (n) => `Points model (attack and defence per team), refitted every day using only earlier games.
      ${n} games evaluated.`,
    "perf.ptsMae": "Mean total error (points)",
    "perf.ptsBase": "League average (30 days)",
    "perf.ptsTeam": "Mean error per team",
    "perf.ptsBias": (b) => `total bias ${b}`,
    "perf.ptsCoverage": "Totals inside the 80% interval",
    "perf.ptsCoverage50": (v) => `inside the 50% one: ${v}`,
    "perf.ptsText": (sd) => `Mean error is the mean absolute difference between predicted and actual points. If the
      uncertainty is well measured (standard deviation ≈ ${sd} points), 80% of actual totals fall in the central 80%
      interval and 50% in the 50% one. The parameters were chosen with this same backtest.`,
    "perf.ptsMaeLine": "Mean error with saved line",
    "perf.ptsLlOver": "Over/under log loss",
    "perf.ptsNoPin": `Pinnacle's total points lines have been saved since December 2026. Once there are finished games with a
      line, the model will be compared with it here.`,
    "perf.nbaTitle": "NBA model performance",
    "perf.nbaIntro": (n, w) => `Elo is updated game by game and the points model is refitted every day, so each
      prediction only uses earlier results. ${n} games evaluated.${w ? ` The win probability blends Elo's expected points
      margin (${w.elo}) with the points model's (${w.points}); Elo alone would score ${w.eloLl} log loss on the same
      games.` : ""}`,
    "perf.ll": "Log loss (lower is better)",
    "perf.brier": "Brier (lower is better)",
    "perf.homeRate": "Historical home rate",
    "perf.favHits": "Favourite hit rate",
    "perf.alwaysHome": "Always the home team",
    "perf.vsPinnacle": "Against Pinnacle",
    "perf.vsPinnacleText": (since) => `Only games with odds saved ${since}
      (The Odds API has no free historical odds; Bet365 is not available for the NBA, hence Pinnacle).`,
    "perf.nbaCalibText": "Predicted home-win probability against the actual frequency.",
    "perf.nbaHowItems": (p) => [
      `The <b>historical home rate</b> gives every home team the share of home wins in previous seasons:
        it is the minimum to beat. <b>Random</b> (50%) scores ${p.coin} log loss.`,
      `Parameters: K = ${p.k}, home advantage ${p.homeAdv} Elo points,
        ${p.carry} of Elo carried over between seasons, penalty for playing the
        second day in a row ${p.b2b} points, ${p.ppe} Elo points ≈ 1 point of margin${p.travel ? `,
        and ${p.travel} Elo points per 1,000 km travelled more than the opponent since its previous game` : ""}.
        They are chosen with seasons earlier than the ones published here.`,
      "Elo and the points model only know results: they know nothing of injuries (apart from the absence adjustment for upcoming games), trades or motivation. The bookmakers do.",
    ],
    "perf.injEmptyNBA": `Each game's absences have been saved before tip-off since 14 December 2026. Once there are
      finished games with recorded absences, the model without absences will be compared here with the adjusted one.`,
    "perf.llInj": "Log loss with absences",
    "perf.brierInj": "Brier with absences",
    "perf.eloOnly": "Without absences",
    "perf.llSavedOdds": "Log loss with saved odds",
    "perf.injNBANote": (better) => `Only games with absences saved before tip-off. ${better
      ? "So far the adjustment improves on the model without absences" : "So far the adjustment does not improve on the model without absences"}; with few
      games the difference may be noise.`,
    "chart.missing": "Could not load the charting library.",
    "chart.perfect": "Perfect calibration",
    "chart.x": "Predicted probability (%)",
    "chart.y": "Actual frequency (%)",
    "chart.tooltip": (label, x, y, n) => `${label}: predicted ${x}, actual ${y} (${n})`,

    // ---------------------------------------------------------------- header summary
    "sum.toPlay": (n, per) => `<b>${n}</b> matches to play <span class="small">(${per})</span>`,
    "sum.flagged": (n) => `<b>${n}</b> flagged as value`,

    // ---------------------------------------------------------------- today
    "today.title": "What's on",
    "today.days7": "7 days",
    "today.hours": (h) => `${h} hours`,
    "today.badgeTitle": "Model probability and, in brackets, how far it is above the margin-free bookmaker",
    "today.wins": (team) => `${team} to win`,
    "today.over": (side, line) => `${side} ${line}`,
    "today.injTitle": (home, h, away, a) => `${home}: ${h.out} out, ${h.doubt} doubtful · ${away}: ${a.out} out, ${a.doubt} doubtful`,
    "today.inj": (h, a) => `Out ${h}–${a}`,
    "today.doubts": (n) => `(+${n} doubtful)`,
    "today.b2bTitle": "Played the day before",
    "today.over25": (line, p) => `+${line} goals ${p}`,
    "today.started": "Started",
    "today.more": "Details →",
    "today.moreLabel": (match, comp) => `See ${match} in ${comp}`,
    "today.today": "Today",
    "today.tomorrow": "Tomorrow",
    "today.noHighlights": (win) => `No highlighted matches in the next ${win}.`,
    "today.seeAll": (n) => `See all (${n})`,
    "today.noMatches": (win) => `No matches in the next ${win}.`,
    "today.next": (match, comp, when) => `Next up: <b>${match}</b> (${comp}), ${when}.`,
    "today.see7": "See the next 7 days",
    "today.missing": (list) => `Could not load the ${list} data; showing the rest.`,
    "today.windowLabel": "Time window",
    "today.whichLabel": "Which matches",
    "today.all": "All",
    "today.highlights": "Highlights",
    "legend.house": "* Bookmaker without margin",
    "today.note": `<b>Highlights</b>: the <a href="#vm">value matrix</a> flags VALUE or REVIEW, or in football
      a team has 3 or more players out. The yellow «Value on…» tag gives the model probability and, in
      brackets, how far it is above the bookmaker (in football, the chance of hitting corrected with the backtest): it only shows when the price is good and the pick is likely.
      In the backtest that raises the hit rate but does not prove a profit (see <a href="#perf">Performance</a>). <b>Form</b>: each team's latest
      matches, most recent on the left.`,
    "filter.search": "Search team",
    "filter.sort": "Sort:",
    "filter.byDate": "date",
    "filter.byValue": "model − bookmaker gap",
    "filter.byOver": (line) => `over ${line} goals`,
    "filter.byTotal": "total points",
    "filter.byEdge": "gap to the fair prob.",
    "filter.byPOver": "P(over)",
    "filter.value": "Only with value",
    "filter.vmValue": "Only VALUE or REVIEW",
    "filter.injuries": "Only with absences",
    "filter.today": "Only today",
    "filter.fav": "My teams",
    "filter.count": (n, total) => `${n} of ${total}`,
    "filter.none": "No match fits the filter.",
    "fav.add": (team) => `Add ${team} to My teams`,
    "fav.remove": (team) => `Remove ${team} from My teams`,
    "fav.help": "Mark teams with the ☆ star next to their name: they are saved in this browser.",
    "offline.banner": (ago) => `<strong>Offline:</strong> showing the last saved data${ago ? `, from ${ago}` : ""}.`,
    "tabs.compare": "Compare",
    "th.team": "Team",
    "st.title": "Standings and projection",
    "st.played": "P",
    "st.playedTitle": "Played",
    "st.points": "Pts",
    "st.gd": "GD",
    "st.gdTitle": "Goal difference",
    "st.form": "Form",
    "st.exp": "Final pts",
    "st.expTitle": "Expected points at the end of the season (mean of the simulations)",
    "st.record": "Record",
    "st.gb": "GB",
    "st.gbTitle": "Games behind the conference leader",
    "st.expRecord": "Final record",
    "st.expWinsTitle": "Expected wins and losses at the end of the regular season",
    "st.change": "Change",
    "st.changeTitle": "Change in expected points (or wins) since the projection a week ago",
    "st.changeSince": (d) => `“Change”: against the projection of ${d}.`,
    "st.noChange": "“Change” will appear once there is a projection from a week ago.",
    "st.zone.title": "Title",
    "st.zone.ucl": (a, b) => `Champions (${a}–${b})`,
    "st.zone.europe": (a, b) => `Europe (${a}–${b})`,
    "st.zone.relegation": "Relegation",
    "st.zone.relegation_playoff": (a) => `Play-off (${a}th)`,
    "st.zone.best": "1st conf.",
    "st.zone.playoffs": "Playoffs (1–6)",
    "st.zone.playin": "Play-in (7–10)",
    "st.conf.East": "Eastern Conference",
    "st.conf.West": "Western Conference",
    "st.zone.nfl.first_seed": "1st (bye)",
    "st.zone.nfl.division": "Division",
    "st.zone.nfl.playoffs": "Playoffs",
    "st.division": "Division",
    "st.div.East": "East",
    "st.div.North": "North",
    "st.div.South": "South",
    "st.div.West": "West",
    "st.pd": "PD",
    "st.pdTitle": "Point difference",
    "st.expWinsNFL": "Final wins",
    "st.noteNFL": (n, sims) => `Playoff order if the season ended today: 1 to 4 are the division winners and 5 to 7 the wild cards;
      the 1st skips the first round. Ties are broken with the NFL rules (head-to-head, division, common opponents,
      conference...). Projection: the ${n} remaining regular-season games are simulated ${sims} times with the model probability.`,
    "st.note": (n, sims, tb) => `Table from the published results (and ESPN provisional scores). Projection: the ${n} remaining matches are simulated ${sims} times with the model (Dixon-Coles scorelines). Current table tiebreak: ${tb === "head_to_head" ? "head-to-head, as in LaLiga" : "goal difference"}; in the simulations, points, goal difference and goals scored. European places are the usual ones: extra spots from coefficients or cups are not modelled.`,
    "st.noteNBA": (n, sims) => `Regular-season record (without the NBA Cup final or the play-in). Projection: the ${n} remaining games are simulated ${sims} times with the model probability; ties are drawn at random.`,
    "team.loading": "Loading…",
    "team.noData": "Team pages are generated in the next data update.",
    "team.notFound": "This team is not in this season's data.",
    "team.strength": (a, ra, d, rd) => `Attack ×${a} (${ra} in the league) and defence ×${d} (${rd}): they multiply goals scored and conceded against an average team (for defence, lower is better).`,
    "team.eloRank": (e, r, lg) => `Elo ${e}: #${r} in the ${lg}.`,
    "team.attack": "Attack",
    "team.defense": "Defence",
    "team.rankOf": (r) => `#${r} in the league`,
    "team.ppgFootball": "Points/match",
    "team.played": (n) => `${n} played`,
    "team.position": "Position",
    "team.expPoints": (p) => `${p} expected pts`,
    "team.ppg": "Points for",
    "team.oppg": (v) => `${v} against`,
    "team.oppgShort": "Points against",
    "team.homeAway": (h, a) => `home ${h} · away ${a}`,
    "team.projected": "Projection",
    "team.playoffs": (p) => `P(playoffs) ${p}`,
    "team.evo": "Model strength this season",
    "team.evoElo": "Elo this season",
    "team.season": "This season (per match)",
    "team.next": "Next matches",
    "team.recent": (n) => `Last ${n} matches`,
    "team.h2h": "Head to head (recent seasons)",
    "team.h2hWith": "Opponent:",
    "team.injuries": "Absences",
    "team.noInjuries": "No reported absences.",
    "team.gf": "Goals for",
    "team.ga": "Goals against",
    "team.shots": "Shots (for / against)",
    "team.shotsAgainst": "Shots against",
    "team.sot": "Shots on target",
    "team.corners": "Corners",
    "team.possession": "Possession",
    "team.last10": "Last 10",
    "team.home": "Home",
    "team.away": "Away",
    "team.opponent": "Opponent",
    "team.possShort": "Poss. %",
    "team.shotsShort": "Shots/on target",
    "team.cornersShort": "Corners",
    "team.noRecent": "No matches yet this season.",
    "team.noUpcoming": "No dated matches in the published schedule (football-data publishes the next round a few days ahead).",
    "team.noH2h": "They have not met in recent seasons.",
    "team.h2hSummary": (a, wa, d, b, wb) => `${a} ${wa} wins · ${d} draws · ${b} ${wb} wins`,
    "team.h2hSummaryNBA": (a, wa, b, wb) => `${a} ${wa} – ${wb} ${b}`,
    "team.note": "Data: football-data.co.uk (results, shots, corners) and ESPN (possession, recent matches only). * ESPN provisional score.",
    "team.noteNBA": "Data: balldontlie (results) and ESPN (absences). Next-game probabilities are the model's without absences.",
    "style.title": "Style",
    "style.blockTitle": "Team style: attacking and defensive",
    "style.label": { attacking: "Attacking", leaky: "Allows a lot", balanced: "Balanced", dominant: "Dominates", dominated: "Gets dominated", blunt: "Attacks little", defensive: "Defensive" },
    "style.match": { open: "Open game", normal: "Average-paced game", closed: "Tight game" },
    "style.stat": { shots: "shots", sot: "shots on target", corners: "corners", goals: "goals", fgm: "made baskets", fga: "field goal attempts", points: "points" },
    "style.col": { shots: "Shots", sot: "On target", corners: "Corners", fgm: "Baskets", fga: "Attempts" },
    "style.history": (list) => `(games like this average ${list})`,
    "style.explain": (a, c, nba) => `In ${nba ? "field goal attempts and made baskets" : "shots, shots on target and corners"}, against an average team: attacks ${a} and allows ${c}.`,
    "style.same": "the same",
    "style.diffPct": (v, more) => `${v} ${more ? "more" : "less"}`,
    "style.attacks": "Attacks",
    "style.allows": "Allows",
    "style.axisDef": "← Defensive",
    "style.axisAtt": "Attacking →",
    "style.note": (nba) => `Measured by ${nba ? "field goal attempts and made baskets, not points" : "shots, shots on target and corners, not goals"}. “Attacks” and “Allows” compare what each team creates and gives up with the league average, allowing for its opponents. The other columns are this season's average per game, for / against. “Allows a lot” and “Attacks little” are teams on one side because of their weak point. “Dominates” and “Gets dominated” attack far more or far less than they are attacked. ${nba ? "For information only: it does not change the predictions." : "The gap between how much each team attacks and is attacked counts in the 1X2; whether a game is open or tight is for information only."}${nba ? ` Data: <a href="https://github.com/sportsdataverse/hoopR-nba-data" rel="noopener">hoopR</a> (ESPN), CC BY 4.0.` : ""}`,
    "style.noteHistory": (o, no, c, nc, nba) => `In the backtest seasons, open games averaged ${o} (${no} games) and tight ones ${c} (${nc})${nba ? "" : ", all leagues combined"}.`,
    "tabs.calc": "Parlays",
    "calc.title": "Parlay calculator",
    "calc.intro": "Pick a bet from one or more matches to see how likely the model thinks it is and the odds you need for it to be worth it. It works for single bets too.",
    "calc.match": "Match",
    "calc.market": "Bet",
    "calc.pick": "Selection",
    "calc.line": "Line",
    "calc.m.win": (draw) => (draw ? "Result (1X2)" : "Winner"),
    "calc.m.total": (goals) => (goals ? "Over / under goals" : "Over / under points"),
    "calc.m.spread": "Handicap",
    "calc.over": "Over",
    "calc.under": "Under",
    "calc.wins": (team) => `${team} to win`,
    "calc.draw": "Draw",
    "calc.total": (over, line, goals) => `${over ? "Over" : "Under"} ${line} ${goals ? "goals" : "points"}`,
    "calc.add": "Add",
    "calc.swap": "Replace this match's pick",
    "calc.swapHelp": "You already have a pick from this match. Only one per match is allowed: two bets on the same match are related, so their probabilities can't be multiplied.",
    "calc.slip": "Your bet",
    "calc.empty": "You haven't added any selections yet.",
    "calc.noMatches": "There are no matches to play in the next few days.",
    "calc.remove": (what) => `Remove: ${what}`,
    "calc.clear": "Clear all",
    "calc.dropped": (n) => (n === 1 ? "One selection was removed: its match has started or is no longer listed." : `${n} selections were removed: their matches have started or are no longer listed.`),
    "calc.push": "If the result lands exactly on the line, the stake is returned.",
    "calc.prob": "Chance of winning",
    "calc.probAll": (n) => (n === 1 ? "A single selection" : `All ${n} have to come in`),
    "calc.fair": "Fair odds",
    "calc.fairSub": "You break even in the long run",
    "calc.min": "Minimum odds",
    "calc.minSub": (ev, n) => `With a ${ev} margin${n > 1 ? " per selection" : ""}`,
    "calc.minLeg": (odds) => `minimum odds ${odds}`,
    "calc.odds": "Total odds the bookmaker offers you",
    "calc.oddsBad": "Enter odds above 1, for example 1.85.",
    "calc.good": (ev) => `<b>Worth it.</b> If the model is right, you would gain ${ev} of your stake in the long run.`,
    "calc.unlikely": (ev, min) => `<b>Good odds, but unlikely.</b> In the long run they would return ${ev}, but the probability is below the ${min} this site requires to flag value.`,
    "calc.review": (p, house) => `<b>Check it.</b> The model says ${p} and those odds imply ${house}. With a gap that wide, the bookmaker probably knows something the model doesn't (an absence, for example), or the line isn't the same.`,
    "calc.bad": (min) => `<b>Not worth it.</b> You would need odds of at least ${min}.`,
    "calc.house": (p) => `According to the bookmakers' odds, without their margin: ${p}. They are usually more accurate than the model.`,
    "calc.stress": (pts, p) => `Errors multiply: if the model is ${pts} points too high on every selection, the real probability would be ${p}.`,
    "calc.rel": "Can these lines be trusted?",
    "calc.relText": "Past matches the model had not seen: how often the side it thought more likely came in, by the probability it gave. Ideally both figures match. For the NBA and NFL, lines up to 15 points above and below the expected result are tested.",
    "calc.relSays": "Model says",
    "calc.relGoals": "Goals 1.5 / 2.5 / 3.5",
    "calc.relTotal": (c) => `${c}: points`,
    "calc.relSpread": (c) => `${c}: handicap`,
    "calc.relN": (n) => `${n} lines`,
    "calc.note": "Probabilities come from the model, including the absences each sport takes into account. For the result of football matches flagged as value it uses the corrected probability, the same one as on the card. Selections from different matches are treated as independent. Your selections are stored only in this browser.",
    "compare.title": "Compare two teams",
    "compare.comp": "Competition:",
    "compare.team": "Team",
    "compare.same": "Pick two different teams.",
    "compare.ifPlayed": "If they met (model, no absences)",
    "compare.xg": (h, a) => `Expected goals ${h} – ${a}`,
    "compare.spread": (pts, team) => `Expected margin: ${pts} points to ${team}`,
    "compare.note": "Green marks the better of the two on each row. Attack and defence: model multipliers against an average team (for defence, lower is better).",
    "compare.noteNBA": "Green marks the better of the two on each row. Probability: current Elo with home advantage, no absences.",
    "team.shotsFor": "Shots",
    "cal.title": "📅 Matches in your calendar (Google, iPhone…)",
    "cal.subscribe": "Subscribe",
    "cal.copy": "Copy URL",
    "cal.copied": "Copied!",
    "cal.all": "All competitions",
    "cal.help": "Each match carries the model and bookmaker probabilities, and it updates itself with every site update. In Google Calendar: Other calendars → From URL, and paste the URL. Mark teams with ☆ to get their own calendar too.",
    "perf.nbaTuned": (tune, ev) => `Unbiased: the parameters were chosen with ${tune} and only ${ev} are published here, seasons that were not used to choose them.`,
    "perf.phaseTitle": "Regular season and playoffs",
    "perf.phaseText": "The playoffs (with the play-in) are few games and closer: the model uses the same parameters because a separate home advantage did not improve out of sample.",
    "perf.earlyTitle": "Start of the season",
    "perf.earlyText": (n, e) => `Games in which either team had played fewer than ${n} games that season, against the rest. Elo keeps part of the previous season's level${e ? ` and moves faster in each team's first ${e.games} games (K × ${e.mult})` : ""}.`,
    "th.phase": "Phase",
    "th.eloOnly": "Elo only",
    "th.homeRate": "Home rate",
    "phase.regular": "Regular season",
    "phase.playoffs": "Playoffs and play-in",
    "early.early": (n) => `First ${n} games`,
    "early.rest": "Rest",
    "nba.cover": (team, line) => `${team} ${line}`,
    "nba.coverTitle": (sd) => `Pinnacle handicap for the home team and the probability that it covers: the real margin is spread as a normal around the expected one, with standard deviation ≈ ${sd} points`,
    "vm.th.team": "Team",
    "vm.th.handicap": "Handicap",
    "vm.nbaSpreadsTitle": "NBA · handicap",
    "vm.nbaSpreadsNote": (b) => `${b}'s handicap against the model's expected margin (Elo with absences and points model), with a normal whose standard deviation is the backtest error. Same rules as the rest; if the result lands exactly on the line, the bet is refunded.`,
    "vm.nbaSpreadsHistTitle": (b) => `NBA · handicap against ${b}`,
    "vm.whyHandicap": (x) => `${x}`,
    "why.nbaSpreadMarket": (x) => `${x} covering the handicap`,
    "perf.spTitle": "Handicap",
    "perf.spIntro": (n) => `The expected points margin in ${n} backtest games. P(covers the handicap) comes from a normal around the expected margin; to be reliable, 50% and 80% of the real results should fall inside its 50% and 80% intervals.`,
    "perf.spRmse": "Margin error",
    "perf.spRmseSub": (sd) => `root mean squared error, in points · sd used ${sd}`,
    "perf.spCoverage": "Inside the 80% interval",
    "perf.spCoverage50": (v) => `50%: ${v}`,
    "perf.spLl": "P(covers) log loss",
    "perf.spNoPin": "Pinnacle handicap lines are stored since December 2026: once there are finished games with a line, the model's P(covers) will be compared with Pinnacle here.",
    "perf.clvTitle": "CLV: does the market move towards the model?",
    "perf.clvIntro": (n, since) => `Pinnacle odds at each game's first check (\"opening\") against the last one before tip-off (\"closing\"), in ${n} games since ${since}. With few games ROI is mostly luck; CLV is steadier: if odds move towards what the model said, the model sees something before the market.`,
    "perf.clvToward": "Movement towards the model",
    "perf.clvTowardSub": (share) => `mean in probability points · in favour in ${share} of games`,
    "perf.clvValue": "CLV of value picks",
    "perf.clvValueSub": (n, pos) => `${n} bets at the opening price · better than closing in ${pos}`,
    "perf.clvNone": "Closing odds are stored since December 2026 (a third daily check, close to tip-off). Once there are games with different opening and closing odds, CLV will appear here.",

    // ---------------------------------------------------------------- NFL
    "market": "Market",
    "theNFL": "NFL",
    "legend.market": "* Market without margin",
    "nfl.title": "Upcoming NFL games",
    "nfl.noMatches": "No NFL games in the coming days.",
    "nfl.week": (n) => `week ${n}`,
    "nfl.neutral": "neutral site",
    "nfl.bye": "Off a bye",
    "nfl.byeTitle": "Team coming off its bye week",
    "nfl.badgeTitle": (v) => `The model gives ${v} more than the margin-free market`,
    "nfl.diff": "Model − market:",
    "nfl.noOdds": "No odds for this game yet.",
    "nfl.overTitle": "Model probability of going over the total points line (and the margin-free market's)",
    "nfl.coverTitle": (sd) => `Handicap for the home team and the probability that it covers: the real margin is spread as a normal around the expected one, with standard deviation ≈ ${sd} points`,
    "nfl.qb": "Quarterbacks:",
    "nfl.qbBackup": "backup",
    "nfl.qbUnknown": "unconfirmed",
    "nfl.qbBackupTitle": (q) => `Not this season's regular starter (${q}): the model takes points off the team`,
    "nfl.pMarket": "P. market*",
    "nfl.spreadMarket": "Market margin",
    "nfl.reference": `The reference is the margin-free <b>market line</b> that nflverse publishes with the results.
      It does not say which bookmaker it comes from, so it is neither Bet365 nor Pinnacle.`,
    "nfl.note": (p) => `Games are flagged when the model gives a team more than ${p.threshold} points above the market${p.min ? ` and at least a ${p.min} chance of winning` : ""}. The gap
      is usually a model error: it only sees results${p.market ? ", the lines of earlier games" : ""} and who plays quarterback, not the other injuries or
      the weather; in the backtest that edge is not proven
      (<a href="#perf">Performance</a>). Elo adds ${p.homeAdv} points to the home team (0 at a neutral site) and ${p.bye} to a
      team coming off its bye if the opponent is not, and takes ${p.qb} (about ${p.qbPoints} points on the scoreboard) off a team
      playing a backup quarterback. Absences come from ESPN and only include regular players. The <b>total</b> comes from an attack and defence model per
      team, ${p.market ? `fitted ${p.market} to what the market expected of each team in earlier games. The expected margin is ${p.elo} Elo's and the rest that model's` : "split with Elo's expected margin"}.`,
    "team.noteNFL": "Data: nflverse (results and schedule) and ESPN (absences of regular players). Of the absences, the model only counts the starting quarterback.",
    "team.noUpcomingNFL": "No games left in the published schedule.",
    "perf.nflTitle": "NFL model performance",
    "perf.nflIntro": (n, ties, w) => `Elo is updated game by game, so each prediction only uses earlier results.
      ${n} games evaluated, all with odds; the ${ties} ties do not count.${w ? ` The probability blends Elo's points margin (${w.elo})
      with the points model's (${w.points}); Elo alone would score ${w.eloLl} log loss.` : ""}`,
    "perf.nflText": (thr, min) => `The reference is the closing market (the last line before the game), the hardest one to match.
      ROI: 1-unit bets at those odds when the model is more than ${thr} points above the market${min ? ` with at least a ${min} probability` : ""}.`,
    "perf.nflSpread": "Mean margin error (points)",
    "perf.llMarket": "Market log loss",
    "perf.nflHowItems": (p) => [
      `The <b>historical home rate</b> gives every home team the share of home wins in previous seasons:
        it is the minimum to beat. <b>Random</b> (50%) scores ${p.coin} log loss.`,
      `Parameters: K = ${p.k}, home advantage ${p.homeAdv} Elo points, ${p.bye} for coming off a bye, −${p.qb} for playing a backup quarterback, ${p.carry} of Elo carried
        over between seasons, and ${p.ppe} Elo points ≈ 1 point of margin.`,
      ...(p.market ? [`The points model is fitted ${p.market} to the points the market expected of each team in <b>earlier</b> games. The line of the game being predicted is not used.`] : []),
      "The model knows results and who plays quarterback, but nothing of other injuries or the weather. The bookmakers do.",
    ],
  },
};

// Idioma activo: el guardado; si no hay, el del navegador (inglés si empieza por "en"); por defecto, español.
export let LANG = (() => {
  let saved = null;
  try { saved = localStorage.getItem("lang"); } catch { /* sin persistencia */ }
  if (saved && I18N[saved]) return saved;
  const nav = String((navigator.languages && navigator.languages[0]) || navigator.language || "").toLowerCase();
  return nav.startsWith("en") ? "en" : "es";
})();

export const LOCALE = () => LANGS[LANG];

// Cambia el idioma activo (los módulos que importan LANG ven el nuevo valor).
export function setLanguage(lang) { if (I18N[lang]) LANG = lang; }

export function t(key, ...args) {
  const v = I18N[LANG][key] ?? I18N.es[key];
  if (v === undefined) { console.warn(`i18n: falta la clave ${key}`); return key; }
  return typeof v === "function" ? v(...args) : v;
}

// Textos fijos de index.html: data-i18n (texto), data-i18n-html (HTML) y data-i18n-aria (aria-label).
export function applyStaticTexts() {
  document.documentElement.lang = LANG;
  document.title = t("doc.title");
  document.querySelector('meta[name="description"]')?.setAttribute("content", t("doc.description"));
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-html]").forEach((el) => { el.innerHTML = t(el.dataset.i18nHtml); });
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nAria)));
  document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === LANG)));
}
