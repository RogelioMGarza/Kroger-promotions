"""Kroger promotions dashboard (dunnhumby "Breakfast at the Frat").

Reads live, read-only, from PostgreSQL. Every number comes from
dashboard_queries.sql; nothing is typed into this file.
Run:  streamlit run app.py
"""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import psycopg
import streamlit as st

import dashboard_core as core
from dashboard_core import count, dollars, dollars_short, pct

st.set_page_config(page_title="Kroger promotions", layout="wide")

# --------------------------------------------------------------------------- style
HIGHLIGHT = "Display + circular"
FORMAT_COLOURS = {
    "No recorded promotion": "#C9CED6",
    "Price reduction only": "#A9B6C4",
    "Display only": "#6F8BA6",
    "Circular only": "#3E5C7A",
    HIGHLIGHT: "#F2C14E",
}
GREY = "#B8BEC6"
BLUE = "#3E6FA3"
YELLOW = FORMAT_COLOURS[HIGHLIGHT]
LOSS_RED = "#C0392B"
ALL_CATEGORIES = "All categories"
FOOTER = ("Source: dunnhumby, Breakfast at the Frat. Matched differences, not proven causes. "
          "Sales dollars are revenue, not profit.")


def colour(fmt: str) -> str:
    return FORMAT_COLOURS.get(fmt, GREY)


def tick(fmt: str) -> str:
    """Bold the highlighted format in axis labels, so it does not rely on colour."""
    return f"<b>{fmt}</b>" if fmt == HIGHLIGHT else fmt


def style_fig(fig: go.Figure, title: str, height: int = 420) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", yref="container", y=0.97, yanchor="top",
                   font=dict(size=16)),
        height=height + (40 if len(fig.data) > 1 else 0),
        margin=dict(l=10, r=10, t=100 if len(fig.data) > 1 else 60, b=10),
        showlegend=len(fig.data) > 1,
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(color="#222"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        hoverlabel=dict(bgcolor="white"),
        uniformtext=dict(minsize=9, mode="show"),
    )
    fig.update_xaxes(showgrid=False, zeroline=True, zerolinecolor="#888")
    fig.update_yaxes(gridcolor="#EEE", zeroline=True, zerolinecolor="#888")
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def explain(text: str) -> None:
    """Short plain-language paragraph under a section heading."""
    st.markdown(f'<p style="color:#555;max-width:62rem;margin:-0.4rem 0 0.8rem 0">{text}</p>',
                unsafe_allow_html=True)


# --------------------------------------------------------------------------- data
@st.cache_data(ttl=30, show_spinner="Reading the database…")
def load_data() -> tuple[dict[str, pd.DataFrame], str]:
    data = core.run_all(core.connection_settings())
    return data, datetime.now().strftime("%H:%M:%S")


with st.sidebar:
    st.header("Data")
    if st.button("Refresh data", type="primary", width="stretch"):
        st.cache_data.clear()
        st.rerun()

settings: dict[str, str] = {}
try:
    with st.spinner("Starting the database (the first run loads the data and takes about a minute)…"):
        settings = core.connection_settings()
    raw, loaded_at = load_data()
except (psycopg.Error, OSError, RuntimeError) as exc:
    st.title("Kroger promotions: what to repeat, and what to test")
    if settings.get("MODE", "bundled") == "bundled":
        st.error("Could not start the built-in database. Check that the packages in requirements.txt are "
                 "installed, then press **Refresh data**.")
    else:
        st.error("Could not read the database. Check the settings below (in `.env` or your environment) "
                 "and that PostgreSQL is running, then press **Refresh data**.")
    if settings:
        st.table(pd.DataFrame(core.describe_settings(settings).items(), columns=["Setting", "Value used"]))
    with st.expander("Error details"):
        st.code(str(exc).replace(settings.get("PGPASSWORD") or "\0", "***"))
    st.caption(FOOTER)
    st.stop()

with st.sidebar:
    if settings["MODE"] == "bundled":
        st.caption("Built-in database (loaded from `data/supermarket.sql.gz`). Read-only. Results are cached "
                   "for 30 seconds; Refresh reads them again now.")
    else:
        st.caption(f"Database **{settings['PGDATABASE']}** on {settings['PGHOST']}:{settings['PGPORT']}, "
                   f"user {settings['PGUSER'] or '(not set)'}. Read-only. Results are cached for 30 seconds; "
                   "Refresh reads them again now.")

with st.sidebar:
    st.caption(f"Last read from the database at {loaded_at}.")

D = {name: core.to_float(df) for name, df in raw.items()}  # floats for charts
FORMAT_ORDER = list(D["q1_format_all_categories"]["promotion_format"])  # by units lift, from SQL

