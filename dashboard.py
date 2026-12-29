import streamlit as st
import pandas as pd
import sqlite3
from pathlib import Path

st.set_page_config(page_title="Weather Analytics", layout="wide")
st.title("Weather Analytics Data Platform")
st.caption("Forecast data captured from Open-Meteo")

db_path = Path("weather_analytics.db")
if not db_path.exists():
    st.warning("Run the pipeline notebook first to create weather_analytics.db.")
    st.stop()

conn = sqlite3.connect(db_path)
summary = pd.read_sql_query('''
SELECT c.city_name, ROUND(AVG(f.temperature_c),2) avg_temp,
       ROUND(MAX(f.temperature_c),2) max_temp, ROUND(MIN(f.temperature_c),2) min_temp,
       ROUND(AVG(f.humidity_pct),2) avg_humidity,
       ROUND(SUM(f.precipitation_mm),2) total_precipitation
FROM fact_weather f JOIN dim_city c ON f.city_key=c.city_key
GROUP BY c.city_name ORDER BY avg_temp DESC
''', conn)
trend = pd.read_sql_query('''
SELECT c.city_name, f.timestamp, f.temperature_c, f.humidity_pct,
       f.precipitation_mm, f.wind_speed_kmh
FROM fact_weather f JOIN dim_city c ON f.city_key=c.city_key ORDER BY f.timestamp
''', conn)

c1,c2,c3 = st.columns(3)
c1.metric("Cities", summary["city_name"].nunique())
c2.metric("Average temperature °C", round(trend["temperature_c"].mean(),1))
c3.metric("Total precipitation mm", round(trend["precipitation_mm"].sum(),1))
st.subheader("City summary")
st.dataframe(summary, use_container_width=True)
st.subheader("Average temperature by city")
st.bar_chart(summary.set_index("city_name")["avg_temp"])
selected=st.multiselect("Select cities", trend["city_name"].unique(), default=list(trend["city_name"].unique()))
filtered=trend[trend["city_name"].isin(selected)]
st.subheader("Temperature trend")
st.line_chart(filtered.pivot(index="timestamp",columns="city_name",values="temperature_c"))
st.subheader("Humidity trend")
st.line_chart(filtered.pivot(index="timestamp",columns="city_name",values="humidity_pct"))
st.subheader("Weather records")
st.dataframe(filtered, use_container_width=True)
