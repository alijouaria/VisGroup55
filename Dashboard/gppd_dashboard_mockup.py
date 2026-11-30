"""Static-first dashboard prototype for the Global Power Plant Database.

Run with: streamlit run gppd_dashboard_mockup.py
The filters work for the plant-level map and scatterplot. The country summary
charts remain global so the user can compare countries side by side.
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# Change this path if the CSV is stored somewhere else.
CSV_PATH = Path(
    "C:\Users\alijo\Downloads\JBI100 Data (2026-2027)\Global Power Plant Database\global_power_plant_database.csv"
)

COLORS = {
    "Renewable": "#168C83",
    "Non-renewable": "#D97745",
    "Other / unclear": "#929AA5",
    "Unknown": "#C7CDD4",
}
RENEWABLE = {"Hydro", "Solar", "Wind", "Geothermal", "Biomass", "Wave and Tidal"}
NON_RENEWABLE = {"Coal", "Gas", "Oil", "Nuclear", "Petcoke"}


st.set_page_config(page_title="Global Power Plant Explorer", layout="wide")
st.title("Global Power Plant Explorer")
st.caption(
    "Explore plant locations, capacity, fuel types and available 2017 generation. "
    "Generation uses reported values first, with estimates as fallback."
)

if not CSV_PATH.exists():
    st.error(f"CSV not found: {CSV_PATH}\nEdit CSV_PATH near the top of this file.")
    st.stop()

df = pd.read_csv(CSV_PATH)
required = {
    "name", "country", "capacity_mw", "latitude", "longitude",
    "primary_fuel", "generation_gwh_2017", "estimated_generation_gwh_2017",
}
missing = required.difference(df.columns)
if missing:
    st.error("The CSV is missing required columns: " + ", ".join(sorted(missing)))
    st.stop()

# Use reported generation when available; otherwise use the estimate.
reported = pd.to_numeric(df["generation_gwh_2017"], errors="coerce")
estimated = pd.to_numeric(df["estimated_generation_gwh_2017"], errors="coerce")
reported = reported.where(reported >= 0)
estimated = estimated.where(estimated >= 0)
df["generation_used_gwh_2017"] = reported.combine_first(estimated)
df["generation_type_2017"] = "Missing"
df.loc[reported.notna(), "generation_type_2017"] = "Reported"
df.loc[reported.isna() & estimated.notna(), "generation_type_2017"] = "Estimated"

# Group primary fuels for the map and plant-level scatterplot.
fuel = df["primary_fuel"].astype("string").str.strip()
df["fuel_group"] = "Other / unclear"
df.loc[fuel.isin(RENEWABLE), "fuel_group"] = "Renewable"
df.loc[fuel.isin(NON_RENEWABLE), "fuel_group"] = "Non-renewable"
df.loc[fuel.isna(), "fuel_group"] = "Unknown"

df["capacity_mw"] = pd.to_numeric(df["capacity_mw"], errors="coerce")
country_col = "country_long" if "country_long" in df.columns else "country"
df["country_label"] = df[country_col].fillna(df["country"].astype(str))

# Approximate age at the year capacity data was recorded, when those fields exist.
if "estimated_plant_age_years" in df.columns:
    df["age_for_chart"] = pd.to_numeric(df["estimated_plant_age_years"], errors="coerce")
elif {"commissioning_year", "year_of_capacity_data"}.issubset(df.columns):
    commissioned = pd.to_numeric(df["commissioning_year"], errors="coerce")
    capacity_year = pd.to_numeric(df["year_of_capacity_data"], errors="coerce")
    df["age_for_chart"] = (capacity_year - commissioned).where(capacity_year >= commissioned)
else:
    df["age_for_chart"] = pd.NA

# Capacity factor: GWh -> MWh, then compare with MW x 8,760 hours.
hours_in_2017 = 8760
df["capacity_factor_2017_pct"] = (
    100 * df["generation_used_gwh_2017"] * 1000
    / (df["capacity_mw"] * hours_in_2017)
).where(df["capacity_mw"] > 0)

# Country generation mix. The primary fuel is used as the plant's fuel category.
with_generation = df.dropna(subset=["generation_used_gwh_2017"]).copy()
with_generation["fuel_label"] = (
    with_generation["primary_fuel"].astype("string").str.strip().fillna("Unknown")
)
country_fuel = (
    with_generation.groupby(["country_label", "fuel_label"])["generation_used_gwh_2017"]
    .sum()
    .unstack(fill_value=0)
)
country_total = country_fuel.sum(axis=1)
country_fuel_pct = country_fuel.div(country_total.replace(0, pd.NA), axis=0) * 100
renewable_total = (
    with_generation.loc[with_generation["fuel_group"].eq("Renewable")]
    .groupby("country_label")["generation_used_gwh_2017"].sum()
)
country_summary = pd.DataFrame({"total_gwh": country_total})
country_summary["renewable_share_pct"] = (
    100 * renewable_total.reindex(country_summary.index, fill_value=0)
    / country_summary["total_gwh"]
)

# Global KPIs use all records; the top filters below focus the plant-level views.
renewable_global = with_generation.loc[
    with_generation["fuel_group"].eq("Renewable"), "generation_used_gwh_2017"
].sum()
total_global = with_generation["generation_used_gwh_2017"].sum()
renewable_share_global = 100 * renewable_global / total_global if total_global else 0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Power plants", f"{len(df):,}")
k2.metric("Installed capacity", f"{df['capacity_mw'].sum(skipna=True):,.0f} MW")
k3.metric("Available 2017 generation", f"{with_generation['generation_used_gwh_2017'].sum():,.0f} GWh")
k4.metric("Renewable share of available generation", f"{renewable_share_global:.1f}%")

st.caption(
    f"2017 generation is available for {len(with_generation):,} of {len(df):,} plants. "
    f"Among plants with a value: {(df['generation_type_2017'] == 'Reported').sum():,} reported, "
    f"{(df['generation_type_2017'] == 'Estimated').sum():,} estimated."
)

# Lightweight prototype filters: applied to plant-level views only.
with st.container(border=True):
    st.markdown("**Plant-level view**")
    f1, f2 = st.columns(2)
    countries = ["All countries"] + sorted(df["country_label"].dropna().unique().tolist())
    selected_country = f1.selectbox("Focus country", countries)
    fuel_groups = list(COLORS)
    selected_groups = f2.multiselect("Fuel group", fuel_groups, default=fuel_groups)

plant_view = df[df["fuel_group"].isin(selected_groups)].copy()
if selected_country != "All countries":
    plant_view = plant_view[plant_view["country_label"].eq(selected_country)]

st.markdown("### Plant locations and operating profile")
map_col, scatter_col = st.columns([1.25, 1])

with map_col:
    st.subheader("Power plant locations")
    map_df = plant_view.dropna(subset=["latitude", "longitude", "capacity_mw"])
    map_df = map_df[map_df["capacity_mw"] > 0]
    if map_df.empty:
        st.info("No plants with valid coordinates and capacity match these filters.")
    else:
        map_fig = px.scatter_geo(
            map_df,
            lat="latitude",
            lon="longitude",
            color="fuel_group",
            size="capacity_mw",
            size_max=18,
            opacity=0.62,
            hover_name="name",
            hover_data={
                "country_label": True,
                "primary_fuel": True,
                "capacity_mw": ":,.0f",
                "generation_used_gwh_2017": ":,.0f",
                "generation_type_2017": True,
                "latitude": False,
                "longitude": False,
            },
            color_discrete_map=COLORS,
            projection="natural earth",
        )
        map_fig.update_geos(showland=True, landcolor="#F2F4F7", showcountries=True)
        map_fig.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0), legend_title_text="Fuel group")
        st.plotly_chart(map_fig, width="stretch")
    st.caption("Circle size represents installed capacity (MW); plants without coordinates are omitted from the map.")

with scatter_col:
    st.subheader("Age and 2017 capacity factor")
    scatter_df = plant_view.dropna(
        subset=["age_for_chart", "capacity_factor_2017_pct", "capacity_mw"]
    )
    scatter_df = scatter_df[scatter_df["capacity_mw"] > 0]
    if scatter_df.empty:
        st.info("No plants with age, capacity and 2017 generation match these filters.")
    else:
        scatter_fig = px.scatter(
            scatter_df,
            x="age_for_chart",
            y="capacity_factor_2017_pct",
            size="capacity_mw",
            size_max=18,
            color="fuel_group",
            hover_name="name",
            hover_data={
                "country_label": True,
                "primary_fuel": True,
                "capacity_mw": ":,.0f",
                "generation_used_gwh_2017": ":,.0f",
                "generation_type_2017": True,
                "age_for_chart": ":.0f",
                "capacity_factor_2017_pct": ":.1f",
            },
            color_discrete_map=COLORS,
            labels={
                "age_for_chart": "Approx. age at capacity-data year (years)",
                "capacity_factor_2017_pct": "2017 capacity factor (%)",
            },
            render_mode="webgl",
        )
        scatter_fig.update_layout(height=430, margin=dict(l=5, r=5, t=10, b=5), legend_title_text="Fuel group")
        st.plotly_chart(scatter_fig, width="stretch")
    st.caption("Age is approximate. Capacity factor uses reported 2017 generation, with estimated generation as fallback.")

st.markdown("### Country comparisons")
bar_col, heat_col = st.columns([1, 1.15])
top_names = country_summary.nlargest(12, "total_gwh").index

with bar_col:
    st.subheader("Renewable share by country")
    bar_data = country_summary.loc[top_names].sort_values("renewable_share_pct")
    bar_fig = px.bar(
        bar_data.reset_index(),
        x="renewable_share_pct",
        y="country_label",
        orientation="h",
        color_discrete_sequence=[COLORS["Renewable"]],
        labels={
            "renewable_share_pct": "Renewable share of available generation (%)",
            "country_label": "Country",
        },
        hover_data={"total_gwh": ":,.0f"},
    )
    bar_fig.update_layout(height=420, margin=dict(l=5, r=5, t=10, b=5), showlegend=False)
    st.plotly_chart(bar_fig, width="stretch")
    st.caption("Largest 12 countries by available 2017 generation, ranked by renewable share.")

with heat_col:
    st.subheader("Generation mix by primary fuel")
    heat = country_fuel_pct.reindex(top_names).fillna(0)
    if heat.empty:
        st.info("No country-level generation mix can be calculated from the available values.")
    else:
        heat_fig = px.imshow(
            heat.to_numpy(),
            x=heat.columns,
            y=heat.index,
            aspect="auto",
            zmin=0,
            zmax=100,
            color_continuous_scale="Teal",
            labels={"x": "Primary fuel", "y": "Country", "color": "Share (%)"},
        )
        heat_fig.update_layout(height=420, margin=dict(l=5, r=5, t=10, b=5))
        st.plotly_chart(heat_fig, width="stretch")
    st.caption("Each row shows how available 2017 generation is distributed across primary-fuel categories.")

st.info(
    "Interpretation note: primary fuel is used as a proxy for a plant's generation source. "
    "Shares describe generation available in this dataset, not a verified complete national electricity mix."
)