# --------------------------------------------------------------------------- 1. header
st.title("Kroger promotions: what to repeat, and what to test")
st.markdown("##### Matched comparisons: same product, same store, same quarter.")
explain(
    "These cards summarise everything in the sales table, read live from the database. "
    "Each sales row is one product in one store in one week, with the units sold, the baskets it "
    "appeared in and the sales dollars. Products, stores and weeks count only those that actually "
    "have sales. Everything below is built from these same rows.")

# --------------------------------------------------------------------------- 2. KPI cards
k = raw["kpi_totals"].iloc[0]
cols = st.columns([1.1, 1.4, 1.2, 1.1, 0.8, 0.8])
cols[0].metric("Sales rows", count(k["sales_rows"]))
cols[1].metric("Units", count(k["units"]))
cols[2].metric("Sales dollars", dollars_short(k["dollars"]), help=f"Exactly {dollars(k['dollars'])}")
cols[3].metric("Products with sales", count(k["products_with_sales"]))
cols[4].metric("Stores", count(k["stores"]))
cols[5].metric("Weeks", count(k["weeks"]))
st.caption(f"Sales dollars exactly: {dollars(k['dollars'])}. One sales row = one product, one store, one week.")

# --------------------------------------------------------------------------- 3. the data
cat_top_name = raw["category_totals"].iloc[0]["category"]
st.header("The data")
explain(
    f"The left chart shows where the money is: {cat_top_name} is the biggest category by sales dollars. "
    "The right chart shows how often each promotion format happens across all product-store weeks; "
    "most weeks have no promotion at all, which gives us plenty of normal weeks to compare against. "
    "Hover over a format to see the average units it sells per week, before any matching.")
left, right = st.columns(2)

cat = D["category_totals"]
top_cat = cat.iloc[0]
fig = go.Figure(go.Bar(
    x=cat["category"], y=cat["dollars"],
    marker_color=BLUE,
    text=[dollars_short(v) for v in cat["dollars"]], textposition="outside",
    customdata=list(zip(cat["products"], cat["units"])),
    hovertemplate="<b>%{x}</b><br>Sales dollars: $%{y:,.2f}<br>Units: %{customdata[1]:,.0f}"
                  "<br>Products: %{customdata[0]}<extra></extra>",
))
style_fig(fig, f"{top_cat['category']} brings {100 * top_cat['dollars'] / cat['dollars'].sum():.0f}% "
               f"of sales dollars")
fig.update_xaxes(title="Category")
fig.update_yaxes(title="Sales dollars", tickprefix="$", tickformat="~s")
with left:
    show(fig)

mix = D["format_mix"]
no_promo = mix.loc[mix["promotion_format"] == "No recorded promotion", "pct_of_weeks"]
mix_title = (f"{no_promo.iloc[0]:.1f}% of product-store weeks have no recorded promotion"
             if len(no_promo) else "Share of weeks per promotion format")
fig = go.Figure(go.Bar(
    x=[tick(f) for f in mix["promotion_format"]], y=mix["pct_of_weeks"],
    marker_color=[colour(f) for f in mix["promotion_format"]],
    text=[f"{v:.1f}%" for v in mix["pct_of_weeks"]], textposition="outside",
    customdata=list(zip(mix["weeks"], mix["avg_units_per_week"])),
    hovertemplate="<b>%{x}</b><br>Share of weeks: %{y:.1f}%<br>Weeks: %{customdata[0]:,.0f}"
                  "<br>Avg units per week: %{customdata[1]:.1f}<extra></extra>",
))
style_fig(fig, mix_title)
fig.update_xaxes(title="Promotion format (raw, not matched)")
fig.update_yaxes(title="Share of product-store weeks (%)", ticksuffix="%")
with right:
    show(fig)

# --------------------------------------------------------------------------- 4. why matching matters
st.header("Why matching matters")
explain(
    "A simple average compares promoted weeks with all unpromoted weeks, but promotions tend to run "
    "on products and in stores that sell more anyway. Matching compares each promotion only with the "
    "same product, in the same store, in the same quarter, without a promotion. "
    "The grey bars are the simple average and the coloured bars are the matched result; where they "
    "differ, the simple average would have misled us.")
