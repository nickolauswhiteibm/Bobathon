# app.py
from __future__ import annotations

import math
from typing import Dict, Tuple

import altair as alt
import networkx as nx
import pandas as pd
import streamlit as st

from data_generator import GenerateConfig, generate_all


st.set_page_config(page_title="Deductions Process Intelligence (As‑Is vs To‑Be)", layout="wide")


@st.cache_data(show_spinner=False)
def load_data() -> Dict[str, pd.DataFrame]:
    return generate_all(GenerateConfig(), seed=42)


def _fmt_currency(x: float) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return "${:,.0f}".format(x)


def _fmt_pct(x: float) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return "{:.1%}".format(x)


def _kpi_row(label: str, as_is: float, to_be: float, fmt="num"):
    if fmt == "currency":
        a, b = _fmt_currency(as_is), _fmt_currency(to_be)
    elif fmt == "pct":
        a, b = _fmt_pct(as_is), _fmt_pct(to_be)
    else:
        a, b = f"{as_is:,.0f}", f"{to_be:,.0f}"
    delta = (to_be - as_is) if (as_is is not None and to_be is not None) else None
    if fmt == "pct":
        d = f"{delta*100:+.1f} pp" if delta is not None else "-"
    elif fmt == "currency":
        d = _fmt_currency(delta) if delta is not None else "-"
    else:
        d = f"{delta:+,.0f}" if delta is not None else "-"
    return label, a, b, d


def _apply_filters(df: pd.DataFrame, filters: Dict) -> pd.DataFrame:
    out = df.copy()
    if filters["customer_ids"]:
        out = out[out["customer_id"].isin(filters["customer_ids"])]
    if filters["categories"]:
        out = out[out["reason_category"].isin(filters["categories"])]
    if filters["analysts"]:
        out = out[out["assigned_analyst_id"].isin(filters["analysts"])]
    if filters["status"] != "All":
        out = out[out["status"].eq(filters["status"])]
    out = out[(out["created_at"] >= filters["created_range"][0]) & (out["created_at"] <= filters["created_range"][1])]
    return out


def _scenario_color(s: str) -> str:
    return "#1f77b4" if s == "As-Is" else "#2ca02c"


def _alt_theme():
    return {
        "config": {
            "axis": {"labelFontSize": 12, "titleFontSize": 12},
            "legend": {"labelFontSize": 12, "titleFontSize": 12},
            "title": {"fontSize": 16},
            "view": {"stroke": "transparent"},
        }
    }


alt.themes.register("clean_exec", _alt_theme)
alt.themes.enable("clean_exec")


data = load_data()
dim_customers = data["dim_customers"]
dim_analysts = data["dim_analysts"]
tax = data["dim_reason_taxonomy"]
docs = data["dim_doc_requirements"]
asis = data["fact_deductions_as_is"].copy()
tobe = data["fact_deductions_to_be"].copy()
event_log = data["event_log"].copy()

asis["scenario"] = "As-Is"
tobe["scenario"] = "To-Be"
all_cases = pd.concat([asis, tobe], ignore_index=True)

min_date = min(all_cases["created_at"].min(), all_cases["invoice_date"].min())
max_date = all_cases["created_at"].max()

st.title("Deductions Process Intelligence — As‑Is vs To‑Be")
st.caption("Synthetic but statistically coherent dataset (fixed seed) for retail/CPG deductions: pricing, shortages, promo compliance.")


with st.sidebar:
    st.subheader("Filters")
    customer_ids = st.multiselect(
        "Retail accounts",
        options=dim_customers["customer_id"].tolist(),
        default=[],
        format_func=lambda cid: f"{cid} — {dim_customers.set_index('customer_id').loc[cid, 'customer_name']}",
    )
    categories = st.multiselect(
        "Deduction categories",
        options=sorted(all_cases["reason_category"].unique().tolist()),
        default=sorted(all_cases["reason_category"].unique().tolist()),
    )
    analysts = st.multiselect(
        "Analysts",
        options=dim_analysts["analyst_id"].tolist(),
        default=[],
        format_func=lambda aid: f"{aid} — {dim_analysts.set_index('analyst_id').loc[aid, 'analyst_name']}",
    )
    status = st.selectbox("Case status", options=["All", "Open", "Closed"], index=0)
    created_range = st.slider(
        "Created date range",
        min_value=min_date.to_pydatetime(),
        max_value=max_date.to_pydatetime(),
        value=(pd.Timestamp(max(min_date, max_date - pd.Timedelta(days=365))).to_pydatetime(), max_date.to_pydatetime()),
    )

    st.divider()
    st.subheader("To‑Be assumptions (display)")
    st.caption("These assumptions are embedded into the to‑be simulation (faster cycle times, fewer handoffs, improved recovery, higher tagging completeness).")

filters = {
    "customer_ids": customer_ids,
    "categories": categories,
    "analysts": analysts,
    "status": status,
    "created_range": (pd.Timestamp(created_range[0]), pd.Timestamp(created_range[1])),
}

