# Predictor deportivo

Modelo estadístico (Poisson / Dixon-Coles para fútbol, Elo para NBA) que calcula probabilidades para los próximos partidos de **LaLiga**, **Premier League** y **NBA**, y las compara con las probabilidades implícitas (sin margen) en las cuotas de Bet365.

Los resultados se publican en GitHub Pages (carpeta `docs/`) y se actualizan con GitHub Actions.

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

Datos de fútbol: [football-data.co.uk](https://www.football-data.co.uk/). Detalles de diseño en [CLAUDE.md](CLAUDE.md).