q0 = D["q0_simple_vs_matched"]
q0 = q0.assign(gap=q0["simple_pct"] - q0["matched_pct"])
worst = q0.loc[q0["gap"].idxmax()]
fig = go.Figure()
fig.add_bar(
    name="Simple average", y=[tick(f) for f in q0["promotion_format"]], x=q0["simple_pct"],
    orientation="h", marker_color=GREY,
    text=[f"simple {pct(v)}" for v in q0["simple_pct"]], textposition="outside",
    customdata=q0["matched_weeks"],
    hovertemplate="<b>%{y}</b><br>Simple average vs no promotion: %{x:+.1f}%<extra></extra>",
)
fig.add_bar(
    name="Matched (same product, store, quarter)", y=[tick(f) for f in q0["promotion_format"]],
    x=q0["matched_pct"], orientation="h", marker_color=[colour(f) for f in q0["promotion_format"]],
    text=[f"matched {pct(v)}" for v in q0["matched_pct"]], textposition="outside",
    customdata=q0["matched_weeks"],
    hovertemplate="<b>%{y}</b><br>Matched units lift: %{x:+.1f}%<br>Matched weeks: %{customdata:,.0f}"
                  "<extra></extra>",
)
style_fig(fig, f"The simple average gets {worst['promotion_format'].lower()} wrong by "
               f"{worst['gap']:.0f} points", height=380)
fig.update_layout(barmode="group")
x_max = max(q0["simple_pct"].max(), q0["matched_pct"].max())
x_min = min(0, q0["simple_pct"].min(), q0["matched_pct"].min())
fig.update_xaxes(title="Units vs. no promotion (%)", ticksuffix="%", range=[x_min * 1.3, x_max * 1.3])
fig.update_yaxes(title=None)
show(fig)
st.caption(f"A simple average overstates {worst['promotion_format'].lower().replace(' ', '-')} "
           f"by {worst['gap']:.0f} points.")

# --------------------------------------------------------------------------- 5. Q1
st.header("Q1: Which formats lift units?")
explain(
    "Each bar is the matched lift of one promotion format in one category: how many more units "
    "(or dollars) were sold than in the same product's normal weeks. "
    f"{HIGHLIGHT}, highlighted in yellow, is the combination of an in-store display and a circular ad. "
    "Switch to Dollars to see whether the extra units also bring extra revenue. "
    "The table underneath adds the four categories together.")
metric = st.radio("Measure", ["Units", "Dollars"], horizontal=True, key="q1_metric")
col = "units_lift_pct" if metric == "Units" else "dollars_lift_pct"
q1 = D["q1_format_by_category"]
categories = list(D["category_totals"]["category"])  # biggest category first
winners = q1.loc[q1.groupby("category")[col].idxmax(), "promotion_format"]
if winners.nunique() == 1:
    q1_title = f"{winners.iloc[0]} gives the biggest {metric.lower()} lift in every category"
else:
    top = winners.value_counts()
    q1_title = (f"{top.index[0]} gives the biggest {metric.lower()} lift in {top.iloc[0]} of "
                f"{winners.size} categories")
fig = go.Figure()
for fmt in FORMAT_ORDER:
    part = q1[q1["promotion_format"] == fmt].set_index("category").reindex(categories).reset_index()
    fig.add_bar(
        name=fmt, x=part["category"], y=part[col], marker_color=colour(fmt),
        marker_line=dict(color="#7A5A00", width=1.5) if fmt == HIGHLIGHT else None,
        text=[pct(v) for v in part[col]], textposition="outside", textangle=0,
        customdata=list(zip(part["matched_weeks"], part["product_store_pairs"])),
        hovertemplate=f"<b>%{{x}} · {fmt}</b><br>{metric} lift: %{{y:+.1f}}%"
                      "<br>Matched weeks: %{customdata[0]:,.0f}"
                      "<br>Product-store pairs: %{customdata[1]:,.0f}<extra></extra>",
    )
style_fig(fig, q1_title, height=460)
fig.update_layout(barmode="group", bargap=0.18)
fig.update_xaxes(title="Category")
fig.update_yaxes(title=f"{metric} lift vs. own baseline (%)", ticksuffix="%")
show(fig)

st.markdown("**All categories together**")
q1all = raw["q1_format_all_categories"]
table = pd.DataFrame({
    "Promotion format": q1all["promotion_format"],
    "Matched weeks": [count(v) for v in q1all["matched_weeks"]],
    "Units lift": [pct(v) for v in q1all["units_lift_pct"]],
    "Dollars lift": [pct(v) for v in q1all["dollars_lift_pct"]],
})
st.dataframe(
    table.style.apply(
        lambda r: [f"background-color: {YELLOW}; font-weight: 700" if r["Promotion format"] == HIGHLIGHT
                   else "" for _ in r], axis=1),
    hide_index=True, width="content",
)

# --------------------------------------------------------------------------- 6. Q2
st.header("Q2: Do deeper discounts pay off?")
explain(
    "Here each promoted week is grouped by how deep its price cut was, from no observed discount to "
    "the deepest band. A deeper discount usually sells more units, but each unit brings in less money, "
    "so revenue can fall even when volume rises. Bars in red, labelled \u201closs\u201d, are bands where "
    "sales dollars ended up below the normal weeks. Bands marked sparse have few weeks or few "
    "product-store pairs, so read them with care.")
