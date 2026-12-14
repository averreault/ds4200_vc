"""Altair charts (and the D3 treemap's data) for the final project website."""
import json

import altair as alt
import numpy as np
import pandas as pd

from vc_data import (ERAS, ERA_OLD, ERA_NEW, ERA_LABELS, GROUP_ORDER, GROUP_COLORS,
                     STAGE_ORDER)

ALL = "All industries"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
SEQ_BLUE = ["#eaf3fe", "#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1b64be", "#0e3d7e"]

INDUSTRY_COLOR = alt.Color("industry:N", title="Industry group",
                           scale=alt.Scale(domain=GROUP_ORDER, range=GROUP_COLORS),
                           legend=alt.Legend(orient="right", symbolType="circle"))
ERA_FACET = alt.Facet("era_label:N", title=None, sort=[ERA_LABELS[e] for e in ERAS],
                      header=alt.Header(labelFontSize=13, labelFontWeight=600,
                                        labelColor=INK, labelAnchor="start", labelPadding=6))


@alt.theme.register("vc_site", enable=True)
def _theme():
    return alt.theme.ThemeConfig({"config": {
        "font": FONT,
        "background": "#ffffff",
        "view": {"stroke": None},
        "title": {"anchor": "start", "fontSize": 16, "fontWeight": 600, "color": INK,
                  "subtitleColor": INK2, "subtitleFontSize": 12, "offset": 12},
        "axis": {"labelColor": INK2, "titleColor": INK2, "gridColor": GRID,
                 "domainColor": AXIS, "tickColor": AXIS, "labelFontSize": 11,
                 "titleFontSize": 12, "titleFontWeight": 500},
        "legend": {"labelColor": INK2, "titleColor": INK, "labelFontSize": 11,
                   "titleFontSize": 12, "titleFontWeight": 600},
        "header": {"labelFont": FONT, "titleFont": FONT},
    }})


def _label_eras(df):
    df = df.copy()
    df["era_label"] = df["era"].map(ERA_LABELS)
    return df


# =========================================================================
# Viz 1 – allocation over time, side by side
# =========================================================================
def allocation_table(df):
    """One row per era/version/year/industry with pre-stacked y0/y1 for both views.

    Stacking is done here rather than in Vega-Lite: VL's automatic imputation for
    stacked areas would otherwise insert the other era's years as zeros."""
    frames = []
    for version, sub in [("all", df), ("no_mega", df[~df["is_mega"]])]:
        for era, g in sub[sub["has_amount"]].groupby("era"):
            years = sorted(df.loc[df["era"] == era, "year"].unique())
            grid = pd.MultiIndex.from_product([years, GROUP_ORDER], names=["year", "industry"]).to_frame(index=False)
            agg = g.groupby(["year", "industry"], as_index=False).agg(
                amount=("amount_usd", "sum"), rounds=("amount_usd", "size"))
            agg = grid.merge(agg, how="left").fillna({"amount": 0, "rounds": 0})
            agg["amount_b"] = agg["amount"] / 1e9
            agg["share"] = agg["amount"] / agg.groupby("year")["amount"].transform("sum")
            # Core AI sits at the bottom of the stack, Other on top
            agg["stack_order"] = agg["industry"].map({gr: i for i, gr in enumerate(GROUP_ORDER)})
            agg = agg.sort_values(["year", "stack_order"])
            for col in ("amount_b", "share"):
                agg[f"{col}_y1"] = agg.groupby("year")[col].cumsum()
                agg[f"{col}_y0"] = agg[f"{col}_y1"] - agg[col]
            agg["era"], agg["version"] = era, version
            frames.append(agg)
    return _label_eras(pd.concat(frames, ignore_index=True).drop(columns="amount"))


