"""Zippto Night Owl dashboard (M5). Run from the repo root:
    streamlit run app/streamlit_app.py
Reads only the clean files in data/clean, so it always matches the SQL answers."""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).resolve().parents[1] / "data" / "clean"
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
NIGHT_BAND = "00-04 Night"
COLOURS = {"Night": "#257de0", "Day": "#f47230", "Free delivery": "#008a17", "Control": "#6a4ce2"}
INK, GRID = "#666666", "#e6e6e6"

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")


# ---------- Data ----------
@st.cache_data
def load_orders():
    """One row per clean delivered order since launch, with its full contribution margin."""
    columns = ["order_id", "customer_id", "store_id", "city", "order_ts", "order_date", "hour_band",
               "is_night", "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost",
               "packaging_cost", "margin_before_store", "on_time"]
    df = pd.read_parquet(DATA / "order_margin.parquet", columns=columns)
    df["order_date"] = pd.to_datetime(df["order_date"])
    groups = pd.read_parquet(DATA / "experiment_users.parquet",
                             columns=["customer_id", "experiment_group"])
    df = df.merge(groups, on="customer_id", how="left", validate="many_to_one")
    df["group"] = df["experiment_group"].map({"free_delivery": "Free delivery", "control": "Control"})
    df["week"] = (df["order_date"] - pd.Timestamp("2026-09-28")).dt.days // 7 + 1
    df["period"] = df["is_night"].map({True: "Night", False: "Day"})

    # Split each store-night's fixed cost equally over that store-night's orders.
    # (Every store-night has at least one order, so no cost is lost.)
    nights = pd.read_parquet(DATA / "store_nights.parquet",
                             columns=["store_id", "order_date", "orders", "store_night_cost"])
    nights["order_date"] = pd.to_datetime(nights["order_date"])
    nights["share"] = nights["store_night_cost"] / nights["orders"]
    df = df.merge(nights[["store_id", "order_date", "share"]], on=["store_id", "order_date"],
                  how="left", validate="many_to_one")
    df["store_cost"] = df["share"].where(df["is_night"], 0.0).fillna(0.0)
    df["margin"] = df["margin_before_store"] - df["store_cost"]
    return df.drop(columns=["share", "experiment_group"])


@st.cache_data
def load_csv(name):
    return pd.read_csv(DATA / name)


def summarise(df, by):
    """The six dashboard metrics for each value of `by`."""
    out = df.groupby(by, observed=True).agg(
        Orders=("order_id", "size"), GMV=("gmv", "sum"), AOV=("gmv", "mean"),
        Margin=("margin", "mean"), OnTime=("on_time", "mean"))
    per_customer = df.groupby([by, "customer_id"], observed=True).size()
    out["Repeat"] = (per_customer >= 2).groupby(level=0, observed=True).mean() * 100
    out["OnTime"] *= 100
    return out.rename(columns={"Margin": "Margin per order", "OnTime": "On-time %",
                               "Repeat": "Repeat rate %"}).reset_index()


# ---------- Display helpers ----------
def rupees(value, decimals=2):
    return f"{'−' if value < 0 else ''}₹{abs(value):,.{decimals}f}"


def big_rupees(value):
    return f"₹{value / 1e7:,.2f} cr" if abs(value) >= 1e7 else f"₹{value / 1e5:,.2f} lakh"


FORMATS = {
    "GMV": st.column_config.NumberColumn("GMV (₹)", format="%,.0f"),
    "AOV": st.column_config.NumberColumn("AOV (₹)", format="%.2f"),
    "Orders": st.column_config.NumberColumn(format="%,d"),
    "Margin per order": st.column_config.NumberColumn("Margin per order (₹)", format="%.2f"),
    "On-time %": st.column_config.NumberColumn(format="%.1f"),
    "Repeat rate %": st.column_config.NumberColumn(format="%.1f"),
}


def table(df, **kwargs):
    st.dataframe(df, hide_index=True, column_config=FORMATS, **kwargs)


def style(fig, y_title="", x_title="", height=340):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      paper_bgcolor="white", bargap=0.45, hoverlabel=dict(bgcolor="white"),
                      legend=dict(orientation="h", y=1.12, x=0), font=dict(color=INK, size=13))
    fig.update_xaxes(title=x_title, showgrid=False, linecolor=GRID)
    fig.update_yaxes(title=y_title, gridcolor=GRID, zerolinecolor="#999999")
    return fig