q2_raw = raw["q2_discount_bands_matched"]
q2 = D["q2_discount_bands_matched"]
q2_cats = sorted(q2["category"].unique())
c1, c2 = st.columns([1, 3])
q2_cat = c1.selectbox("Category", q2_cats,
                      index=q2_cats.index("Pretzels") if "Pretzels" in q2_cats else 0, key="q2_cat")
avail = [f for f in FORMAT_ORDER if f in set(q2.loc[q2["category"] == q2_cat, "promotion_format"])]
q2_fmts = c2.multiselect("Promotion formats", avail, default=avail, key="q2_fmts")

sel = q2[(q2["category"] == q2_cat) & (q2["promotion_format"].isin(q2_fmts))]
band_order = (q2.groupby("discount_band")["band_order"].min().sort_values().index.tolist())

if sel.empty:
    st.info("Choose at least one promotion format.")
else:
    losses = sel[sel["dollars_lift_pct"] < 0]
    deeper_more_units = sum(
        1 for _, g in sel.groupby("promotion_format")
        if g.loc[g["band_order"].idxmax(), "units_lift_pct"] == g["units_lift_pct"].max())
    n_fmt = sel["promotion_format"].nunique()

    def band_chart(value_col: str, label: str, title: str, mark_losses: bool) -> go.Figure:
        f = go.Figure()
        for fmt in [x for x in FORMAT_ORDER if x in q2_fmts]:
            part = sel[sel["promotion_format"] == fmt]
            part = part.set_index("discount_band").reindex([b for b in band_order if b in set(part["discount_band"])])
            vals = part[value_col]
            sparse = part["coverage"] == "Sparse"
            texts, colours_ = [], []
            for v, sp in zip(vals, sparse):
                t = pct(v)
                if mark_losses and v < 0:
                    t += " loss"
                if sp:
                    t += " (sparse)"
                texts.append(t)
                colours_.append(LOSS_RED if (mark_losses and v < 0) else colour(fmt))
            # legend-only entry, so the legend shows the format colour even if its first bar is red
            f.add_bar(name=fmt, x=[None], y=[None], marker_color=colour(fmt), legendgroup=fmt,
                      hoverinfo="skip")
            f.add_bar(
                name=fmt, legendgroup=fmt, showlegend=False,
                x=part.index, y=vals, marker_color=colours_,
                marker_pattern_shape=["/" if sp else "" for sp in sparse],
                text=texts, textposition="outside", textangle=0,
                customdata=list(zip(part["matched_weeks"], part["product_store_pairs"], part["coverage"])),
                hovertemplate=f"<b>%{{x}} · {fmt}</b><br>{label}: %{{y:+.1f}}%"
                              "<br>Matched weeks: %{customdata[0]:,.0f}"
                              "<br>Product-store pairs: %{customdata[1]:,.0f}"
                              "<br>Coverage: %{customdata[2]}<extra></extra>",
            )
        if mark_losses and (sel[value_col] < 0).any():
            f.add_bar(name="Loses sales dollars", x=[None], y=[None], marker_color=LOSS_RED,
                      hoverinfo="skip")
        style_fig(f, title, height=440)
        f.update_layout(barmode="group", bargap=0.18)
        f.update_xaxes(title="Discount band (shallow → deep)", type="category", categoryorder="array",
                       categoryarray=band_order)
        f.update_yaxes(title=f"{label} vs. own baseline (%)", ticksuffix="%")
        return f

    units_title = (f"{q2_cat}: the deepest band lifts units most for {deeper_more_units} of {n_fmt} "
                   f"format{'s' if n_fmt != 1 else ''}")
    if len(losses):
        dollars_title = (f"{q2_cat}: {len(losses)} band{'s' if len(losses) != 1 else ''} "
                         f"{'lose' if len(losses) != 1 else 'loses'} sales dollars (red)")
    else:
        dollars_title = f"{q2_cat}: every band shown adds sales dollars"
    show(band_chart("units_lift_pct", "Units lift", units_title, mark_losses=False))
    show(band_chart("dollars_lift_pct", "Dollars lift", dollars_title, mark_losses=True))

    sel_raw = q2_raw.loc[sel.index]
    q2_table = pd.DataFrame({
        "Promotion format": sel_raw["promotion_format"],
        "Discount band": sel_raw["discount_band"],
        "Matched weeks": [count(v) for v in sel_raw["matched_weeks"]],
        "Product-store pairs": [count(v) for v in sel_raw["product_store_pairs"]],
        "Units lift": [pct(v) for v in sel_raw["units_lift_pct"]],
        "Dollars lift": [pct(v) + (" loss" if v < 0 else "") for v in sel_raw["dollars_lift_pct"]],
        "Coverage": ["⚠ Sparse" if c == "Sparse" else "OK" for c in sel_raw["coverage"]],
    })

    def q2_style(r):
        out = []
        for c in r.index:
            s = ""
            if c == "Dollars lift" and r[c].endswith("loss"):
                s = f"color: {LOSS_RED}; font-weight: 700"
            if c == "Coverage" and r[c] != "OK":
                s = "background-color: #FCE8C3"
            if c == "Promotion format" and r[c] == HIGHLIGHT:
                s = f"background-color: {YELLOW}"
            out.append(s)
        return out

    st.dataframe(q2_table.style.apply(q2_style, axis=1), hide_index=True, width="stretch")
    st.caption("Each promoted week is compared with the average of the same product's unpromoted weeks "
               "in the same store and quarter. Sparse = fewer than 20 weeks or fewer than 5 "
               "product-store pairs; read with care. Hatched bars are sparse.")

