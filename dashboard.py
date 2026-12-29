import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from pipeline import run_pipeline

DB_PATH = Path(__file__).resolve().parent / "weather_analytics.db"

st.set_page_config(page_title="Weather Analytics", layout="wide")
st.title("Weather Analytics Data Platform")
st.caption("Hourly forecast data captured from Open-Meteo")


@st.cache_data(ttl=3600, show_spinner=False)
def load_weather_data(db_path_str: str, db_mtime: float) -> tuple[pd.DataFrame, pd.DataFrame, str | None]:
    conn = sqlite3.connect(db_path_str)
    try:
        summary = pd.read_sql_query(
            """
            SELECT c.city AS city_name,
                   ROUND(AVG(f.temperature_c), 2) AS avg_temp,
                   ROUND(MAX(f.temperature_c), 2) AS max_temp,
                   ROUND(MIN(f.temperature_c), 2) AS min_temp,
                   ROUND(AVG(f.humidity_pct), 2) AS avg_humidity,
                   ROUND(SUM(f.precipitation_mm), 2) AS total_precipitation
            FROM fact_weather f
            JOIN dim_city c ON f.city_key = c.city_key
            GROUP BY c.city
            ORDER BY avg_temp DESC
            """,
            conn,
        )
        trend = pd.read_sql_query(
            """
            SELECT c.city AS city_name,
                   f.timestamp,
                   f.temperature_c,
                   f.humidity_pct,
                   f.precipitation_mm,
                   f.wind_speed_kmh
            FROM fact_weather f
            JOIN dim_city c ON f.city_key = c.city_key
            ORDER BY f.timestamp
            """,
            conn,
        )
        last_ingested_df = pd.read_sql_query(
            "SELECT MAX(ingested_at_utc) AS last_ingested FROM fact_weather",
            conn,
        )
    finally:
        conn.close()

    last_ingested = (
        last_ingested_df["last_ingested"].iloc[0]
        if not last_ingested_df.empty
        else None
    )
    return summary, trend, last_ingested


with st.sidebar:
    st.header("Data Controls")
    if st.button("Refresh forecast data", use_container_width=True):
        with st.spinner("Fetching latest Open-Meteo forecasts..."):
            try:
                run_pipeline(DB_PATH.parent)
                load_weather_data.clear()
                st.success("Forecast data refreshed.")
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to refresh forecast data: {exc}")

if not DB_PATH.exists():
    with st.spinner("Initializing weather database from Open-Meteo API..."):
        try:
            run_pipeline(DB_PATH.parent)
        except Exception as exc:
            st.error(f"Could not initialize weather database: {exc}")
            st.stop()

summary, trend, last_ingested = load_weather_data(str(DB_PATH), DB_PATH.stat().st_mtime)

if last_ingested:
    st.caption(f"Last updated (UTC): {last_ingested}")

c1, c2, c3 = st.columns(3)
c1.metric("Cities", int(summary["city_name"].nunique()))
c2.metric("Average temperature °C", round(float(trend["temperature_c"].mean()), 1))
c3.metric("Total precipitation mm", round(float(trend["precipitation_mm"].sum()), 1))

st.subheader("City summary")
st.dataframe(summary, use_container_width=True)

st.subheader("Average temperature by city")
st.bar_chart(summary.set_index("city_name")["avg_temp"])

all_cities = list(trend["city_name"].unique())
selected = st.multiselect("Select cities", all_cities, default=all_cities)
filtered = trend[trend["city_name"].isin(selected)]

if filtered.empty:
    st.info("Select at least one city to view trends and records.")
else:
    st.subheader("Temperature trend")
    st.line_chart(filtered.pivot(index="timestamp", columns="city_name", values="temperature_c"))
    st.subheader("Humidity trend")
    st.line_chart(filtered.pivot(index="timestamp", columns="city_name", values="humidity_pct"))
    st.subheader("Weather records")
    st.dataframe(filtered, use_container_width=True)