def viz1_allocation(df):
    data = allocation_table(df)
    # Default to total dollars so the chart leads with the overall trend; both panels share one y-axis.
    mode = alt.param(name="alloc_mode", value="Total",
                     bind=alt.binding_radio(options=["Total", "Share"], labels=["Total ($B)", "Share of year (%)"],
                                            name="Show: "))
    mega = alt.param(name="alloc_mega", value=True,
                     bind=alt.binding_checkbox(name="Include $1B+ mega-rounds "))
    legend_sel = alt.selection_point(name="alloc_pick", fields=["industry"], bind="legend")
    version_filter = "(alloc_mega && datum.version == 'all') || (!alloc_mega && datum.version == 'no_mega')"
    x = alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0, grid=False))
    y_axis = alt.Axis(labelExpr="alloc_mode == 'Total' ? '$' + format(datum.value, ',.0f') + 'B'"
                                " : format(datum.value, '.0%')", tickCount=5)

    areas = (alt.Chart()
             .transform_filter(version_filter)
             .transform_calculate(y0="alloc_mode == 'Total' ? datum.amount_b_y0 : datum.share_y0",
                                  y1="alloc_mode == 'Total' ? datum.amount_b_y1 : datum.share_y1")
             .mark_area(stroke="#ffffff", strokeWidth=1, interpolate="monotone")
             .encode(
                 x=x,
                 y=alt.Y("y1:Q", title=None, stack=None, axis=y_axis),
                 y2="y0:Q",
                 color=INDUSTRY_COLOR,
                 detail="industry:N",
                 opacity=alt.condition(legend_sel, alt.value(0.92), alt.value(0.12)),
                 tooltip=[alt.Tooltip("industry:N", title="Industry group"),
                          alt.Tooltip("year:O", title="Year"),
                          alt.Tooltip("amount_b:Q", title="Disclosed funding ($B)", format=",.2f"),
                          alt.Tooltip("share:Q", title="Share of year", format=".1%"),
                          alt.Tooltip("rounds:Q", title="Rounds with an amount", format=",")])
             .add_params(mode, mega, legend_sel))

    # The year's total, drawn as a line over the stack (Total view only)
    totals = (alt.Chart()
              .transform_filter(version_filter)
              .transform_filter("alloc_mode == 'Total'")
              .transform_aggregate(total="sum(amount_b)", rounds="sum(rounds)", groupby=["era_label", "year"])
              .encode(x=x, y=alt.Y("total:Q", title=None, axis=y_axis)))
    total_line = totals.mark_line(color=INK, strokeWidth=2, interpolate="monotone",
                                  point=alt.OverlayMarkDef(color=INK, size=28, filled=True)).encode(
        tooltip=[alt.Tooltip("year:O", title="Year"),
                 alt.Tooltip("total:Q", title="Total disclosed funding ($B)", format=",.1f"),
                 alt.Tooltip("rounds:Q", title="Rounds with an amount", format=",")])
    total_labels = (totals
                    .transform_joinaggregate(first="min(year)", last="max(year)", groupby=["era_label"])
                    .transform_filter("datum.year == datum.first || datum.year == datum.last")
                    .transform_calculate(label="'$' + format(datum.total, ',.0f') + 'B'")
                    .mark_text(dy=-11, fontSize=11, fontWeight=600, color=INK)
                    .encode(text="label:N"))

    return (alt.layer(areas, total_line, total_labels, data=data, width=360, height=320)
            .facet(column=ERA_FACET, spacing=36)
            .resolve_scale(x="independent")  # y is shared: same dollar scale in both eras
            .properties(title=alt.Title("Where venture money goes, then and now",
                                        subtitle=["Disclosed funding per year on the same scale in both panels; the black line "
                                                  "is each year's total.",
                                                  "Switch to share of year to compare the industry mix. Click the legend "
                                                  "to isolate a group."])))


# =========================================================================
# Viz 4 – funding vs deal count, side by side
# =========================================================================
def industry_year_table(df):
    agg = (df.groupby(["era", "industry", "year"])
             .agg(deal_count=("year", "size"), disclosed_deals=("has_amount", "sum"),
                  total_funding=("amount_usd", "sum"), median_round=("amount_usd", "median"),
                  mega_rounds=("is_mega", "sum"))
             .reset_index())
    agg["total_funding_b"] = agg["total_funding"] / 1e9
    agg["median_round_m"] = agg["median_round"] / 1e6
    agg["avg_round_m"] = agg["total_funding"] / agg["disclosed_deals"].replace(0, np.nan) / 1e6
    return _label_eras(agg.drop(columns=["total_funding", "median_round"]))