asis_f = _apply_filters(asis, filters)
tobe_f = _apply_filters(tobe, filters)


tabs = st.tabs(
    [
        "Executive Summary",
        "Backlog & Aging",
        "Recovery & Leakage",
        "Root Causes & Categories",
        "Analyst Productivity",
        "Process Map (Happy vs Unhappy)",
        "Prioritization Worklist",
        "Financial Impact Forecast",
        "Data Dictionary",
    ]
)


def _kpis(df: pd.DataFrame) -> Dict[str, float]:
    open_df = df[df["status"].eq("Open")]
    closed_df = df[df["status"].eq("Closed")]
    open_balance = float(open_df["open_amount"].sum())
    backlog_count = int(open_df.shape[0])
    aged90 = int(open_df[open_df["age_days_as_of_end"] > 90].shape[0])
    aged90_bal = float(open_df[open_df["age_days_as_of_end"] > 90]["open_amount"].sum())
    recovery_pct = float(closed_df["recovered_amount"].sum() / max(closed_df["open_amount"].sum(), 1e-9))
    leakage_pct = float(closed_df["concession_amount"].sum() / max(closed_df["open_amount"].sum(), 1e-9))
    avg_cycle = float(closed_df["cycle_time_days"].mean()) if closed_df.shape[0] else float("nan")
    sla_breach = float(df["sla_resolution_breach"].mean()) if df.shape[0] else float("nan")
    root_tag = float(closed_df["root_cause_tagged"].mean()) if closed_df.shape[0] else float("nan")
    handoffs = float(df["handoff_count"].mean()) if df.shape[0] else float("nan")
    return {
        "open_balance": open_balance,
        "backlog_count": backlog_count,
        "aged90_count": aged90,
        "aged90_balance": aged90_bal,
        "recovery_pct": recovery_pct,
        "leakage_pct": leakage_pct,
        "avg_cycle_days": avg_cycle,
        "sla_breach_rate": sla_breach,
        "root_cause_tag_rate": root_tag,
        "avg_handoffs": handoffs,
    }


