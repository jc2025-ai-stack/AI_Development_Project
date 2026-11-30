"""
Streamlit dashboard starter — Place Laurier due diligence (stretch goal).

Run locally:   streamlit run app/dashboard.py
Reads the raw tables through src.data_access (Neon if DATABASE_URL is set, else CSV),
applies the minimum cleaning, and shows five board-level views. Extend it with your own.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data_access import load_tables  # noqa: E402

st.set_page_config(page_title="Place Laurier — due diligence", layout="wide")


@st.cache_data(show_spinner="Loading tables…")
def build_facts() -> pd.DataFrame:
    T = load_tables()
    o = T["orders"].drop_duplicates(); it = T["order_items"].drop_duplicates(); c = T["customers"]; p = T["products"]; r = T["reviews"].drop_duplicates()
    it = it[(it["quantity"] > 0)].copy(); it["freight_value"] = it["freight_value"].abs()
    it = it.merge(p[["product_id", "list_price"]], on="product_id", how="left")
    it.loc[it["unit_price"] >= 99999, "unit_price"] = it["list_price"]
    it["line"] = it["unit_price"] * it["quantity"]
    agg = it.groupby("order_id").agg(items_value=("line", "sum"), freight=("freight_value", "sum"))
    agg["order_value"] = agg["items_value"] + agg["freight"]
    rev = r.sort_values("review_ts").groupby("order_id")["review_score"].last()
    F = o.merge(c[["customer_id", "region"]], on="customer_id").merge(agg, on="order_id", how="left").merge(rev, on="order_id", how="left")
    bad = F["delivered_ts"].notna() & F["shipped_ts"].notna() & (F["delivered_ts"] < F["shipped_ts"]); F.loc[bad, "delivered_ts"] = pd.NaT
    F["is_sale"] = ~F["order_status"].isin(["canceled", "unavailable"])
    F["month"] = F["order_purchase_ts"].dt.to_period("M").dt.to_timestamp()
    F["delivery_days"] = (F["delivered_ts"] - F["order_purchase_ts"]).dt.total_seconds() / 86400
    F["is_late"] = F["delivered_ts"].dt.normalize() > F["estimated_delivery_date"]
    return F


F = build_facts()
S = F[F["is_sale"] & F["order_value"].notna()]
D = F[F["delivered_ts"].notna()]

st.title("Place Laurier — due-diligence dashboard")
st.caption("Marché Nordique Capital · investment committee view · data 2024-01 → 2025-12 · GMV excludes cancelled orders")

regions = st.sidebar.multiselect("Regions", sorted(F["region"].dropna().unique()), default=None)
if regions:
    S = S[S["region"].isin(regions)]; D = D[D["region"].isin(regions)]

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("GMV", f"{S['order_value'].sum()/1e6:,.2f} M$")
k2.metric("Orders", f"{len(S):,}")
k3.metric("AOV", f"{S['order_value'].mean():,.0f} $")
k4.metric("On-time rate", f"{100*(1-D['is_late'].mean()):.1f} %")
k5.metric("Mean review", f"{D['review_score'].mean():.2f} ★")

c1, c2 = st.columns(2)
with c1:
    st.subheader("Monthly GMV")
    st.bar_chart(S.groupby("month")["order_value"].sum())
with c2:
    st.subheader("Late-delivery rate by region")
    st.bar_chart(D.groupby("region")["is_late"].mean().sort_values())

c3, c4 = st.columns(2)
with c3:
    st.subheader("Review score: on time vs late")
    st.bar_chart(pd.crosstab(D["review_score"], D["is_late"], normalize="columns").rename(columns={False: "on time", True: "late"}))
with c4:
    st.subheader("Delivery days by fulfilment, within region (Simpson's paradox)")
    st.dataframe(D.groupby(["region", "fulfillment"])["delivery_days"].mean().unstack().round(2))

st.subheader("Repeat customers")
cnt = S.groupby("customer_id").size()
st.write(f"Repeat buyers: **{100*(cnt>1).mean():.1f} %** of customers; they generate **{100*S[S['customer_id'].isin(cnt[cnt>1].index)]['order_value'].sum()/S['order_value'].sum():.1f} %** of GMV.")