def viz4_funding_vs_deals(df):
    data = industry_year_table(df)
    legend_sel = alt.selection_point(name="scatter_pick", fields=["industry"], bind="legend")
    # empty=True: with nothing hovered, every dot keeps its color
    hover = alt.selection_point(name="scatter_hover", fields=["industry"], on="pointerover",
                                clear="pointerout")
    base = alt.Chart().encode(
        x=alt.X("deal_count:Q", title="Number of funding rounds (log)", scale=alt.Scale(type="log"),
                axis=alt.Axis(tickCount=4, format="~s")),
        y=alt.Y("total_funding_b:Q", title="Disclosed funding, $B (log)", scale=alt.Scale(type="log"),
                axis=alt.Axis(tickCount=5, format="~s")),
        color=INDUSTRY_COLOR)
    trail = base.mark_line(strokeWidth=2).encode(
        order="year:O", opacity=alt.when(hover, empty=False).then(alt.value(0.85)).otherwise(alt.value(0)))
    points = base.mark_circle(stroke="#ffffff", strokeWidth=1.5).encode(
        size=alt.Size("median_round_m:Q", title="Median round ($M)", scale=alt.Scale(range=[50, 650]),
                      legend=alt.Legend(values=[1, 5, 10, 20], symbolFillColor="#bdbdbd",
                                        symbolStrokeColor="#bdbdbd")),
        # hovered group keeps its color (and is drawn on top); every other group turns gray
        color=alt.when(hover).then(INDUSTRY_COLOR).otherwise(alt.value("#d9d9d9")),
        order=alt.when(hover).then(alt.value(1)).otherwise(alt.value(0)),
        opacity=alt.condition(legend_sel, alt.value(0.88), alt.value(0.08)),
        tooltip=[alt.Tooltip("industry:N", title="Industry group"), alt.Tooltip("year:O", title="Year"),
                 alt.Tooltip("total_funding_b:Q", title="Disclosed funding ($B)", format=",.2f"),
                 alt.Tooltip("deal_count:Q", title="Rounds", format=","),
                 alt.Tooltip("avg_round_m:Q", title="Average round ($M)", format=",.1f"),
                 alt.Tooltip("median_round_m:Q", title="Median round ($M)", format=",.1f"),
                 alt.Tooltip("mega_rounds:Q", title="$1B+ rounds")]
    ).add_params(legend_sel, hover)
    labels = base.mark_text(dx=9, dy=-9, fontSize=10, align="left", color=INK).encode(
        text="year:O", opacity=alt.when(hover, empty=False).then(alt.value(1)).otherwise(alt.value(0)))
    return (alt.layer(trail, points, labels, data=data, width=330, height=330)
            .facet(column=ERA_FACET, spacing=36)
            .resolve_scale(x="independent", y="independent")
            .properties(title=alt.Title("More deals, or bigger deals?",
                                        subtitle="Each dot is one industry group in one year. Hover a dot to trace that "
                                                 "group through both eras; other groups fade to gray.")))