def _trend_monthly(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["month"] = d["created_at"].dt.to_period("M").dt.to_timestamp()
    open_mask = d["status"].eq("Open")
    out = (
        d.groupby(["month"])
        .agg(
            created_cases=("case_id", "count"),
            open_cases=("status", lambda x: int((x == "Open").sum())),
            open_balance=("open_amount", lambda x: float(x[open_mask.loc[x.index]].sum()) if len(x) else 0.0),
        )
        .reset_index()
    )
    return out


def _line_compare(df_as: pd.DataFrame, df_tb: pd.DataFrame, x: str, y: str, title: str, yfmt: str = "num"):
    a = df_as[[x, y]].assign(scenario="As-Is")
    b = df_tb[[x, y]].assign(scenario="To-Be")
    d = pd.concat([a, b], ignore_index=True)
    chart = (
        alt.Chart(d)
        .mark_line(point=True)
        .encode(
            x=alt.X(f"{x}:T", title=""),
            y=alt.Y(f"{y}:Q", title="", axis=alt.Axis(format="$,.0f" if yfmt == "currency" else None)),
            color=alt.Color("scenario:N", scale=alt.Scale(domain=["As-Is", "To-Be"], range=[_scenario_color("As-Is"), _scenario_color("To-Be")])),
            tooltip=[alt.Tooltip(f"{x}:T"), alt.Tooltip("scenario:N"), alt.Tooltip(f"{y}:Q", format="$,.0f" if yfmt == "currency" else ",.0f")],
        )
        .properties(height=280, title=title)
    )
    return chart


with tabs[0]:
    k_as = _kpis(asis_f)
    k_tb = _kpis(tobe_f)

    st.subheader("Key KPIs (filtered)")
    rows = [
        _kpi_row("Open deductions balance", k_as["open_balance"], k_tb["open_balance"], fmt="currency"),
        _kpi_row("Open backlog (count)", k_as["backlog_count"], k_tb["backlog_count"], fmt="num"),
        _kpi_row("Open >90 days (count)", k_as["aged90_count"], k_tb["aged90_count"], fmt="num"),
        _kpi_row("Open >90 days balance", k_as["aged90_balance"], k_tb["aged90_balance"], fmt="currency"),
        _kpi_row("Recovery rate (closed)", k_as["recovery_pct"], k_tb["recovery_pct"], fmt="pct"),
        _kpi_row("Leakage rate (closed)", k_as["leakage_pct"], k_tb["leakage_pct"], fmt="pct"),
        _kpi_row("Avg cycle time (closed days)", k_as["avg_cycle_days"], k_tb["avg_cycle_days"], fmt="num"),
        _kpi_row("Resolution SLA breach rate", k_as["sla_breach_rate"], k_tb["sla_breach_rate"], fmt="pct"),
        _kpi_row("Root-cause tagging rate (closed)", k_as["root_cause_tag_rate"], k_tb["root_cause_tag_rate"], fmt="pct"),
        _kpi_row("Avg handoffs per case", k_as["avg_handoffs"], k_tb["avg_handoffs"], fmt="num"),
    ]
    kpi_df = pd.DataFrame(rows, columns=["Metric", "As-Is", "To-Be", "Δ"])
    st.dataframe(kpi_df, use_container_width=True, hide_index=True)

    st.divider()
    col1, col2 = st.columns([1.2, 1.0], gap="large")
    with col1:
        st.subheader("Monthly backlog creation vs open balance")
        tr_as = _trend_monthly(asis_f)
        tr_tb = _trend_monthly(tobe_f)
        st.altair_chart(_line_compare(tr_as, tr_tb, "month", "open_balance", "Open balance by created month (proxy)", yfmt="currency"), use_container_width=True)

    with col2:
        st.subheader("Where to focus (filtered mix)")
        mix = (
            pd.concat([asis_f, tobe_f], ignore_index=True)
            .groupby(["scenario", "reason_category"])
            .agg(open_balance=("open_amount", lambda s: float(s[pd.concat([asis_f, tobe_f], ignore_index=True).loc[s.index, "status"].eq("Open")].sum())),
                 open_count=("status", lambda s: int((s == "Open").sum())))
            .reset_index()
        )
        # safer: compute open mix per scenario
        mix = []
        for scen, d in [("As-Is", asis_f), ("To-Be", tobe_f)]:
            od = d[d["status"].eq("Open")].groupby("reason_category").agg(open_balance=("open_amount", "sum"), open_count=("case_id", "count")).reset_index()
            od["scenario"] = scen
            mix.append(od)
        mix = pd.concat(mix, ignore_index=True)
        bar = (
            alt.Chart(mix)
            .mark_bar()
            .encode(
                y=alt.Y("reason_category:N", title=""),
                x=alt.X("open_balance:Q", title="", axis=alt.Axis(format="$,.0f")),
                color=alt.Color("scenario:N", scale=alt.Scale(domain=["As-Is", "To-Be"], range=[_scenario_color("As-Is"), _scenario_color("To-Be")])),
                tooltip=["scenario:N", "reason_category:N", alt.Tooltip("open_balance:Q", format="$,.0f"), "open_count:Q"],
            )
            .properties(height=260, title="Open balance by category")
        )
        st.altair_chart(bar, use_container_width=True)

    st.divider()
    st.subheader("Recommended operating model (to-be) — at-a-glance")
    st.markdown(
        """
- **Reason code + sub-reason taxonomy** with **mandatory root-cause tag at close**
- **Documentation quality gates** by type (pricing/shortage/promo) and a **missing-info queue**
- **SLA clocks + escalations** (30/60/90) and “no case untouched” controls
- **Priority scoring worklists** (value × age-risk × recovery likelihood × doc completeness × complexity)
- **Automation**: remittance/portal classification, auto-document collection (POD/BOL/ASN/price/promo), pricing validation, promo eligibility rules
"""
    )

with tabs[1]:
    st.subheader("Aging distribution and >90-day trend")
    col1, col2 = st.columns(2, gap="large")

    def aging_bar(df: pd.DataFrame, title: str):
        d = df[df["status"].eq("Open")].copy()
        d["aging_bucket"] = d["aging_bucket"].astype(str)
        agg = d.groupby("aging_bucket").agg(open_balance=("open_amount", "sum"), open_count=("case_id", "count")).reset_index()
        order = ["0-30", "31-60", "61-90", "91-120", "120+"]
        agg["aging_bucket"] = pd.Categorical(agg["aging_bucket"], categories=order, ordered=True)
        agg = agg.sort_values("aging_bucket")
        return (
            alt.Chart(agg)
            .mark_bar()
            .encode(
                x=alt.X("aging_bucket:N", title="Aging bucket"),
                y=alt.Y("open_balance:Q", title="Open balance", axis=alt.Axis(format="$,.0f")),
                tooltip=["aging_bucket:N", alt.Tooltip("open_balance:Q", format="$,.0f"), "open_count:Q"],
            )
            .properties(height=280, title=title)
        )

    with col1:
        st.altair_chart(aging_bar(asis_f, "As-Is: Open balance by aging bucket"), use_container_width=True)
    with col2:
        st.altair_chart(aging_bar(tobe_f, "To-Be: Open balance by aging bucket"), use_container_width=True)

    st.divider()
    st.subheader(">90 days open: month-over-month (as created cohorts)")
    def aged90_trend(df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        d["month"] = d["created_at"].dt.to_period("M").dt.to_timestamp()
        od = d[d["status"].eq("Open")]
        agg = od.groupby("month").agg(aged90_count=("age_days_as_of_end", lambda s: int((s > 90).sum())),
                                      aged90_balance=("open_amount", lambda s: float(s[(od.loc[s.index, "age_days_as_of_end"] > 90)].sum()))).reset_index()
        return agg

    a = aged90_trend(asis_f).assign(scenario="As-Is")
    b = aged90_trend(tobe_f).assign(scenario="To-Be")
    d = pd.concat([a, b], ignore_index=True)
    chart = (
        alt.Chart(d)
        .mark_line(point=True)
        .encode(
            x=alt.X("month:T", title=""),
            y=alt.Y("aged90_balance:Q", title=">90d open balance", axis=alt.Axis(format="$,.0f")),
            color=alt.Color("scenario:N", scale=alt.Scale(domain=["As-Is", "To-Be"], range=[_scenario_color("As-Is"), _scenario_color("To-Be")])),
            tooltip=["month:T", "scenario:N", alt.Tooltip("aged90_balance:Q", format="$,.0f"), "aged90_count:Q"],
        )
        .properties(height=320)
    )
    st.altair_chart(chart, use_container_width=True)

with tabs[2]:
    st.subheader("Recovery and leakage (closed cases)")
    col1, col2 = st.columns(2, gap="large")

    def recovery_by_cat(df: pd.DataFrame) -> pd.DataFrame:
        d = df[df["status"].eq("Closed")].copy()
        agg = d.groupby("reason_category").agg(
            disputed=("open_amount", "sum"),
            recovered=("recovered_amount", "sum"),
            conceded=("concession_amount", "sum"),
            closed_cases=("case_id", "count"),
        ).reset_index()
        agg["recovery_rate"] = agg["recovered"] / agg["disputed"].clip(lower=1e-9)
        agg["leakage_rate"] = agg["conceded"] / agg["disputed"].clip(lower=1e-9)
        return agg

    r_as = recovery_by_cat(asis_f)
    r_tb = recovery_by_cat(tobe_f)

    def bar_compare(metric: str, title: str, fmt: str):
        d = pd.concat([r_as.assign(scenario="As-Is"), r_tb.assign(scenario="To-Be")], ignore_index=True)
        base = alt.Chart(d).encode(
            y=alt.Y("reason_category:N", title=""),
            x=alt.X(f"{metric}:Q", title="", axis=alt.Axis(format="%" if fmt == "pct" else "$,.0f")),
            color=alt.Color("scenario:N", scale=alt.Scale(domain=["As-Is", "To-Be"], range=[_scenario_color("As-Is"), _scenario_color("To-Be")])),
            tooltip=["scenario:N", "reason_category:N", alt.Tooltip(f"{metric}:Q", format="%" if fmt == "pct" else "$,.0f"), "closed_cases:Q"],
        )
        return base.mark_bar().properties(height=280, title=title)

    with col1:
        st.altair_chart(bar_compare("recovery_rate", "Recovery rate by category", "pct"), use_container_width=True)
    with col2:
        st.altair_chart(bar_compare("leakage_rate", "Leakage rate by category", "pct"), use_container_width=True)

    st.divider()
    st.subheader("Recovery vs cycle time (closed cases)")
    def scatter(df: pd.DataFrame, scenario: str):
        d = df[df["status"].eq("Closed")].copy()
        d["recovery_pct"] = d["recovered_amount"] / d["open_amount"].clip(lower=1e-9)
        d = d.sample(min(1200, len(d)), random_state=42) if len(d) > 0 else d
        return (
            alt.Chart(d.assign(scenario=scenario))
            .mark_circle(opacity=0.45)
            .encode(
                x=alt.X("cycle_time_days:Q", title="Cycle time (days)"),
                y=alt.Y("recovery_pct:Q", title="Recovery %", axis=alt.Axis(format="%")),
                color=alt.Color("reason_category:N"),
                tooltip=["case_id:N", "reason_category:N", alt.Tooltip("open_amount:Q", format="$,.0f"), alt.Tooltip("recovery_pct:Q", format="%"), "cycle_time_days:Q"],
            )
            .properties(height=320)
        )

    sc = alt.layer(scatter(asis_f, "As-Is"), scatter(tobe_f, "To-Be")).resolve_scale(color="independent")
    st.altair_chart(sc, use_container_width=True)

with tabs[3]:
    st.subheader("Categories, sub-reasons, and root causes")
    col1, col2 = st.columns(2, gap="large")

    def top_subreasons(df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        od = d[d["status"].eq("Open")]
        agg = od.groupby(["reason_category", "sub_reason"]).agg(open_balance=("open_amount", "sum"), open_count=("case_id", "count")).reset_index()
        agg = agg.sort_values("open_balance", ascending=False).head(12)
        return agg

    with col1:
        st.markdown("**Top open sub-reasons (As-Is)**")
        t = top_subreasons(asis_f)
        ch = (
            alt.Chart(t)
            .mark_bar()
            .encode(
                y=alt.Y("sub_reason:N", sort="-x", title=""),
                x=alt.X("open_balance:Q", title="Open balance", axis=alt.Axis(format="$,.0f")),
                color=alt.Color("reason_category:N"),
                tooltip=["reason_category:N", "sub_reason:N", alt.Tooltip("open_balance:Q", format="$,.0f"), "open_count:Q"],
            )
            .properties(height=320)
        )
        st.altair_chart(ch, use_container_width=True)

    with col2:
        st.markdown("**Root cause tagging discipline (Closed)**")
        def root_tag(df: pd.DataFrame) -> pd.DataFrame:
            d = df[df["status"].eq("Closed")].copy()
            out = d.groupby("root_cause_tagged").agg(cases=("case_id", "count"), disputed=("open_amount", "sum")).reset_index()
            out["root_cause_tagged"] = out["root_cause_tagged"].map({True: "Tagged", False: "Uncategorized"})
            return out
        a = root_tag(asis_f).assign(scenario="As-Is")
        b = root_tag(tobe_f).assign(scenario="To-Be")
        d = pd.concat([a, b], ignore_index=True)
        ch2 = (
            alt.Chart(d)
            .mark_bar()
            .encode(
                x=alt.X("scenario:N", title=""),
                y=alt.Y("cases:Q", title="Closed cases"),
                color=alt.Color("root_cause_tagged:N"),
                tooltip=["scenario:N", "root_cause_tagged:N", "cases:Q", alt.Tooltip("disputed:Q", format="$,.0f")],
            )
            .properties(height=320, title="Tagged vs Uncategorized (closed)")
        )
        st.altair_chart(ch2, use_container_width=True)

    st.divider()
    st.subheader("Root causes driving concessions/write-offs (As-Is, closed)")
    d = asis_f[asis_f["status"].eq("Closed")].copy()
    if len(d) == 0:
        st.info("No closed cases in current filter selection.")
    else:
        agg = d.groupby(["reason_category", "root_cause"]).agg(
            conceded=("concession_amount", "sum"),
            disputed=("open_amount", "sum"),
            cases=("case_id", "count"),
        ).reset_index()
        agg["leakage_rate"] = agg["conceded"] / agg["disputed"].clip(lower=1e-9)
        agg = agg.sort_values("conceded", ascending=False).head(15)
        ch3 = (
            alt.Chart(agg)
            .mark_bar()
            .encode(
                y=alt.Y("root_cause:N", sort="-x", title=""),
                x=alt.X("conceded:Q", title="Concession / leakage ($)", axis=alt.Axis(format="$,.0f")),
                color=alt.Color("reason_category:N"),
                tooltip=["reason_category:N", "root_cause:N", alt.Tooltip("conceded:Q", format="$,.0f"), alt.Tooltip("leakage_rate:Q", format="%"), "cases:Q"],
            )
            .properties(height=360)
        )
        st.altair_chart(ch3, use_container_width=True)

with tabs[4]:
    st.subheader("Analyst productivity and bottlenecks")
    col1, col2 = st.columns(2, gap="large")

    def analyst_table(df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        d["resolved"] = d["status"].eq("Closed").astype(int)
        agg = d.groupby("assigned_analyst_id").agg(
            open_cases=("status", lambda s: int((s == "Open").sum())),
            open_balance=("open_amount", lambda s: float(s[d.loc[s.index, "status"].eq("Open")].sum())),
            closed_cases=("resolved", "sum"),
            avg_cycle=("cycle_time_days", "mean"),
            avg_handoffs=("handoff_count", "mean"),
            sla_breach=("sla_resolution_breach", "mean"),
        ).reset_index()
        agg = agg.merge(dim_analysts[["analyst_id", "analyst_name", "team"]], left_on="assigned_analyst_id", right_on="analyst_id", how="left").drop(columns=["analyst_id"])
        agg = agg.sort_values(["open_balance", "open_cases"], ascending=False)
        return agg

    with col1:
        st.markdown("**As-Is analyst queue health (ranked by open balance)**")
        a = analyst_table(asis_f).head(20)
        st.dataframe(
            a.assign(
                open_balance=a["open_balance"].map(_fmt_currency),
                avg_cycle=a["avg_cycle"].round(1),
                avg_handoffs=a["avg_handoffs"].round(2),
                sla_breach=a["sla_breach"].map(_fmt_pct),
            ),
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.markdown("**To-Be analyst queue health (ranked by open balance)**")
        b = analyst_table(tobe_f).head(20)
        st.dataframe(
            b.assign(
                open_balance=b["open_balance"].map(_fmt_currency),
                avg_cycle=b["avg_cycle"].round(1),
                avg_handoffs=b["avg_handoffs"].round(2),
                sla_breach=b["sla_breach"].map(_fmt_pct),
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    st.subheader("Month-end pressure indicator (work arriving in month-end window)")
    def month_end_mix(df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        d["month"] = d["created_at"].dt.to_period("M").dt.to_timestamp()
        agg = d.groupby(["month", "month_end_window"]).agg(cases=("case_id", "count")).reset_index()
        agg["month_end_window"] = agg["month_end_window"].map({True: "Month-end window", False: "Other days"})
        return agg

    a = month_end_mix(asis_f).assign(scenario="As-Is")
    b = month_end_mix(tobe_f).assign(scenario="To-Be")
    d = pd.concat([a, b], ignore_index=True)
    ch = (
        alt.Chart(d)
        .mark_area(opacity=0.7)
        .encode(
            x=alt.X("month:T", title=""),
            y=alt.Y("cases:Q", stack="normalize", title="Share of created cases"),
            color=alt.Color("month_end_window:N"),
            facet=alt.Facet("scenario:N", columns=2, title=""),
            tooltip=["month:T", "scenario:N", "month_end_window:N", "cases:Q"],
        )
        .properties(height=260, title="Created cases during month-end window (proxy for overtime pressure)")
    )
    st.altair_chart(ch, use_container_width=True)

with tabs[5]:
    st.subheader("Process Map — Happy vs Unhappy paths (As-Is vs To-Be)")
    st.caption("Process map built from synthetic event logs. Thickness indicates frequency. Happy path = closed <=60d, <=2 handoffs, no resolution SLA breach.")

    def build_process_graph(ev: pd.DataFrame, scenario: str, path_type: str) -> Tuple[nx.DiGraph, pd.DataFrame]:
        e = ev[(ev["scenario"].eq(scenario)) & (ev["path_type"].eq(path_type))].copy()
        e = e.sort_values(["case_id", "event_time"])
        # transitions
        e["next_event"] = e.groupby("case_id")["event_name"].shift(-1)
        trans = e.dropna(subset=["next_event"]).groupby(["event_name", "next_event"]).size().reset_index(name="count")
        G = nx.DiGraph()
        for _, r in trans.iterrows():
            G.add_edge(r["event_name"], r["next_event"], weight=int(r["count"]))
        return G, trans

    def draw_sankey(trans: pd.DataFrame, title: str):
        if trans.empty:
            st.info("No events for current filter selection.")
            return
        # convert to sankey-style with altair using lookup indices
        nodes = pd.Index(pd.unique(trans[["event_name", "next_event"]].values.ravel("K"))).tolist()
        node_map = {n: i for i, n in enumerate(nodes)}
        d = trans.copy()
        d["source"] = d["event_name"].map(node_map)
        d["target"] = d["next_event"].map(node_map)

        # basic sankey using layered rules
        # create x positions by event order heuristic
        order = {
            "Deduction Created": 0,
            "Assigned": 1,
            "First Touch": 2,
            "Request Docs": 3,
            "Docs Received": 4,
            "Cross-Functional Handoff": 5,
            "Resolved/Closed": 6,
            "Still Open (As-Of End)": 6,
        }
        ndf = pd.DataFrame({"node": nodes})
        ndf["stage"] = ndf["node"].map(order).fillna(3).astype(int)

        # aggregate node sizes
        node_sizes = pd.concat([d[["event_name", "count"]].rename(columns={"event_name": "node"}),
                                d[["next_event", "count"]].rename(columns={"next_event": "node"})]).groupby("node")["count"].sum().reset_index()
        ndf = ndf.merge(node_sizes, on="node", how="left").fillna({"count": 0})

        # compute y positions within stage
        ndf = ndf.sort_values(["stage", "count"], ascending=[True, False])
        ndf["y"] = ndf.groupby("stage").cumcount()
        ndf["y"] = ndf["y"] / (ndf.groupby("stage")["y"].transform("max") + 1).replace(0, 1)

        # join source/target coordinates
        d = d.merge(ndf[["node", "stage", "y"]], left_on="event_name", right_on="node", how="left").rename(columns={"stage": "s_stage", "y": "s_y"})
        d = d.merge(ndf[["node", "stage", "y"]], left_on="next_event", right_on="node", how="left").rename(columns={"stage": "t_stage", "y": "t_y"})

        d["x1"] = d["s_stage"]
        d["x2"] = d["t_stage"]
        d["y1"] = d["s_y"]
        d["y2"] = d["t_y"]
        d["w"] = d["count"] / d["count"].max()

        lines = (
            alt.Chart(d)
            .mark_rule(opacity=0.55)
            .encode(
                x=alt.X("x1:Q", axis=None),
                x2="x2:Q",
                y=alt.Y("y1:Q", axis=None),
                y2="y2:Q",
                size=alt.Size("count:Q", legend=None),
                tooltip=["event_name:N", "next_event:N", "count:Q"],
            )
        )
        nodes_chart = (
            alt.Chart(ndf)
            .mark_circle(size=260, color="#4c4c4c")
            .encode(
                x=alt.X("stage:Q", axis=None),
                y=alt.Y("y:Q", axis=None),
                tooltip=["node:N", "count:Q"],
            )
        )
        labels = (
            alt.Chart(ndf)
            .mark_text(align="left", dx=10, fontSize=12)
            .encode(
                x=alt.X("stage:Q", axis=None),
                y=alt.Y("y:Q", axis=None),
                text="node:N",
            )
        )
        st.altair_chart((lines + nodes_chart + labels).properties(height=320, title=title), use_container_width=True)

    # filter event log to match sidebar filters (customer/category/analyst + created range) using case join
    # We'll use as-is cases for joining filters; scenario-specific selection happens later.
    case_filter = pd.concat([asis_f[["case_id"]].assign(_=1), tobe_f[["case_id"]].assign(_=1)]).drop_duplicates("case_id")
    evf = event_log.merge(case_filter[["case_id"]], on="case_id", how="inner")

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("**As-Is**")
        _, t_h = build_process_graph(evf, "As-Is", "Happy Path")
        _, t_u = build_process_graph(evf, "As-Is", "Unhappy Path")
        draw_sankey(t_h, "As-Is — Happy Path")
        draw_sankey(t_u, "As-Is — Unhappy Path")

    with c2:
        st.markdown("**To-Be**")
        _, t_h2 = build_process_graph(evf, "To-Be", "Happy Path")
        _, t_u2 = build_process_graph(evf, "To-Be", "Unhappy Path")
        draw_sankey(t_h2, "To-Be — Happy Path")
        draw_sankey(t_u2, "To-Be — Unhappy Path")

with tabs[6]:
    st.subheader("Prioritization Worklist (recommended scoring)")
    st.caption("Worklist sorted by recommended priority score (value × age-risk × category risk × missing docs × handoffs). Use this to keep high-$/at-risk items from stalling.")

    scen = st.radio("Scenario for worklist", options=["As-Is", "To-Be"], horizontal=True, index=0)
    dfw = asis_f.copy() if scen == "As-Is" else tobe_f.copy()
    dfw = dfw[dfw["status"].eq("Open")].copy()

    col1, col2, col3 = st.columns([1.1, 1.0, 1.0])
    with col1:
        min_amt = st.number_input("Min open amount ($)", min_value=0, value=0, step=500)
    with col2:
        min_score = st.slider("Min priority score", min_value=0.0, max_value=1.0, value=0.0, step=0.05)
    with col3:
        topn = st.slider("Show top N", min_value=10, max_value=200, value=50, step=10)

    dfw = dfw[(dfw["open_amount"] >= min_amt) & (dfw["priority_score_recommended"] >= min_score)]
    dfw = dfw.sort_values(["priority_score_recommended", "open_amount", "age_days_as_of_end"], ascending=False).head(int(topn))

    show = dfw.merge(dim_customers[["customer_id", "customer_name", "tier"]], on="customer_id", how="left").merge(
        dim_analysts[["analyst_id", "analyst_name"]], left_on="assigned_analyst_id", right_on="analyst_id", how="left"
    )

    show = show[
        [
            "case_id",
            "customer_id",
            "customer_name",
            "tier",
            "reason_category",
            "sub_reason",
            "open_amount",
            "age_days_as_of_end",
            "aging_bucket",
            "docs_complete_at_intake",
            "handoff_count",
            "sla_resolution_breach",
            "assigned_analyst_id",
            "analyst_name",
            "priority_score_recommended",
        ]
    ]

    show = show.rename(columns={"docs_complete_at_intake": "docs_complete", "sla_resolution_breach": "sla_breach", "priority_score_recommended": "priority_score"})
    show["open_amount"] = show["open_amount"].map(_fmt_currency)
    show["priority_score"] = show["priority_score"].map(lambda x: f"{x:.3f}")
    st.dataframe(show, use_container_width=True, hide_index=True)

with tabs[7]:
    st.subheader("Forecasted financial impact of improvements")
    st.caption("Scenario-based forecast using: reduced open backlog, improved recovery, and faster cycle times (synthetic).")

    # Build recovery-by-aging curve from as-is closed cases
    closed_as = asis_f[asis_f["status"].eq("Closed")].copy()
    if len(closed_as) < 50:
        st.info("Not enough closed cases in current filter selection to build a stable forecast curve. Widen filters.")
    else:
        closed_as["age_at_close"] = (closed_as["closed_at"] - closed_as["created_at"]).dt.days
        closed_as["recovery_pct"] = closed_as["recovered_amount"] / closed_as["open_amount"].clip(lower=1e-9)
        closed_as["age_bucket_close"] = pd.cut(closed_as["age_at_close"], bins=[-1, 15, 30, 60, 90, 120, 10_000],
                                              labels=["<=15", "16-30", "31-60", "61-90", "91-120", "120+"])
        curve = closed_as.groupby("age_bucket_close").agg(recovery_pct=("recovery_pct", "mean"), n=("case_id", "count")).reset_index()
        curve["recovery_pct"] = curve["recovery_pct"].clip(0, 1)

        st.markdown("**Historical recovery curve (As-Is, by age at close)**")
        ch = (
            alt.Chart(curve)
            .mark_bar()
            .encode(
                x=alt.X("age_bucket_close:N", title="Age at close"),
                y=alt.Y("recovery_pct:Q", title="Avg recovery %", axis=alt.Axis(format="%")),
                tooltip=["age_bucket_close:N", alt.Tooltip("recovery_pct:Q", format="%"), "n:Q"],
            )
            .properties(height=260)
        )
        st.altair_chart(ch, use_container_width=True)

        st.divider()
        st.markdown("**Impact scenarios (editable assumptions)**")
        c1, c2, c3 = st.columns(3)
        with c1:
            pct_reduce_90 = st.slider("Reduce >90d open balance (%)", 0, 70, 25, 5)
        with c2:
            pct_improve_recovery = st.slider("Improve overall recovery rate (pp)", 0, 20, 6, 1)
        with c3:
            pct_reduce_cycle = st.slider("Reduce avg cycle time (%)", 0, 60, 20, 5)

        # Baselines
        k_as = _kpis(asis_f)
        open_bal = k_as["open_balance"]
        aged90_bal = k_as["aged90_balance"]
        closed_bal = float(asis_f[asis_f["status"].eq("Closed")]["open_amount"].sum())
        base_recovery = k_as["recovery_pct"]

        # Annualized proxy from created volume in last 12 months of filtered data
        last12_start = asis_f["created_at"].max() - pd.Timedelta(days=365)
        created_12m = asis_f[asis_f["created_at"] >= last12_start]["open_amount"].sum()
        annual_disputed_proxy = float(created_12m)

        improved_recovery = min(1.0, base_recovery + pct_improve_recovery / 100.0)
        recovery_uplift_cash = annual_disputed_proxy * (improved_recovery - base_recovery)

        reduced_aged90_cash_release = aged90_bal * (pct_reduce_90 / 100.0)

        # cycle-time effect: earlier cash realization proxy using a discount factor
        avg_cycle = k_as["avg_cycle_days"]
        new_cycle = max(1.0, avg_cycle * (1 - pct_reduce_cycle / 100.0))
        # Present value proxy: assume 10% annual cost of capital
        r = 0.10
        pv_factor = lambda days: 1 / (1 + r) ** (days / 365.0)
        pv_gain = annual_disputed_proxy * base_recovery * (pv_factor(new_cycle) - pv_factor(avg_cycle))

        st.divider()
        st.subheader("Estimated impact (annualized proxies)")
        m1, m2, m3 = st.columns(3)
        m1.metric("Cash recovery uplift (annual proxy)", _fmt_currency(recovery_uplift_cash))
        m2.metric("Cash release from reducing >90d backlog", _fmt_currency(reduced_aged90_cash_release))
        m3.metric("Working capital PV gain from faster cycle time", _fmt_currency(pv_gain))

        st.caption("These are directional estimates to support prioritization; calibrate with your actual claim windows, customer programs, and finance policy.")

with tabs[8]:
    st.subheader("Data Dictionary (synthetic model)")
    st.markdown("**Core fact table fields**")
    dd = pd.DataFrame(
        [
            ("case_id", "Unique deduction case identifier"),
            ("customer_id", "Retail account identifier"),
            ("created_at", "Deduction creation date (typically at cash application)"),
            ("invoice_date/due_date/payment_date", "Invoice and payment context"),
            ("source_channel", "How the claim arrived (EDI/portal/email/manual)"),
            ("reason_category/sub_reason", "Standard taxonomy used for routing and analytics"),
            ("open_amount", "Deduction amount (USD)"),
            ("warehouse_id/carrier_id", "Shortage context (if applicable)"),
            ("promo_id", "Promotion reference (if applicable)"),
            ("assigned_analyst_id", "Current owner"),
            ("assigned_at/first_touch_at", "Operational timestamps for SLA tracking"),
            ("status/closed_at/close_type", "Case outcome and closure metadata"),
            ("is_valid_claim", "Synthetic validity label to drive recovery behavior"),
            ("docs_complete_at_intake", "Whether required docs were present at intake"),
            ("handoff_count/touch_count", "Operational friction measures"),
            ("cycle_time_days", "Created-to-close duration (or synthetic proxy)"),
            ("root_cause/root_cause_tagged", "Root-cause taxonomy and tagging discipline"),
            ("sla_*_breach", "SLA breach flags"),
            ("priority_score_recommended", "Worklist score to prioritize cases"),
            ("age_days_as_of_end/aging_bucket", "Backlog aging as of dataset end date"),
            ("recovered_amount/concession_amount", "Closed-case financial outcomes"),
        ],
        columns=["Field", "Meaning"],
    )
    st.dataframe(dd, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("**Reason taxonomy (examples)**")
    st.dataframe(tax, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("**Documentation requirements (minimum checklists)**")
    st.dataframe(docs, use_container_width=True, hide_index=True)