# --------------------------------------------------------------------------- 7. Q3
st.header("Q3: More baskets or bigger baskets?")
explain(
    "Extra units can come from more shoppers buying the product (more baskets) or from each shopper "
    "buying more of it (more units per basket). The blue bars show the change in baskets and the "
    "yellow bars the change in units per basket, both against the same product's normal weeks. "
    "When the blue bar is much taller, the promotion is mainly attracting additional buyers rather "
    "than encouraging stockpiling.")
q3 = D["q3_baskets_vs_depth"].copy()
q3["category"] = q3["category"].fillna(ALL_CATEGORIES)
q3_cats = [ALL_CATEGORIES] + sorted(c for c in q3["category"].unique() if c != ALL_CATEGORIES)
q3_cat = st.selectbox("Category", q3_cats, index=0, key="q3_cat")
part = q3[q3["category"] == q3_cat].set_index("promotion_format").reindex(FORMAT_ORDER).dropna(how="all")
mostly_baskets = (part["more_baskets_pct"] > part["more_units_per_basket_pct"]).sum()
if mostly_baskets == len(part):
    q3_title = f"{q3_cat}: extra units come mostly from more baskets, not bigger baskets"
else:
    q3_title = (f"{q3_cat}: more baskets drive the extra units for {mostly_baskets} of "
                f"{len(part)} formats")
custom = part["matched_weeks"]
fig = go.Figure()
fig.add_bar(
    name="More baskets", x=[tick(f) for f in part.index], y=part["more_baskets_pct"], marker_color=BLUE,
    text=[f"{pct(v)} baskets" for v in part["more_baskets_pct"]], textposition="outside",
    customdata=custom,
    hovertemplate="<b>%{x}</b><br>More baskets: %{y:+.1f}%<br>Matched weeks: %{customdata:,.0f}"
                  "<extra></extra>",
)
fig.add_bar(
    name="More units per basket", x=[tick(f) for f in part.index], y=part["more_units_per_basket_pct"],
    marker_color=YELLOW,
    text=[f"{pct(v)} per basket" for v in part["more_units_per_basket_pct"]], textposition="outside",
    customdata=custom,
    hovertemplate="<b>%{x}</b><br>More units per basket: %{y:+.1f}%"
                  "<br>Matched weeks: %{customdata:,.0f}<extra></extra>",
)
style_fig(fig, q3_title, height=420)
fig.update_layout(barmode="group")
fig.update_xaxes(title="Promotion format")
fig.update_yaxes(title="Change vs. own baseline (%)", ticksuffix="%")
show(fig)

# --------------------------------------------------------------------------- 7b. promotion planner
st.header("Plan a promotion: what would it make?")
explain(
    "Pick a product, a store, how many weeks to promote it and the type of promotion and discount. "
    "The planner starts from that product's normal weeks in the database (its average units, sales "
    "dollars and baskets when it is not promoted) and applies the matched lift that this format and "
    "discount band achieved in its category (the Q2 results). "
    "It is an estimate from past matched differences, not a forecast, and nothing is written to the database.")

sim_base = D["sim_baseline"]
sim_lifts = D["q2_discount_bands_matched"]
sim_hist = D["sim_product_history"]
sim_q3 = D["q3_baskets_vs_depth"]

products = (sim_base[["category", "upc", "product_name"]].drop_duplicates()
            .sort_values(["category", "product_name"]))
product_label = {r.upc: f"{r.product_name}  ·  {r.category}  ·  UPC {r.upc}" for r in products.itertuples()}