def line_chart(series, y_title, y_format=",.2f"):
    fig = go.Figure()
    for name, (x, y) in series.items():
        fig.add_scatter(x=x, y=y, name=name, mode="lines+markers",
                        line=dict(color=COLOURS[name], width=2), marker=dict(size=8),
                        hovertemplate="%{y:" + y_format + "}")
    fig.update_layout(hovermode="x unified", showlegend=True)
    fig.update_xaxes(dtick=1)
    return style(fig, y_title, "Week since launch")


def bar_chart(x, y, y_title, colour=COLOURS["Night"]):
    fig = go.Figure(go.Bar(x=x, y=y, marker=dict(color=colour, cornerradius=4),
                           text=[f"{'−' if v < 0 else ''}{abs(v):,.1f}" for v in y],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{y:,.2f}<extra></extra>"))
    return style(fig, y_title)


# ---------- Header and filters ----------
orders = load_orders()

st.title("Zippto Night Owl")
st.markdown("**Are late-night orders making or losing money?** Night orders lose **₹21.52** each after "
            "all costs, while day orders make **₹97.17**. Low volume is the cause, and it differs by city.")

f1, f2, f3, f4 = st.columns([3, 3, 2, 2])
cities = f1.multiselect("City", CITIES, placeholder="All cities")
bands = f2.multiselect("Hour band (IST)", sorted(orders["hour_band"].unique()), placeholder="All hours")
week_from, week_to = f3.select_slider("Week since launch", options=list(range(1, 9)), value=(1, 8))
group = f4.selectbox("Experiment group", ["All users", "Free delivery", "Control"])

view = orders[orders["week"].between(week_from, week_to)]
if cities:
    view = view[view["city"].isin(cities)]
if bands:
    view = view[view["hour_band"].isin(bands)]
if group != "All users":
    view = view[view["group"] == group]

if view.empty:
    st.warning("No orders match these filters. Try widening them.")
    st.stop()

# ---------- Headline numbers ----------
repeat = (view.groupby("customer_id").size() >= 2).mean() * 100
for column, (label, value, tip) in zip(st.columns(6), [
    ("Orders", f"{len(view):,}", "Clean delivered orders in this selection"),
    ("GMV", big_rupees(view["gmv"].sum()), "Before refunds"),
    ("AOV", rupees(view["gmv"].mean()), "Average GMV per order"),
    ("Margin per order", rupees(view["margin"].mean()),
     "Net revenue minus rider, packaging and night store cost"),
    ("Repeat rate", f"{repeat:.1f}%", "Customers in this selection with 2 or more orders in it"),
    ("On-time", f"{view['on_time'].mean() * 100:.1f}%",
     "Delivered within the promise: 15 min at night, 10 min by day"),
]):
    column.metric(label, value, help=tip)

tab_trend, tab_margin, tab_drill, tab_exp, tab_next, tab_quality = st.tabs(
    ["Trends", "Unit economics", "Drill-down", "Experiment", "Decision and forecast", "Data quality"])

# ---------- Trends ----------
with tab_trend:
    metric = st.radio("Metric by week", ["Orders", "GMV", "AOV", "Margin per order", "Repeat rate %",
                                         "On-time %"], horizontal=True)
    parts = {p: summarise(d, "week") for p, d in view.groupby("period")}
    st.plotly_chart(line_chart({p: (parts[p]["week"], parts[p][metric]) for p in ("Night", "Day")
                                if p in parts}, metric, ",.0f" if metric in ("Orders", "GMV") else ",.2f"),
                    key="trend")
    if metric == "Repeat rate %":
        st.caption("Here, repeat means 2 or more orders within the same week.")
    if metric == "On-time %":
        st.caption("Not like for like: the promise is 15 minutes at night and 10 minutes by day.")
    st.subheader("Night and day compared")
    table(summarise(view, "period").rename(columns={"period": "Period"}))

# ---------- Unit economics ----------
with tab_margin:
    left, right = st.columns(2)
    with left:
        st.subheader("Margin per order by hour band")
        by_band = summarise(view, "hour_band")
        st.plotly_chart(bar_chart(by_band["hour_band"].str.replace(" ", "<br>"), by_band["Margin per order"], "₹ per order"),
                        key="band")
    with right:
        st.subheader("Night margin per order by city")
        night = view[view["is_night"]]
        if night.empty:
            st.info("This selection has no night orders.")
        else:
            by_city = summarise(night, "city").sort_values("Margin per order", ascending=False)
            st.plotly_chart(bar_chart(by_city["city"], by_city["Margin per order"], "₹ per order"),
                            key="city")
    st.subheader("From GMV to margin (₹ per order)")
    build = view.groupby(["city", "period"]).agg(
        Orders=("order_id", "size"), GMV=("gmv", "mean"), Discount=("discount", "mean"),
        Fee=("delivery_fee", "mean"), Net=("net_revenue", "mean"), Rider=("rider_cost", "mean"),
        Packaging=("packaging_cost", "mean"), Store=("store_cost", "mean"), Margin=("margin", "mean"))
    build = build.reset_index().rename(columns={
        "city": "City", "period": "Period", "Fee": "Delivery fee", "Net": "Net revenue",
        "Rider": "Rider cost", "Store": "Night store cost", "Margin": "Margin per order"})
    money = [c for c in build.columns if c not in ("City", "Period", "Orders")]
    st.dataframe(build, hide_index=True, column_config={
        "Orders": FORMATS["Orders"], **{c: st.column_config.NumberColumn(format="%.2f") for c in money}})
    st.caption("Net revenue = 22% of (GMV − discount) + delivery fee. Each night store costs ₹2,300 a night, "
               "split equally over that night's orders. If you filter to one experiment group, it carries only "
               "its own orders' share. Refunds are not deducted, following the brief's formula.")

# ---------- Drill-down ----------
with tab_drill:
    st.caption("City → store → date → individual orders. The filters above still apply.")
    st.subheader("1. Cities")
    table(summarise(view, "city").rename(columns={"city": "City"}))
    c1, c2, c3 = st.columns(3)
    city = c1.selectbox("Choose a city", [c for c in CITIES if c in set(view["city"])])
    in_city = view[view["city"] == city]
    store = c2.selectbox("Choose a store", sorted(in_city["store_id"].unique()))
    in_store = in_city[in_city["store_id"] == store]
    dates = sorted(in_store["order_date"].dt.date.unique())
    day = c3.selectbox("Choose a date", dates, format_func=lambda d: d.strftime("%d %b %Y"))
    st.subheader(f"2. Stores in {city}")
    table(summarise(in_city, "store_id").rename(columns={"store_id": "Store"}))
    on_day = in_store[in_store["order_date"].dt.date == day].sort_values("order_ts")
    st.subheader(f"3. {store} on {day:%d %b %Y}: {len(on_day)} orders, "
                 f"{rupees(on_day['margin'].mean())} margin per order")
    st.dataframe(on_day[["order_id", "order_ts", "group", "gmv", "discount", "delivery_fee",
                         "net_revenue", "rider_cost", "packaging_cost", "store_cost", "margin", "on_time"]],
                 hide_index=True, column_config={
                     "order_ts": st.column_config.DatetimeColumn("Placed (IST)", format="HH:mm:ss"),
                     **{c: st.column_config.NumberColumn(format="%.2f") for c in
                        ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost",
                         "packaging_cost", "store_cost", "margin"]}})

# ---------- Experiment ----------
with tab_exp:
    st.caption("All 42,000 assigned users over all 8 weeks. The filters above do not change this tab, "
               "because the random split is only valid for everyone who was assigned.")
    e1, e2, e3 = st.columns(3)
    e1.metric("Night orders per user", "+14.9%", help="0.747 with free delivery, 0.650 in control")
    e2.metric("Users who ordered at night", "+0.35 pts", help="Not significant (p = 0.38)")
    e3.metric("Night margin per user", "−₹12.48", help="Before store cost, which both groups share")
    st.subheader("The lift faded to zero by week 8")
    weekly = load_csv("experiment_weekly.csv")
    st.plotly_chart(line_chart({"Free delivery": (list(range(1, 9)), weekly["free"]),
                                "Control": (list(range(1, 9)), weekly["control"])},
                               "Night orders per user", ",.4f"), key="novelty")
    names = {"metric": "Metric", "free": "Free delivery", "control": "Control", "diff": "Difference",
             "ci_low": "95% CI low", "ci_high": "95% CI high", "lift_%": "Lift %", "p_value": "p-value"}
    numbers = {n: st.column_config.NumberColumn(format="%.4f") for n in names.values() if n != "Metric"}
    numbers["Lift %"] = st.column_config.NumberColumn(format="%.1f")
    st.dataframe(load_csv("experiment_effects.csv").rename(columns=names), hide_index=True,
                 column_config=numbers)
    st.caption("* Before the night store cost. A p-value of 0.0000 means below 0.00005.")
    with st.expander("Weekly numbers"):
        st.dataframe(weekly.rename(columns=names), hide_index=True, column_config=numbers)

# ---------- Decision and forecast ----------
with tab_next:
    st.caption("Uses all users and weeks. The filters above do not change this tab.")
    st.markdown("- **Everywhere:** end free delivery.\n- **Bengaluru:** keep nights running.\n"
                "- **Mumbai:** run a time-limited trial with the fee on.\n"
                "- **Gurugram and Hyderabad:** pause nights.")
    scenario = load_csv("fee_scenario.csv")
    st.subheader("Estimated 8-week night profit if everyone paid the ₹25 fee")
    fig = bar_chart(scenario["city"], scenario["fee_profit"] / 1000, "₹ thousand")
    fig.update_traces(error_y=dict(type="data", symmetric=False, color="#191919", thickness=1.5,
                                   array=(scenario["ci_high"] - scenario["fee_profit"]) / 1000,
                                   arrayminus=(scenario["fee_profit"] - scenario["ci_low"]) / 1000),
                      textposition="none")
    st.plotly_chart(fig, key="scenario")
    st.caption("Lines show 95% confidence intervals. Assumes everyone would behave like the control group.")
    whole = st.column_config.NumberColumn(format="%,.0f")
    st.dataframe(scenario.drop(columns="orders_per_store_night").rename(columns={
        "city": "City", "actual_profit": "Actual (₹)", "fee_profit": "Everyone pays (₹)",
        "ci_low": "95% CI low", "ci_high": "95% CI high"}), hide_index=True,
        column_config={c: whole for c in ["Actual (₹)", "Everyone pays (₹)", "95% CI low", "95% CI high"]})
    st.subheader("Night demand forecast: next 4 weeks, everyone pays")
    one = st.column_config.NumberColumn(format="%.1f")
    st.dataframe(load_csv("bonus_forecast.csv").rename(columns={
        "city": "City", "orders_per_week": "Orders per week", "low": "95% low", "high": "95% high",
        "4_week_total": "4-week total", "per_store_night": "Orders per store-night",
        "break_even": "Needed to break even"}), hide_index=True, column_config={
            **{c: whole for c in ["Orders per week", "95% low", "95% high", "4-week total"]},
            "Orders per store-night": one, "Needed to break even": one})
    st.subheader("Do night users order more by day? No sign of it")
    st.dataframe(load_csv("bonus_day_orders.csv").rename(columns={
        "comparison": "Comparison", "night_users": "Night users", "others": "Others", "diff": "Difference",
        "ci_low": "95% CI low", "ci_high": "95% CI high", "p_value": "p-value"}), hide_index=True,
        column_config={c: st.column_config.NumberColumn(format="%.3f") for c in
                       ["Night users", "Others", "Difference", "95% CI low", "95% CI high", "p-value"]})

# ---------- Data quality ----------
with tab_quality:
    st.caption("All 16 weeks of raw data: 340,249 rows in, 316,981 clean delivered orders out.")
    st.dataframe(load_csv("quality_log.csv").rename(columns={
        "step": "Step", "issue": "Issue", "rows_affected": "Rows affected", "fix": "Fix",
        "rows_before": "Rows before", "rows_after": "Rows after"}), hide_index=True,
        column_config={c: st.column_config.NumberColumn(format="%,d") for c in
                       ["Rows affected", "Rows before", "Rows after"]})