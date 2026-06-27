"""Streamlit dashboard for PulseGuard SLA monitoring."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

from pulseguard.db.connection import get_session
from pulseguard.sla.config import SLA_CONFIG

st.set_page_config(page_title="PulseGuard", page_icon="", layout="wide")

DATASETS = list(SLA_CONFIG.keys())
SLA_TYPES = ["freshness", "completeness", "schema_stability"]


def _fetch_current_status() -> pd.DataFrame:
    with get_session() as session:
        rows = session.execute(
            text("""
                SELECT DISTINCT ON (dataset, sla_type)
                    dataset, sla_type, threshold, observed_value, passed, evaluated_at
                FROM sla_evaluations
                ORDER BY dataset, sla_type, evaluated_at DESC
            """)
        ).mappings().all()
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _fetch_history(days: int = 7) -> pd.DataFrame:
    with get_session() as session:
        rows = session.execute(
            text("""
                SELECT dataset, sla_type, passed, evaluated_at
                FROM sla_evaluations
                WHERE evaluated_at >= NOW() - INTERVAL '1 day' * :days
                ORDER BY evaluated_at
            """),
            {"days": days},
        ).mappings().all()
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _fetch_incidents(limit: int = 20) -> pd.DataFrame:
    with get_session() as session:
        rows = session.execute(
            text("""
                SELECT i.id, i.dataset, i.category, i.summary, i.suggested_action,
                       i.confidence, i.created_at, e.sla_type, e.observed_value, e.threshold
                FROM incidents i
                JOIN sla_evaluations e ON e.id = i.breach_evaluation_id
                ORDER BY i.created_at DESC
                LIMIT :limit
            """),
            {"limit": limit},
        ).mappings().all()
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _status_color(passed: bool) -> str:
    return "" if passed else ""


def _overall_status(df: pd.DataFrame, dataset: str) -> str:
    subset = df[df["dataset"] == dataset] if not df.empty else pd.DataFrame()
    if subset.empty:
        return ""
    if subset["passed"].all():
        return ""
    if subset["passed"].any():
        return ""
    return ""


st.title(" PulseGuard - Self-Healing Data SLA Monitor")
st.caption("Real-time SLA observability across transit, weather, and city events pipelines")

if st.button("Refresh"):
    st.rerun()

status_df = _fetch_current_status()

st.header("Current SLA Status")
cols = st.columns(len(DATASETS))
for i, dataset in enumerate(DATASETS):
    with cols[i]:
        overall = _overall_status(status_df, dataset)
        st.metric(label=dataset.title(), value=overall)
        if not status_df.empty:
            ds_rows = status_df[status_df["dataset"] == dataset]
            for _, row in ds_rows.iterrows():
                icon = _status_color(row["passed"])
                st.write(
                    f"{icon} **{row['sla_type']}**: "
                    f"{row['observed_value']:.1f} / {row['threshold']:.1f}"
                )
        else:
            st.info("Awaiting first SLA evaluation…")

st.header("7-Day Compliance History")
history_df = _fetch_history(days=7)
if not history_df.empty:
    history_df["evaluated_at"] = pd.to_datetime(history_df["evaluated_at"])
    history_df["compliance"] = history_df["passed"].astype(int)
    daily = (
        history_df.groupby([pd.Grouper(key="evaluated_at", freq="D"), "dataset"])["compliance"]
        .mean()
        .reset_index()
    )
    daily["compliance_pct"] = daily["compliance"] * 100
    fig = px.line(
        daily,
        x="evaluated_at",
        y="compliance_pct",
        color="dataset",
        markers=True,
        title="Daily SLA Compliance (%)",
        labels={"evaluated_at": "Date", "compliance_pct": "Compliance %"},
    )
    fig.update_layout(yaxis_range=[0, 105])
    st.plotly_chart(fig, width="stretch")

    for sla_type in SLA_TYPES:
        subset = history_df[history_df["sla_type"] == sla_type] if "sla_type" in history_df.columns else history_df
        if subset.empty:
            continue
        pass_rate = subset.groupby("dataset")["passed"].mean().reset_index()
        pass_rate["pass_rate_pct"] = pass_rate["passed"] * 100
        fig2 = px.bar(
            pass_rate,
            x="dataset",
            y="pass_rate_pct",
            title=f"{sla_type.replace('_', ' ').title()} Pass Rate (7 days)",
            labels={"pass_rate_pct": "Pass Rate %"},
        )
        st.plotly_chart(fig2, width="stretch")
else:
    st.info("No SLA history yet. Evaluations run every 5 minutes.")

st.header("Incident Feed - Automated Triage Reports")
incidents_df = _fetch_incidents()
if not incidents_df.empty:
    for _, inc in incidents_df.iterrows():
        with st.expander(
            f"{inc['category']} - {inc['dataset']} ({inc['created_at']})",
            expanded=False,
        ):
            st.markdown(f"**Summary:** {inc['summary']}")
            st.markdown(f"**Suggested Action:** {inc['suggested_action']}")
            st.markdown(f"**Confidence:** {inc['confidence']:.0%}" if inc["confidence"] else "")
            st.markdown(
                f"**Breach:** {inc['sla_type']} - observed {inc['observed_value']:.1f}, "
                f"threshold {inc['threshold']:.1f}"
            )
else:
    st.info("No incidents yet. Triage runs automatically when SLA breaches are detected.")

with st.sidebar:
    st.header("Thresholds")
    for dataset, cfg in SLA_CONFIG.items():
        st.subheader(dataset.title())
        st.write(f"Freshness: {cfg.freshness_minutes:.0f} min")
        st.write(f"Completeness: {cfg.completeness_pct:.0f}%")
        st.write(f"Schema: v{cfg.schema_version}")
    st.divider()
    st.caption(f"Last refresh: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