c1, c2, c3 = st.columns([2.4, 1.3, 0.9])
sim_upc = c1.selectbox("Product", list(product_label), format_func=product_label.get, key="sim_upc")
prod_base = sim_base[sim_base["upc"] == sim_upc]
sim_cat = prod_base["category"].iloc[0]
sim_name = prod_base["product_name"].iloc[0]
store_ids = sorted(int(s) for s in prod_base["store_id"])
sim_store = c2.selectbox(
    "Store", ["all"] + store_ids, key="sim_store",
    format_func=lambda s: f"All {len(store_ids)} stores that sell it" if s == "all" else f"Store {s}")
sim_weeks = int(c3.number_input("Weeks on promotion", min_value=1, max_value=52, value=4, step=1,
                                key="sim_weeks"))

cat_lifts = sim_lifts[sim_lifts["category"] == sim_cat]
sim_formats = [f for f in FORMAT_ORDER if f in set(cat_lifts["promotion_format"])]
c4, c5 = st.columns(2)
sim_fmt = c4.selectbox("Promotion type", sim_formats, key="sim_fmt",
                       index=sim_formats.index(HIGHLIGHT) if HIGHLIGHT in sim_formats else 0)
fmt_bands = cat_lifts[cat_lifts["promotion_format"] == sim_fmt].sort_values("band_order")
band_list = list(fmt_bands["discount_band"])
sim_band = c5.selectbox("Discount", band_list, key="sim_band", index=len(band_list) - 1)

scope = prod_base if sim_store == "all" else prod_base[prod_base["store_id"] == sim_store]
scope_txt = f"all {len(store_ids)} stores that sell it" if sim_store == "all" else f"store {sim_store}"
lift = fmt_bands[fmt_bands["discount_band"] == sim_band].iloc[0]
q3_match = sim_q3[(sim_q3["category"] == sim_cat) & (sim_q3["promotion_format"] == sim_fmt)]
baskets_lift = q3_match["more_baskets_pct"].iloc[0] if len(q3_match) else None


def scenario(units_pct, dollars_pct, baskets_pct):
    """Normal vs promoted totals for the chosen product, stores and weeks."""
    nu = scope["units_per_week"].sum() * sim_weeks
    nd = scope["dollars_per_week"].sum() * sim_weeks
    nb = scope["baskets_per_week"].sum() * sim_weeks
    pu = nu * (1 + units_pct / 100)
    pd_ = nd * (1 + dollars_pct / 100)
    pb = nb * (1 + baskets_pct / 100) if baskets_pct is not None else None
    return nu, nd, nb, pu, pd_, pb


n_units, n_dollars, n_baskets, p_units, p_dollars, p_baskets = scenario(
    lift["units_lift_pct"], lift["dollars_lift_pct"], baskets_lift)
extra_dollars = p_dollars - n_dollars
extra_units = p_units - n_units
loss = extra_dollars < 0

verdict = "a loss in sales dollars" if loss else "extra sales dollars"
st.markdown(
    f"Running **{sim_fmt}** at **{sim_band}** on **{sim_name}** for **{sim_weeks} "
    f"week{'s' if sim_weeks != 1 else ''}** in {scope_txt} is estimated to bring in "
    f"**{dollars(p_dollars)}**, versus {dollars(n_dollars)} in normal weeks: "
    f"**{dollars(extra_dollars, signed=True)}** ({pct(lift['dollars_lift_pct'])}), {verdict}.")

m = st.columns(4)
m[0].metric("Sales dollars with promotion", dollars(p_dollars),
            delta=f"{dollars(extra_dollars, signed=True)}{' loss' if loss else ''}".replace(core.MINUS, "-"))
m[1].metric("Extra sales dollars", dollars(extra_dollars, signed=True) + (" loss" if loss else ""))
m[2].metric("Units sold with promotion", count(round(p_units)),
            delta=f"{'+' if extra_units >= 0 else '-'}{count(round(abs(extra_units)))} units "
                  f"({pct(lift['units_lift_pct'])})")
m[3].metric(f"Price per unit (normal {dollars(n_dollars / n_units) if n_units else 'n/a'})",
            dollars(p_dollars / p_units) if p_units else "n/a")

if lift["coverage"] == "Sparse":
    st.warning(f"Few past weeks back this estimate ({count(lift['matched_weeks'])} matched weeks, "
               f"{count(lift['product_store_pairs'])} product-store pairs). Treat it as a rough guide.")

# --- what changes in the data
cat_total = D["category_totals"].set_index("category").loc[sim_cat, "dollars"]
all_total = D["kpi_totals"].iloc[0]["dollars"]


