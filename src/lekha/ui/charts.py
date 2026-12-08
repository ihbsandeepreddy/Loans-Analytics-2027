"""Altair chart builders for the dashboards.

Colours come from the validated reference palette of the data-viz method: categorical
slots in fixed order (a product keeps its colour on every chart, whatever is filtered),
one blue ramp for magnitude and ordered buckets, recessive hairline grid and axes. Four
categorical slots sit below 3:1 contrast on white, so every chart is shown with a table
view beside it (the page adds it). Amounts are plotted in crore (1 crore = 10 million).
"""

from __future__ import annotations

import altair as alt
import pandas as pd

CATEGORICAL = [
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
]
OTHER = "#9c9c9c"
BLUE = "#257de0"
ORDINAL_BLUE = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
SEQ_BLUE = ["#cce3fd", "#0e3d7e"]
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
CRORE = 1e7


def theme(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (
        chart.configure(font=FONT)
        .configure_view(stroke=None)
        .configure_axis(
            gridColor=GRID,
            gridWidth=1,
            domainColor=AXIS,
            tickColor=AXIS,
            labelColor=INK_2,
            titleColor=INK_2,
            titleFontWeight="normal",
            labelFontSize=11,
            titleFontSize=11,
        )
        .configure_legend(labelColor=INK_2, titleColor=INK_2, orient="top", symbolType="circle")
        .configure_title(color=INK, anchor="start", fontSize=13, fontWeight="normal")
    )


def product_scale(products: list[str]) -> alt.Scale:
    """A fixed product -> colour map. Pass every product in the book, not just those shown."""
    dom = sorted(products)
    rng = [CATEGORICAL[i] if i < len(CATEGORICAL) else OTHER for i in range(len(dom))]
    return alt.Scale(domain=dom, range=rng)


def _month_labels(df: pd.DataFrame, col: str) -> tuple[pd.DataFrame, list[str]]:
    """Month-end tapes as ordinal ``Mon YYYY`` labels in date order (a time axis would put
    its ticks on the 1st and make a 31 July tape read as August)."""
    df = df.copy()
    dates = pd.to_datetime(df[col])
    df["period"] = dates.dt.strftime("%b %Y")
    order = list(dict.fromkeys(df.sort_values(col)["period"]))
    return df, order


def _crore(df: pd.DataFrame, col: str) -> pd.DataFrame:
    df = df.copy()
    df[col + "_cr"] = df[col] / CRORE
    return df


def _lines(df, x, y, ytitle, scale, title, fmt=",.1f"):
    df, order = _month_labels(df, x)
    x = "period"
    base = alt.Chart(df).encode(
        x=alt.X(
            f"{x}:O",
            title=None,
            sort=order,
            axis=alt.Axis(grid=False, labelAngle=0, labelOverlap=False),
        ),
        y=alt.Y(f"{y}:Q", title=ytitle, axis=alt.Axis(format=fmt)),
        color=alt.Color("product:N", scale=scale, title="Product"),
    )
    hover = alt.selection_point(fields=[x], nearest=True, on="pointerover", empty=False)
    lines = base.mark_line(strokeWidth=2, strokeCap="round", strokeJoin="round")
    pts = (
        base.mark_point(filled=True, size=64, stroke="#ffffff", strokeWidth=2)
        .encode(
            opacity=alt.condition(hover, alt.value(1), alt.value(0)),
            tooltip=[
                alt.Tooltip(f"{x}:O", title="Tape"),
                alt.Tooltip("product:N", title="Product"),
                alt.Tooltip(f"{y}:Q", title=ytitle, format=fmt),
            ],
        )
        .add_params(hover)
    )
    rule = (
        alt.Chart(df)
        .mark_rule(color=AXIS)
        .encode(x=alt.X(f"{x}:O", sort=order))
        .transform_filter(hover)
    )
    return theme((lines + rule + pts).properties(title=title, height=280))


def aum_chart(df: pd.DataFrame, scale: alt.Scale):
    """Principal outstanding by product over the tapes."""
    return _lines(
        _crore(df, "pos"), "tape", "pos_cr", "₹ crore", scale, "Principal outstanding by product"
    )


def npa_chart(df: pd.DataFrame, scale: alt.Scale):
    """Gross NPA % by product over the tapes."""
    return _lines(df, "tape", "npa_pct", "Gross NPA %", scale, "Gross NPA % of principal", ",.2f")


def disbursement_chart(df: pd.DataFrame, scale: alt.Scale):
    """Disbursements per month, stacked by product (2px surface gap between segments)."""
    d = _crore(df, "amount")
    c = (
        alt.Chart(d)
        .mark_bar(size=22, stroke="#ffffff", strokeWidth=2)
        .encode(
            x=alt.X("yearmonth(month):O", title=None, axis=alt.Axis(format="%b %Y", labelAngle=0)),
            y=alt.Y("sum(amount_cr):Q", title="₹ crore", axis=alt.Axis(format=",.0f")),
            color=alt.Color("product:N", scale=scale, title="Product"),
            order=alt.Order("product:N"),
            tooltip=[
                alt.Tooltip("yearmonth(month):O", title="Month", format="%b %Y"),
                alt.Tooltip("product:N", title="Product"),
                alt.Tooltip("sum(amount_cr):Q", title="₹ crore", format=",.2f"),
                alt.Tooltip("sum(loans):Q", title="Loans"),
            ],
        )
        .properties(title="Disbursements by month", height=280)
    )
    return theme(c)


def overdue_chart(df: pd.DataFrame):
    """Share of principal overdue by DPD bucket per tape (Current left out: it dwarfs the rest)."""
    d, order = _month_labels(df[df.bucket != "Current"], "tape")
    buckets = ["1-30", "31-60", "61-90", "90+"]
    c = (
        alt.Chart(d)
        .mark_bar(size=22, stroke="#ffffff", strokeWidth=2)
        .encode(
            x=alt.X(
                "period:O",
                title=None,
                sort=order,
                axis=alt.Axis(grid=False, labelAngle=0, labelOverlap=False),
            ),
            y=alt.Y(
                "sum(share_pct):Q", title="% of principal outstanding", axis=alt.Axis(format=".1f")
            ),
            color=alt.Color(
                "bucket:N",
                scale=alt.Scale(domain=buckets, range=ORDINAL_BLUE),
                sort=buckets,
                title="DPD",
            ),
            order=alt.Order("order:Q"),
            tooltip=[
                alt.Tooltip("period:O", title="Tape"),
                alt.Tooltip("bucket:N", title="DPD"),
                alt.Tooltip("share_pct:Q", title="% of principal", format=".2f"),
                alt.Tooltip("loans:Q", title="Loans"),
            ],
        )
        .properties(title="Overdue principal by DPD bucket", height=280)
    )
    return theme(c)


def migration_chart(df: pd.DataFrame, start_label: str, end_label: str):
    """Stage migration matrix: loans moving from each stage to each stage (sequential blue)."""
    to_order = ["STAGE1", "STAGE2", "STAGE3", "Closed / off book"]
    base = alt.Chart(df).encode(
        x=alt.X(
            "to_stage:N", title=f"Stage at {end_label}", sort=to_order, axis=alt.Axis(labelAngle=0)
        ),
        y=alt.Y("from_stage:N", title=f"Stage at {start_label}", sort=to_order),
    )
    cells = base.mark_rect(stroke="#ffffff", strokeWidth=2, cornerRadius=2).encode(
        color=alt.Color("loans:Q", scale=alt.Scale(range=SEQ_BLUE, type="log"), legend=None),
        tooltip=[
            alt.Tooltip("from_stage:N", title="From"),
            alt.Tooltip("to_stage:N", title="To"),
            alt.Tooltip("loans:Q", title="Loans", format=","),
            alt.Tooltip("pos:Q", title="Principal at start (₹)", format=",.0f"),
        ],
    )
    mx = float(df.loans.max()) if len(df) else 1.0
    labels = base.mark_text(fontSize=12).encode(
        text=alt.Text("loans:Q", format=","),
        color=alt.condition(f"datum.loans > {mx**0.5:.0f}", alt.value("#ffffff"), alt.value(INK)),
    )
    return theme((cells + labels).properties(title="Stage migration (loans)", height=220))


def ranked_bars(df: pd.DataFrame, cat: str, val: str, title: str, val_title: str, fmt=",.0f"):
    """Ranked horizontal bars, one hue, value at the bar tip."""
    d = df.sort_values(val, ascending=False)
    order = list(d[cat])
    base = alt.Chart(d).encode(
        y=alt.Y(f"{cat}:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X(f"{val}:Q", title=val_title, axis=alt.Axis(format=fmt, tickMinStep=1)),
        tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", title=val_title, format=fmt)],
    )
    bars = base.mark_bar(size=16, color=BLUE, cornerRadiusEnd=4)
    text = base.mark_text(align="left", dx=4, color=INK_2, fontSize=11).encode(
        text=alt.Text(f"{val}:Q", format=fmt)
    )
    h = max(120, 28 * len(d))
    return theme((bars + text).properties(title=title, height=alt.Step(28) if len(d) else h))


def history_chart(df: pd.DataFrame, col: str, title: str, fmt=",.0f"):
    """One loan's value over its tapes (single series, so no legend)."""
    df, order = _month_labels(df, "tape")
    c = alt.Chart(df).encode(
        x=alt.X(
            "period:O",
            title=None,
            sort=order,
            axis=alt.Axis(grid=False, labelAngle=0, labelOverlap=False),
        ),
        y=alt.Y(f"{col}:Q", title=None, axis=alt.Axis(format=fmt)),
        tooltip=[alt.Tooltip("period:O", title="Tape"), alt.Tooltip(f"{col}:Q", format=fmt)],
    )
    line = c.mark_line(strokeWidth=2, color=BLUE)
    pts = c.mark_point(filled=True, size=64, color=BLUE, stroke="#ffffff", strokeWidth=2)
    return theme((line + pts).properties(title=title, height=180))