# =========================================================================
# Viz 2 – growth / decline within each era
# =========================================================================
def growth_table(df):
    rows = []
    for era, g in df.groupby("era"):
        years = sorted(g["year"].unique())
        start, end = years[:2], years[-2:]
        span = np.mean(end) - np.mean(start)
        fund = g[g["has_amount"]].groupby(["industry", "year"])["amount_usd"].sum().unstack(fill_value=0)
        deals = g.groupby(["industry", "year"]).size().unstack(fill_value=0)
        fund.loc[ALL], deals.loc[ALL] = fund.sum(), deals.sum()
        share = fund.drop(index=ALL) / fund.drop(index=ALL).sum()
        for ind in GROUP_ORDER + [ALL]:
            f0, f1 = fund.loc[ind, start].mean(), fund.loc[ind, end].mean()
            d0, d1 = deals.loc[ind, start].mean(), deals.loc[ind, end].mean()
            rec = {"era": era, "industry": ind, "start": f"{start[0]}–{start[1]}", "end": f"{end[0]}–{end[1]}",
                   "fund_start_b": f0 / 1e9, "fund_end_b": f1 / 1e9, "deals_start": d0, "deals_end": d1,
                   "Funding growth": (f1 / f0) ** (1 / span) - 1 if f0 > 0 else np.nan,
                   "Deal-count growth": (d1 / d0) ** (1 / span) - 1 if d0 > 0 else np.nan}
            if ind != ALL:
                rec["share_start"] = share.loc[ind, start].mean()
                rec["share_end"] = share.loc[ind, end].mean()
                rec["Change in share"] = rec["share_end"] - rec["share_start"]
            rows.append(rec)
    wide = pd.DataFrame(rows)
    long = wide.melt(id_vars=[c for c in wide.columns if c not in
                              ("Funding growth", "Deal-count growth", "Change in share")],
                     value_vars=["Funding growth", "Deal-count growth", "Change in share"],
                     var_name="metric", value_name="value").dropna(subset=["value"])
    return _label_eras(long), wide


def viz2_growth(df):
    with_mega, _ = growth_table(df)
    no_mega, _ = growth_table(df[~df["is_mega"]])
    data = pd.concat([with_mega.assign(version="all"), no_mega.assign(version="no_mega")], ignore_index=True)
    mega = alt.param(name="growth_mega", value=True,
                     bind=alt.binding_checkbox(name="Include $1B+ mega-rounds "))
    metric = alt.param(name="growth_metric", value="Funding growth",
                       bind=alt.binding_radio(options=["Funding growth", "Deal-count growth", "Change in share"],
                                              labels=["Funding (annual growth)", "Deal count (annual growth)",
                                                      "Share of era funding (pp change)"],
                                              name="Measure: "))
    legend_sel = alt.selection_point(name="growth_pick", fields=["industry"], on="click", clear="dblclick")
    order = [ALL] + GROUP_ORDER
    color = alt.Color("industry:N", title="Industry group",
                      scale=alt.Scale(domain=order, range=["#3d3d3d"] + GROUP_COLORS), legend=None)
    fmt = "growth_metric == 'Change in share' ? format(datum.value * 100, '+.1f') + ' pp' : format(datum.value, '+.0%')"
    base = (alt.Chart()
            .transform_filter("datum.metric == growth_metric")
            .transform_filter("(growth_mega && datum.version == 'all') || (!growth_mega && datum.version == 'no_mega')")
            ).encode(
        y=alt.Y("industry:N", sort=order, title=None, axis=alt.Axis(labelLimit=170, grid=False, domain=False, ticks=False)))
    bars = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.72}).encode(
        x=alt.X("value:Q", title=None, axis=alt.Axis(labelExpr=fmt, tickCount=5)),
        color=color,
        opacity=alt.condition(legend_sel, alt.value(0.92), alt.value(0.15)),
        tooltip=[alt.Tooltip("industry:N", title="Industry group"),
                 alt.Tooltip("start:N", title="Start (2-yr avg)"), alt.Tooltip("end:N", title="End (2-yr avg)"),
                 alt.Tooltip("fund_start_b:Q", title="Funding / yr at start ($B)", format=",.2f"),
                 alt.Tooltip("fund_end_b:Q", title="Funding / yr at end ($B)", format=",.2f"),
                 alt.Tooltip("deals_start:Q", title="Rounds / yr at start", format=",.0f"),
                 alt.Tooltip("deals_end:Q", title="Rounds / yr at end", format=",.0f"),
                 alt.Tooltip("share_start:Q", title="Share at start", format=".1%"),
                 alt.Tooltip("share_end:Q", title="Share at end", format=".1%")]
    ).add_params(metric, mega, legend_sel)
    lab = base.transform_calculate(label=fmt).encode(x="value:Q", text=alt.Text("label:N"))
    pos = lab.transform_filter("datum.value >= 0").mark_text(fontSize=11, color=INK2, align="left", dx=5)
    neg = (base.transform_calculate(label=fmt).transform_filter("datum.value < 0")
           .encode(x=alt.datum(0), text=alt.Text("label:N"))
           .mark_text(fontSize=11, color=INK2, align="left", dx=5))
    zero = alt.Chart().mark_rule(color=AXIS, strokeWidth=1).encode(x=alt.datum(0))
    return (alt.layer(bars, pos, neg, zero, data=data, width=330, height=260)
            .facet(column=ERA_FACET, spacing=60)
            .resolve_scale(x="independent")
            .properties(title=alt.Title("Which industries grew, and which fell behind?",
                                        subtitle="Compound annual growth from the first two years of each era to the last two "
                                                 "(2-year averages smooth one-off spikes). Click a bar to highlight that group in both eras.")))


