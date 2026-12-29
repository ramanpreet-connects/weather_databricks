# Weather Analytics Data Platform

## Overview
Open-Meteo API ingestion, raw JSON storage (Bronze), cleaning and quality checks (Silver), relational and star-schema SQLite modeling, SQL analytics, and a Streamlit dashboard.

## Local Run
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the pipeline script (creates `weather_analytics.db`, `data/raw/`, and `data/processed/`):
   ```bash
   python pipeline.py
   ```
3. Launch the Streamlit dashboard:
   ```bash
   streamlit run dashboard.py
   ```
   If `weather_analytics.db` does not exist yet, `dashboard.py` automatically runs `pipeline.py` to initialize it and includes a **Refresh forecast data** button in the sidebar.

## Run in Colab
1. Upload/open `Weather_Analytics_Data_Platform.ipynb` in Colab.
2. Run cells top-to-bottom.
3. Download `weather_analytics.db` if you want to inspect it locally.

## Deploy on Streamlit Community Cloud
1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create a new app pointing to `dashboard.py`.
3. No secrets are required (Open-Meteo is public). On first load, the app automatically populates `weather_analytics.db` and caches results.

## Scheduled Automation
`.github/workflows/schedule.yml` runs `python pipeline.py` daily at `02:00 UTC` (and on manual `workflow_dispatch`) and uploads `weather_analytics.db` and `data/processed/` as build artifacts.

## Data Source
Open-Meteo Forecast API. Forecast values are not historical observations; each run stores the forecast available at that time.

## Cities
Chandigarh, Delhi, Mumbai, Bengaluru, Jaipur, Shimla.
