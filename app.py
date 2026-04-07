"""Property Finder MVP — Streamlit dashboard."""

import streamlit as st
import pandas as pd

from sources import fetch_reeds_rains
from scorer import rank_all


@st.cache_data(ttl=3600)
def load_listings():
    return fetch_reeds_rains()

st.set_page_config(page_title="Property Finder", page_icon="🏠", layout="wide")
st.title("Property Finder — Lambeth")
st.caption("Find undervalued properties with renovation potential")

# Sidebar filters
with st.sidebar:
    st.header("Filters")
    max_price = st.slider("Max price (£)", 200_000, 2_000_000, 2_000_000, step=25_000)
    min_beds = st.selectbox("Min bedrooms", [0, 1, 2, 3, 4], index=0)
    epc_filter = st.multiselect("EPC rating", ["A", "B", "C", "D", "E", "F", "G"], default=["A", "B", "C", "D", "E", "F", "G"])
    search = st.button("Search", type="primary", use_container_width=True)
    if st.button("Clear cache", use_container_width=True):
        load_listings.clear()
        st.rerun()

if search:
    with st.spinner("Loading listings..."):
        st.session_state["listings"] = load_listings()

if "listings" not in st.session_state:
    st.info("Set your filters and click Search to find properties.")
    st.stop()

listings = st.session_state["listings"].copy()

if True:

    if listings.empty:
        st.warning("No listings found.")
        st.stop()

    # Apply filters
    if max_price < 2_000_000:
        listings = listings[listings["price"].fillna(0) <= max_price]
    if min_beds > 0:
        listings = listings[listings["beds"].fillna(0) >= min_beds]
    if epc_filter and len(epc_filter) < 7:
        listings = listings[listings["epc_rating"].isin(epc_filter)]

    if listings.empty:
        st.warning("No listings match your filters.")
        st.stop()

    with st.spinner("Scoring properties..."):
        ranked = rank_all(listings)

    st.subheader(f"{len(ranked)} properties found")

    # Score colour helper
    def score_colour(score):
        if score >= 60:
            return "🟢"
        if score >= 35:
            return "🟡"
        return "🔴"

    # Results table
    display_df = ranked[[
        "score_total", "price", "address", "postcode", "beds",
        "epc_rating", "tenure", "score_price", "score_epc", "score_keywords",
    ]].copy()

    display_df.insert(0, "", display_df["score_total"].apply(score_colour))
    display_df = display_df.rename(columns={
        "score_total": "Score",
        "price": "Price",
        "address": "Address",
        "postcode": "Postcode",
        "beds": "Beds",
        "epc_rating": "EPC",
        "tenure": "Tenure",
        "score_price": "Price Score",
        "score_epc": "EPC Score",
        "score_keywords": "Keyword Score",
    })
    display_df["Price"] = display_df["Price"].apply(lambda x: f"£{x:,.0f}" if pd.notna(x) else "")

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Expandable detail cards
    st.subheader("Details")
    for _, row in ranked.iterrows():
        with st.expander(f"{'🟢' if row['score_total'] >= 60 else '🟡' if row['score_total'] >= 35 else '🔴'} {row['address']}, {row['postcode']} — £{row['price']:,.0f} (Score: {row['score_total']})"):
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Price", f"£{row['price']:,.0f}")
                st.metric("Beds", row["beds"] or "?")
                st.metric("EPC", row["epc_rating"] or "?")
            with col2:
                st.metric("Tenure", row["tenure"] or "?")
                if row.get("lease_years"):
                    st.metric("Lease years", row["lease_years"])
                if row.get("council_tax"):
                    st.metric("Council tax", row["council_tax"])
            with col3:
                st.metric("Price score", f"{row['score_price']}/33")
                st.metric("EPC score", f"{row['score_epc']}/33")
                st.metric("Keyword score", f"{row['score_keywords']}/34")

            if row.get("rationale"):
                st.markdown("---")
                st.markdown("**Rationale**")
                st.markdown(row["rationale"])
                st.markdown("---")

            if row.get("service_charge"):
                st.write(f"**Service charge:** £{row['service_charge']:,.0f}/yr")
            if row.get("ground_rent"):
                st.write(f"**Ground rent:** £{row['ground_rent']:,.0f}/yr")

            desc = row.get("description", "")
            if desc:
                st.write(f"**Description:** {desc}")

            st.link_button("View on Reeds Rains", row["url"])

    # Map
    if ranked["lat"].notna().any():
        st.subheader("Map")
        map_data = ranked[ranked["lat"].notna()][["lat", "lng"]].rename(
            columns={"lat": "latitude", "lng": "longitude"}
        )
        st.map(map_data)

    # CSV download
    csv = ranked.to_csv(index=False)
    st.download_button("Download CSV", csv, "property_results.csv", "text/csv")