# =========================================================================
# Viz 5 – funding-stage mix heatmap
# =========================================================================
def stage_table(df):
    frames = []
    for version, sub in [("all", df), ("labeled", df[df["stage"] != "Unlabeled"])]:
        rounds = sub.groupby(["era", "industry", "stage"]).size().rename("rounds")
        dollars = sub.groupby(["era", "industry", "stage"])["amount_usd"].sum().rename("dollars")
        t = pd.concat([rounds, dollars], axis=1).reset_index()
        grid = pd.MultiIndex.from_product([ERAS, GROUP_ORDER, STAGE_ORDER if version == "all" else STAGE_ORDER[:-1]],
                                          names=["era", "industry", "stage"]).to_frame(index=False)
        t = grid.merge(t, how="left").fillna(0)
        t["share_rounds"] = t["rounds"] / t.groupby(["era", "industry"])["rounds"].transform("sum")
        t["share_dollars"] = t["dollars"] / t.groupby(["era", "industry"])["dollars"].transform("sum")
        t["dollars_b"] = t["dollars"] / 1e9
        t["version"] = version
        frames.append(t.drop(columns="dollars"))
    return _label_eras(pd.concat(frames, ignore_index=True).fillna(0))


def viz5_stage_heatmap(df):
    data = stage_table(df)
    # legend must reach the largest share in any view (rounds/dollars, with or without unlabeled rounds)
    top = float(np.ceil(data[["share_rounds", "share_dollars"]].to_numpy().max() * 10) / 10)
    measure = alt.param(name="stage_measure", value="rounds",
                        bind=alt.binding_radio(options=["rounds", "dollars"],
                                               labels=["Share of rounds", "Share of dollars"], name="Measure: "))
    hide = alt.param(name="stage_hide", value=False,
                     bind=alt.binding_checkbox(name="Hide rounds with no stage label "))
    base = (alt.Chart()
            .transform_filter("(stage_hide && datum.version == 'labeled') || (!stage_hide && datum.version == 'all')")
            .transform_calculate(value="stage_measure == 'rounds' ? datum.share_rounds : datum.share_dollars")
            .encode(x=alt.X("stage:N", sort=STAGE_ORDER, title=None,
                            axis=alt.Axis(labelAngle=-35, labelLimit=150, domain=False, ticks=False, orient="bottom")),
                    y=alt.Y("industry:N", sort=GROUP_ORDER, title=None,
                            axis=alt.Axis(labelLimit=170, domain=False, ticks=False))))
    cells = base.mark_rect(stroke="#ffffff", strokeWidth=2, cornerRadius=3).encode(
        color=alt.Color("value:Q", title="Share of industry", scale=alt.Scale(range=SEQ_BLUE, domain=[0, top]),
                        legend=alt.Legend(format=".0%", orient="right", gradientLength=160,
                                          values=[round(v, 1) for v in np.arange(0, top + 0.01, 0.1)])),
        tooltip=[alt.Tooltip("industry:N", title="Industry group"), alt.Tooltip("stage:N", title="Stage"),
                 alt.Tooltip("share_rounds:Q", title="Share of the group's rounds", format=".1%"),
                 alt.Tooltip("share_dollars:Q", title="Share of the group's dollars", format=".1%"),
                 alt.Tooltip("rounds:Q", title="Rounds", format=","),
                 alt.Tooltip("dollars_b:Q", title="Disclosed funding ($B)", format=",.2f")]
    ).add_params(measure, hide)
    text = base.mark_text(fontSize=10).encode(
        text=alt.Text("value:Q", format=".0%"),
        color=alt.condition(f"datum.value > {top * 0.5}", alt.value("#ffffff"), alt.value(INK)))
    return (alt.layer(cells, text, data=data, width=330, height=250)
            .facet(column=ERA_FACET, spacing=30)
            .properties(title=alt.Title("Has the money moved later in the startup life cycle?",
                                        subtitle="Each row adds to 100%: how a group's rounds (or dollars) split across funding stages.")))