def small_pct(part, whole):
    if not whole:
        return "n/a"
    share = 100 * part / whole
    if 0 < abs(share) < 0.001:
        return f"{'+' if share > 0 else core.MINUS}<0.001%"
    return f"{share:+.3f}%".replace("-", core.MINUS)


rows = [
    ("Units", count(round(n_units)), count(round(p_units)),
     f"{'+' if extra_units >= 0 else core.MINUS}{count(round(abs(extra_units)))} ({pct(lift['units_lift_pct'])})"),
    ("Sales dollars", dollars(n_dollars), dollars(p_dollars),
     f"{dollars(extra_dollars, signed=True)} ({pct(lift['dollars_lift_pct'])}){' loss' if loss else ''}"),
]
if p_baskets is not None:
    rows.append(("Baskets with the product", count(round(n_baskets)), count(round(p_baskets)),
                 f"{'+' if p_baskets >= n_baskets else core.MINUS}{count(round(abs(p_baskets - n_baskets)))} "
                 f"({pct(baskets_lift)})"))
rows += [
    ("Price per unit", dollars(n_dollars / n_units) if n_units else "n/a",
     dollars(p_dollars / p_units) if p_units else "n/a",
     dollars(p_dollars / p_units - n_dollars / n_units, signed=True) if n_units and p_units else "n/a"),
    (f"{sim_cat} sales dollars, whole dataset", dollars(cat_total), dollars(cat_total + extra_dollars),
     f"{dollars(extra_dollars, signed=True)} ({small_pct(extra_dollars, cat_total)})"),
    ("All sales dollars, whole dataset", dollars(all_total), dollars(all_total + extra_dollars),
     f"{dollars(extra_dollars, signed=True)} ({small_pct(extra_dollars, all_total)})"),
]
left = st.container()                # table full width ...
right = st.columns([1.2, 1])[0]      # ... chart underneath, half width
with left:
    st.markdown("**What changes in the data**")
    change_df = pd.DataFrame(rows, columns=["", "Normal weeks", "With this promotion", "Change"])
    st.dataframe(
        change_df.style.apply(lambda r: [f"color: {LOSS_RED}; font-weight: 700"
                                         if c == "Change" and "loss" in str(r[c]) else "" for c in r.index],
                              axis=1),
        hide_index=True, width="stretch")
    st.caption(f"The last two rows show how the totals at the top of the page would move if these "
               f"{sim_weeks} normal week{'s' if sim_weeks != 1 else ''} had run this promotion instead.")
with right:
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Units", "Sales dollars"), horizontal_spacing=0.2)
    promo_col = colour(sim_fmt)
    for i, (nv, pv, fmt_v, bad) in enumerate([
            (n_units, p_units, lambda v: count(round(v)), extra_units < 0),
            (n_dollars, p_dollars, dollars, loss)], start=1):
        fig.add_bar(x=["Normal weeks", "With promotion"], y=[nv, pv], row=1, col=i, showlegend=False,
                    marker_color=[GREY, LOSS_RED if bad else promo_col],
                    text=[fmt_v(nv), fmt_v(pv) + ("<br>loss" if bad and i == 2 else "")],
                    textposition="outside",
                    customdata=[lift["matched_weeks"]] * 2,
                    hovertemplate="<b>%{x}</b><br>%{text}<br>Lift based on %{customdata:,.0f} matched weeks"
                                  "<extra></extra>")
        fig.update_yaxes(range=[0, max(nv, pv) * 1.35], row=1, col=i)
    style_fig(fig, f"{sim_weeks} week{'s' if sim_weeks != 1 else ''}: {dollars(extra_dollars, signed=True)} "
                   f"in sales dollars", height=330)
    fig.update_yaxes(title_text="Total for the period", row=1, col=1)
    fig.update_yaxes(tickprefix="$", row=1, col=2)
    show(fig)

hist = sim_hist[(sim_hist["upc"] == sim_upc) & (sim_hist["promotion_format"] == sim_fmt)]
if len(hist):
    h = hist.iloc[0]
    st.caption(f"For reference, this product's own past {sim_fmt} weeks ({count(h['matched_weeks'])} matched "
               f"weeks, any discount) showed {pct(h['units_lift_pct'])} units and {pct(h['dollars_lift_pct'])} "
               f"sales dollars against its normal weeks.")
else:
    st.caption(f"This product has no matched past weeks with {sim_fmt}; the estimate uses its category.")

