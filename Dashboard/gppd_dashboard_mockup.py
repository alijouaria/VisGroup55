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
    "C:\\Users\\alijo\\Downloads\\JBI100 Data (2026-2027)\\Global Power Plant Database\\global_power_plant_database.csv"
)

COLORS = {
    "Renewable": "#168C83",
    "Non-renewable": "#D97745",
    "Other / unclear": "#929AA5",
    "Unknown": "#C7CDD4",
}
RENEWABLE = {"Hydro", "Solar", "Wind", "Geothermal", "Biomass", "Wave and Tidal"}
NON_RENEWABLE = {"Coal", "Gas", "Oil", "Nuclear", "Petcoke"}


st.set_page_config(
    page_title="Power Plant Explorer",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(
    """
    <style>
      .block-container {max-width: 100%; padding-top: 3.2rem; padding-bottom: .65rem;
                        padding-left: 2.4rem; padding-right: 2.4rem;}
      h1 {font-size: 1.65rem !important; line-height: 1.25 !important; margin: 0 !important; padding: 0 !important;}
      h2, h3 {font-size: 1.08rem !important; margin: 0 0 .4rem 0 !important;}
      [data-testid="stMetric"] {padding: .3rem .45rem;}
      [data-testid="stMetricLabel"] {font-size: .78rem;}
      [data-testid="stMetricValue"] {font-size: 1.35rem;}
      [data-testid="stPlotlyChart"] {padding: 0 !important; margin: 0 !important;}
      div[data-testid="stVerticalBlock"] {gap: .65rem;}
      hr {margin: .5rem 0 !important;}
    </style>
    """,
    unsafe_allow_html=True,
)

if not CSV_PATH.exists():
    st.error(f"CSV not found: {CSV_PATH}\nEdit CSV_PATH near the top of this file.")
    st.stop()

df = pd.read_csv(CSV_PATH, low_memory=False)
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
df["theoretical_max_generation_gwh_2017"] = df["capacity_mw"] * 8760 / 1000
country_col = "country_long" if "country_long" in df.columns else "country"
df["country_label"] = df[country_col].fillna(df["country"].astype(str))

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

# Top toolbar: filters stay visible; methodology and coverage are tucked into the info popover.
countries = ["All countries"] + sorted(df["country_label"].dropna().unique().tolist())
fuel_groups = list(COLORS)
header_title, country_filter, fuel_filter, info_button = st.columns(
    [2.6, 1.4, 1.5, .9], vertical_alignment="center", gap="medium"
)
with header_title:
    st.markdown("# Global Power Plant Explorer")
selected_country = country_filter.selectbox("Country", countries, index=0)
selected_group = fuel_filter.selectbox("Fuel group", ["All groups", *fuel_groups], index=0)

with info_button:
    with st.popover("☰ Data info"):
        st.markdown("### Data and calculations")
        st.write("Each row represents a power plant in the Global Power Plant Database.")
        st.write(
            f"2017 generation is available for **{len(with_generation):,} of {len(df):,} plants** "
            f"({(df['generation_type_2017'] == 'Reported').sum():,} reported and "
            f"{(df['generation_type_2017'] == 'Estimated').sum():,} estimated). "
            "Reported values are used first; estimates fill missing or invalid reported values."
        )
        st.write(
            "Renewable share treats a plant's primary fuel as its generation source. "
            "It is the share of available generation in this dataset, not a verified full national mix."
        )
        st.write("The scatterplot compares 2017 generation (reported first, estimated as fallback) with theoretical maximum annual generation. The maximum is recorded capacity (MW) × 8,760 hours ÷ 1,000, expressed in GWh. It assumes full output for every hour of 2017; the diagonal marks equality with that theoretical maximum.")
        st.write("For each country, renewable share = generation from plants classified as renewable by primary fuel ÷ all available generation for that country × 100. Generation values without a reported or estimated value are excluded; unclear fuel categories stay in the denominator.")
        st.write("Plants without coordinates are omitted from the map. Plants without capacity or available 2017 generation are omitted from the scatterplot.")

# Compact headline metrics remain visible above the charts.
k1, k2, k3, k4 = st.columns(4, gap="small")
k1.metric("Plants", f"{len(df):,}")
k2.metric("Installed capacity", f"{df['capacity_mw'].sum(skipna=True):,.0f} MW")
k3.metric("Available 2017 generation", f"{with_generation['generation_used_gwh_2017'].sum():,.0f} GWh")
k4.metric("Renewable share of available generation", f"{renewable_share_global:.1f}%")

plant_view = df.copy()
if selected_group != "All groups":
    plant_view = plant_view[plant_view["fuel_group"].eq(selected_group)]
if selected_country != "All countries":
    plant_view = plant_view[plant_view["country_label"].eq(selected_country)]

map_col, scatter_col = st.columns([1.2, 1], gap="small")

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
        map_fig.update_geos(
            bgcolor="rgba(0,0,0,0)",
            showland=True,
            landcolor="#242321",
            showocean=True,
            oceancolor="#171615",
            showlakes=True,
            lakecolor="#171615",
            showcountries=True,
            countrycolor="#45433F",
            showcoastlines=True,
            coastlinecolor="#575550",
            showframe=False,
        )
        map_fig.update_traces(marker_line_width=0.25, marker_line_color="#242321")
        map_fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=420,
            margin=dict(l=0, r=0, t=0, b=0),
            legend_title_text="",
            legend=dict(orientation="h", y=0.02, x=0.02, font=dict(size=9)),
        )
        st.plotly_chart(map_fig, width="stretch", config={"displayModeBar": False})