# =========================================================================
# Viz 6 – geography: two choropleths + linked top-10 bars
# =========================================================================
WORLD_URL = "https://cdn.jsdelivr.net/npm/vega-datasets@2.11.0/data/world-110m.json"


def country_table(df):
    d = df[df["country_id"].notna()].copy()
    d["country_id"] = d["country_id"].astype(int)
    frames = []
    for ind_name, sub in [(ALL, d)] + [(g, d[d["industry"] == g]) for g in GROUP_ORDER]:
        t = (sub.groupby(["era", "country_id", "country"])
                .agg(rounds=("year", "size"), amount=("amount_usd", "sum")).reset_index())
        t["share"] = t["amount"] / t.groupby("era")["amount"].transform("sum")
        t["industry"] = ind_name
        frames.append(t)
    t = pd.concat(frames, ignore_index=True)
    t["amount_b"] = t["amount"] / 1e9
    return t.drop(columns="amount")


def viz6_map(df):
    long = country_table(df)
    options = [ALL] + GROUP_ORDER
    industry = alt.param(name="map_industry", value=ALL,
                         bind=alt.binding_select(options=options, name="Industry group: "))
    pick = alt.selection_point(name="map_pick", fields=["country"], empty=False, on="click",
                               clear="dblclick")
    world = alt.topo_feature(WORLD_URL, "countries")
    # 0.01%–100%: covers the largest share (US, up to ~81% in some industries); smaller shares get the lightest step
    color_scale = alt.Scale(type="log", domain=[0.0001, 1], range=SEQ_BLUE[1:], clamp=True)

    def one_map(era):
        wide = long[long["era"] == era].copy()
        wide["key"] = wide["industry"]
        cols = {}
        for k in ["share", "amount_b", "rounds"]:
            p = wide.pivot_table(index=["country_id", "country"], columns="key", values=k).add_prefix(f"{k}|")
            cols[k] = p
        table = pd.concat(cols.values(), axis=1).reset_index().rename(columns={"country_id": "id"})
        fields = [c for c in table.columns if c != "id"]
        background = (alt.Chart(world).mark_geoshape(fill="#f1f1f1", stroke="#ffffff", strokeWidth=0.5)
                      .transform_filter("datum.id != 10"))  # drop Antarctica
        filled = (alt.Chart(world)
                  .mark_geoshape(stroke="#ffffff", strokeWidth=0.5)
                  .transform_lookup(lookup="id", from_=alt.LookupData(table, "id", fields))
                  .transform_calculate(share="datum['share|' + map_industry]",
                                       amount_b="datum['amount_b|' + map_industry]",
                                       rounds="datum['rounds|' + map_industry]")
                  .transform_filter("isValid(datum.share) && datum.share > 0")
                  .encode(color=alt.Color("share:Q", title="Share", scale=color_scale,
                                          legend=alt.Legend(values=[0.0001, 0.001, 0.01, 0.1, 1], gradientLength=170,
                                                            labelExpr="datum.value <= 0.0001 ? '≤0.01%' : "
                                                                      "format(datum.value, '.1~%')")),
                          stroke=alt.condition(pick, alt.value(INK), alt.value("#ffffff")),
                          strokeWidth=alt.condition(pick, alt.value(1.6), alt.value(0.5)),
                          tooltip=[alt.Tooltip("country:N", title="Country"),
                                   alt.Tooltip("share:Q", title="Share of era funding", format=".2%"),
                                   alt.Tooltip("amount_b:Q", title="Disclosed funding ($B)", format=",.2f"),
                                   alt.Tooltip("rounds:Q", title="Rounds", format=",")]))
        return (alt.layer(background, filled)
                .project("equalEarth")
                .properties(width=360, height=200, title=alt.Title(ERA_LABELS[era], fontSize=13)))

    maps = alt.hconcat(one_map(ERA_OLD), one_map(ERA_NEW), spacing=20)

    bars_data = _label_eras(long)
    bars = (alt.Chart(bars_data, width=330, height=230)
            .transform_filter("datum.industry == map_industry")
            .transform_window(rank="rank()", sort=[alt.SortField("share", order="descending")], groupby=["era"])
            .transform_filter("datum.rank <= 10")
            .mark_bar(cornerRadiusEnd=4, height={"band": 0.7})
            .encode(y=alt.Y("country:N", sort="-x", title=None, axis=alt.Axis(grid=False, ticks=False, domain=False)),
                    x=alt.X("share:Q", title="Share of era funding", axis=alt.Axis(format=".0%", tickCount=4)),
                    color=alt.condition(pick, alt.value("#0e3d7e"), alt.value("#519ced")),
                    tooltip=[alt.Tooltip("country:N", title="Country"),
                             alt.Tooltip("share:Q", title="Share of era funding", format=".1%"),
                             alt.Tooltip("amount_b:Q", title="Disclosed funding ($B)", format=",.2f"),
                             alt.Tooltip("rounds:Q", title="Rounds", format=",")])
            .add_params(pick)
            .facet(column=alt.Facet("era_label:N", title=None, sort=[ERA_LABELS[e] for e in ERAS],
                                    header=alt.Header(labelFontSize=12, labelColor=INK2, labelAnchor="start")),
                   spacing=60)
            .resolve_scale(y="independent")
            .properties(title=alt.Title("Top 10 countries", fontSize=13,
                                        subtitle="Click a bar to outline that country on both maps; double-click to clear.")))

    return (alt.vconcat(maps, bars, spacing=28)
            .add_params(industry)
            .properties(title=alt.Title("Where the money lands",
                                        subtitle="Each country's share of its era's disclosed funding (log color scale). "
                                                 "Gray = no rounds recorded.")))


# =========================================================================
# Viz 3 – treemap data for D3
# =========================================================================
def treemap_data(df, top_n=8):
    out = {"groups": GROUP_ORDER, "colors": GROUP_COLORS, "eras": {}}
    for era, g in df.groupby("era"):
        total_amt = g["amount_usd"].sum()
        children = []
        for grp in GROUP_ORDER:
            sub = g[g["industry"] == grp]
            t = (sub.groupby("subsector").agg(amount=("amount_usd", "sum"), rounds=("year", "size"))
                    .sort_values("amount", ascending=False))
            keep, rest = t.head(top_n), t.iloc[top_n:]
            leaves = [{"name": n, "amount": float(r.amount), "rounds": int(r.rounds)} for n, r in keep.iterrows()]
            if len(rest):
                leaves.append({"name": f"Other {grp.split(' ')[0].lower()} ({len(rest)} more)",
                               "amount": float(rest["amount"].sum()), "rounds": int(rest["rounds"].sum())})
            children.append({"name": grp, "children": leaves})
        out["eras"][era] = {"label": ERA_LABELS[era], "total_amount": float(total_amt),
                            "total_rounds": int(len(g)), "children": children}
    return out
