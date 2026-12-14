# Following the Money: How Venture Capital Is Shifting Across Industries

DS4200 · Fall 2026 — Linxuan Huang, Nathan Dougherty, Alan Verreault

**Website:** https://averreault.github.io/ds4200_vc/ (served by GitHub Pages from `index.html`)

The project compares venture capital allocation across industries in two eras:

| Dataset | File | Coverage |
|---|---|---|
| Crunchbase 2015 export (all startups) | `data/crunchbase_rounds_2015.csv` | 114,949 rounds → 81,883 cleaned (2005–2014) |
| AI startup funding sample | `data/ai_startup_funding_sample.csv` | 5,000 rounds → 4,515 cleaned (2021–2025) |

## Visualizations
| # | Chart | Tool |
|---|---|---|
| 1 | Allocation over time: stacked area, side by side | Altair |
| 2 | Growth / decline by industry: diverging bars | Altair |
| 3 | Industry → subsector treemap with zoom | D3 |
| 4 | Funding vs. deal count: scatterplot, side by side | Altair |
| 5 | Funding-stage mix: heatmap, side by side | Altair |
| 6 | Geography: choropleth maps + country-rank slope chart | Altair |

## Layout
- `index.html`, `assets/` – the website (`specs.js` and `treemap_data.js` are generated)
- `src/vc_data.py` – loading, cleaning and harmonizing both datasets
- `src/vc_charts.py` – all Altair charts and the treemap data
- `build_site.py` – regenerates `assets/*.js` and the standalone charts in `charts/`
- `notebooks/final_visualizations.ipynb` – walks through the data and shows every Altair chart
- `notebooks/vc_viz_*.ipynb`, `charts/early_drafts/` – first drafts of Viz 1 and 4
- `docs/` – proposal, peer review feedback, and the design/reflection Word document

## Rebuild
```bash
pip install -r requirements.txt
python build_site.py
```
Then open `index.html` in a browser (an internet connection is needed for the Vega/D3 CDN scripts and the world map).