with scatter_col:
    st.subheader("2017 generation vs. theoretical maximum")
    # Uses the same country and fuel-filtered plant_view as the map.
    # generation_used_gwh_2017 already uses reported values first, with
    # estimated generation as fallback. The theoretical maximum assumes the
    # recorded capacity ran at full power for all 8,760 hours of 2017.
    scatter_df = plant_view.dropna(
        subset=[
            "capacity_mw",
            "generation_used_gwh_2017",
            "theoretical_max_generation_gwh_2017",
        ]
    )
    scatter_df = scatter_df[
        (scatter_df["capacity_mw"] > 0)
        & (scatter_df["generation_used_gwh_2017"] >= 0)
    ]
    if scatter_df.empty:
        st.info("No plants with both capacity and 2017 generation match these filters.")
    else:
        scatter_fig = px.scatter(
            scatter_df,
            x="theoretical_max_generation_gwh_2017",
            y="generation_used_gwh_2017",
            color="fuel_group",
            opacity=0.55,
            hover_name="name",
            hover_data={
                "country_label": True,
                "primary_fuel": True,
                "capacity_mw": ":,.0f",
                "generation_used_gwh_2017": ":,.0f",
                "theoretical_max_generation_gwh_2017": ":,.1f",
                "generation_type_2017": True,
            },
            color_discrete_map=COLORS,
            labels={
                "theoretical_max_generation_gwh_2017": "Theoretical annual maximum from recorded capacity (GWh)",
                "generation_used_gwh_2017": "2017 generation used (GWh)",
            },
            render_mode="webgl",
        )
        axis_max = max(
            scatter_df["theoretical_max_generation_gwh_2017"].max(),
            scatter_df["generation_used_gwh_2017"].max(),
        )
        scatter_fig.update_xaxes(range=[0, axis_max])
        scatter_fig.update_yaxes(range=[0, axis_max], scaleanchor="x", scaleratio=1)
        scatter_fig.add_shape(
            type="line",
            x0=0,
            y0=0,
            x1=axis_max,
            y1=axis_max,
            line=dict(color="#B7BCC3", dash="dash", width=1),
        )
        scatter_fig.add_annotation(
            x=axis_max * 0.72,
            y=axis_max * 0.76,
            text="Equal to theoretical maximum",
            showarrow=False,
            font=dict(size=10, color="#B7BCC3"),
        )
        scatter_fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=420,
            margin=dict(l=5, r=5, t=0, b=0),
            legend_title_text="",
            legend=dict(orientation="h", y=1.04, x=0, font=dict(size=9)),
        )
        st.plotly_chart(scatter_fig, width="stretch", config={"displayModeBar": False})
        reported_points = scatter_df["generation_type_2017"].eq("Reported").sum()
        estimated_points = scatter_df["generation_type_2017"].eq("Estimated").sum()
        st.caption(
            f"{len(scatter_df):,} plants in the selected country/fuel view · "
            f"{reported_points:,} reported, {estimated_points:,} estimated."
        )

default_comparison_countries = country_summary.nlargest(8, "total_gwh").index.tolist()
selected_comparison_countries = st.multiselect(
    "Countries to compare",
    options=sorted(country_summary.index.tolist()),
    default=default_comparison_countries,
    placeholder="Search for a country, then select it",
    help="Search countries with available 2017 generation. Your selections update both charts.",
)
comparison_names = country_summary.loc[
    country_summary.index.isin(selected_comparison_countries)
].sort_values("renewable_share_pct").index
comparison_height = max(360, 20 * len(comparison_names) + 80)
bar_col, heat_col = st.columns([1, 1.15], gap="small")

with bar_col:
    st.subheader("Renewable share by country")
    if len(comparison_names) == 0:
        st.info("Search and select one or more countries above.")
    else:
        bar_data = country_summary.loc[comparison_names]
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
        bar_fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=comparison_height,
            margin=dict(l=5, r=5, t=0, b=0),
            showlegend=False,
        )
        st.plotly_chart(bar_fig, width="stretch", config={"displayModeBar": False})
    st.caption(
        "Renewable share = renewable-primary-fuel generation ÷ all available country generation × 100. "
        "The chart shows the countries selected above."
    )

with heat_col:
    st.subheader("Generation mix by primary fuel")
    heat = country_fuel_pct.reindex(comparison_names).fillna(0)
    if len(comparison_names) == 0:
        st.info("Search and select one or more countries above.")
    elif heat.empty:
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
        heat_fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=comparison_height,
            margin=dict(l=5, r=5, t=0, b=0),
            xaxis_tickangle=-35,
            xaxis_tickfont=dict(size=9),
            yaxis_tickfont=dict(size=9),
        )
        st.plotly_chart(heat_fig, width="stretch", config={"displayModeBar": False})
        st.caption("Heatmap cells show each fuel's share of available generation for the selected countries.")
