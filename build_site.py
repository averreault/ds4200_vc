"""Build the website's chart specs and data.

    pip install -r requirements.txt
    python build_site.py

Writes:
  assets/specs.js          Vega-Lite specs for the five Altair charts (window.VC_SPECS)
  assets/treemap_data.js   hierarchy for the D3 treemap (window.VC_TREEMAP)
  charts/*.html            each Altair chart as a standalone page
  charts/summary.json      numbers quoted in the page text
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import vc_charts as vc  # noqa: E402
from vc_data import load_all, ERAS, GROUP_ORDER  # noqa: E402


def main():
    df, meta = load_all()
    charts = {
        "allocation": vc.viz1_allocation(df),
        "scatter": vc.viz4_funding_vs_deals(df),
        "growth": vc.viz2_growth(df),
        "stages": vc.viz5_stage_heatmap(df),
        "geography": vc.viz6_map(df),
    }
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "charts").mkdir(exist_ok=True)
    specs = {k: c.to_dict() for k, c in charts.items()}
    (ROOT / "assets" / "specs.js").write_text("window.VC_SPECS = " + json.dumps(specs, separators=(",", ":")) + ";\n")
    for k, c in charts.items():
        c.save(str(ROOT / "charts" / f"{k}.html"))

    tm = vc.treemap_data(df)
    (ROOT / "assets" / "treemap_data.js").write_text("window.VC_TREEMAP = " + json.dumps(tm) + ";\n")

    # ---- numbers for the write-up ----
    summary = {"meta": meta, "eras": {}}
    _, growth = vc.growth_table(df)
    for era in ERAS:
        g = df[df["era"] == era]
        ind = g.groupby("industry").agg(rounds=("year", "size"), funding_b=("amount_usd", lambda s: s.sum() / 1e9),
                                        median_m=("amount_usd", lambda s: s.median() / 1e6))
        ind["share"] = ind["funding_b"] / ind["funding_b"].sum()
        by_year = g.groupby("year").agg(rounds=("year", "size"), funding_b=("amount_usd", lambda s: s.sum() / 1e9))
        ctry = g.groupby("country")["amount_usd"].sum()
        mega = g[g["is_mega"]]
        summary["eras"][era] = {
            "rounds": int(len(g)), "years": [int(g.year.min()), int(g.year.max())],
            "funding_b": float(g["amount_usd"].sum() / 1e9), "pct_no_amount": float((~g["has_amount"]).mean()),
            "median_round_m": float(g["amount_usd"].median() / 1e6),
            "mega_rounds": int(len(mega)), "mega_share": float(mega["amount_usd"].sum() / g["amount_usd"].sum()),
            "countries": int(g["country"].nunique()),
            "top_countries": (ctry / ctry.sum()).sort_values(ascending=False).head(6).round(4).to_dict(),
            "industries": ind.round(4).reindex(GROUP_ORDER).to_dict(orient="index"),
            "by_year": by_year.round(3).to_dict(orient="index"),
            "growth": growth[growth["era"] == era].drop(columns="era").round(4).to_dict(orient="records"),
            "stage_mix": g.groupby("stage").size().div(len(g)).round(4).to_dict(),
        }
    (ROOT / "charts" / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    print(json.dumps({e: {k: v for k, v in s.items() if k in ("rounds", "funding_b", "pct_no_amount", "median_round_m")}
                      for e, s in summary["eras"].items()}, indent=1))


if __name__ == "__main__":
    main()