with st.expander(f"Compare every promotion type and discount for this product ({scope_txt}, "
                 f"{sim_weeks} week{'s' if sim_weeks != 1 else ''})"):
    options = []
    for _, r in cat_lifts.sort_values(["promotion_format", "band_order"]).iterrows():
        _, nd_, _, pu_, pd2, _ = scenario(r["units_lift_pct"], r["dollars_lift_pct"], None)
        options.append({
            "Promotion type": r["promotion_format"], "Discount": r["discount_band"],
            "_extra": pd2 - nd_,
            "Estimated sales dollars": dollars(pd2),
            "Extra sales dollars": dollars(pd2 - nd_, signed=True) + (" loss" if pd2 < nd_ else ""),
            "Units lift": pct(r["units_lift_pct"]),
            "Coverage": "⚠ Sparse" if r["coverage"] == "Sparse" else "OK",
        })
    opt = pd.DataFrame(options).sort_values("_extra", ascending=False).drop(columns="_extra")

    def opt_style(r):
        chosen = r["Promotion type"] == sim_fmt and r["Discount"] == sim_band
        return [("background-color: #E3ECF6; font-weight: 700" if chosen else "")
                + (f"; color: {LOSS_RED}" if c == "Extra sales dollars" and "loss" in r[c] else "")
                for c in r.index]

    st.dataframe(opt.style.apply(opt_style, axis=1), hide_index=True, width="stretch")
    st.caption("Sorted by extra sales dollars. Your current choice is highlighted.")

# --------------------------------------------------------------------------- 8. data quality
st.header("Data quality")
explain(
    "This is the data steward's log of known problems in the source data and how each one was handled. "
    "Most issues are kept in the data and either reported separately or excluded from one specific "
    "analysis, so the totals above are not affected. ACCEPTED means the handling is agreed; OPEN means "
    "it still needs a decision or more data. The last row explains why this dashboard shows revenue, "
    "not profit.")
STATUS_STYLE = {"OPEN": ("#FDECEA", "#A12A1E"), "ACCEPTED": ("#E6F4EA", "#1E6B34")}
dq = raw["quality_issue_log"]
head = ["#", "Dimension", "Entity", "Key", "Issue", "Rows affected", "Handling", "Owner", "Status"]
rows_html = []
for _, r in dq.iterrows():
    bg, fg = STATUS_STYLE.get(str(r["status"]).upper(), ("#EEF0F3", "#444"))
    pill = (f'<span style="background:{bg};color:{fg};border:1px solid {fg};border-radius:999px;'
            f'padding:1px 10px;font-size:0.8rem;font-weight:600;white-space:nowrap">'
            f'{html.escape(str(r["status"]))}</span>')
    cells = [r["issue_id"], r["quality_dimension"], r["entity"], r["entity_key"], r["issue"],
             count(r["rows_affected"]) if pd.notna(r["rows_affected"]) else "",
             r["handling"], r["owner"]]
    tds = "".join(f"<td>{html.escape('' if c is None or (not isinstance(c, str) and pd.isna(c)) else str(c))}</td>"
                  for c in cells)
    rows_html.append(f"<tr>{tds}<td>{pill}</td></tr>")
st.markdown(
    '<style>.dq{border-collapse:collapse;width:100%;font-size:0.85rem}'
    '.dq th,.dq td{border-bottom:1px solid #E3E6EA;padding:6px 8px;text-align:left;vertical-align:top}'
    '.dq th{background:#F5F6F8}</style>'
    f'<table class="dq"><thead><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr></thead>'
    f'<tbody>{"".join(rows_html)}</tbody></table>',
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------- 9. live demo cell
st.header("Live demo cell")
explain(
    "This panel follows one matched comparison: a single pretzel product in one store during one quarter, "
    "on a price reduction. It compares the promoted weeks with the average of that product's normal "
    "weeks in the same store and quarter, scaled to the same number of weeks. "
    "If a sales row behind it is changed and committed in the database, press Refresh data and these "
    "numbers update, which shows the dashboard reads live data.")
st.markdown("Store 367 · UPC 1111009477 (private-label mini twist pretzels) · 2009 Q1 · price reduction only")
demo = raw["demo_cell"]
if demo.empty:
    st.warning("The demo row was not found in supermarket.promotion_comparison.")
else:
    d = demo.iloc[0]
    weeks = int(d["promoted_weeks"])
    c = st.columns(6)
    c[0].metric(f"Promoted units ({weeks} week{'s' if weeks != 1 else ''})", count(d["promoted_units"]))
    c[1].metric("Baseline units", str(d["baseline_units"]))
    c[2].metric("Units lift", pct(d["units_lift_pct"]))
    c[3].metric("Promoted dollars", dollars(d["promoted_dollars"]))
    c[4].metric("Baseline dollars", dollars(d["baseline_dollars"]))
    c[5].metric("Extra dollars", dollars(d["extra_dollars"], signed=True))
st.caption("Changes to this row in the database show here after Refresh (committed changes only).")

# --------------------------------------------------------------------------- footer
st.divider()
st.caption(FOOTER)
