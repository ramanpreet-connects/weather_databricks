# Weather Analytics Data Platform
## Overview
Open-Meteo API ingestion, raw JSON storage, cleaning, quality checks, relational and star-schema modeling, SQL analytics, and a Streamlit dashboard.

## Prototype
The included notebook validates the pipeline locally/Colab using SQLite. Snowflake deployment and secure credential setup are planned as the cloud phase.

## Run in Colab
1. Upload/open `Weather_Analytics_Data_Platform.ipynb` in Colab.
2. Run cells top-to-bottom.
3. Download `weather_analytics.db` when it is created.
4. Put the database next to `dashboard.py` locally.
5. Install dependencies: `pip install -r requirements.txt`
6. Run dashboard: `streamlit run dashboard.py`

## Data source
Open-Meteo Forecast API. Forecast values are not historical observations; each run stores the forecast available at that time.

## Cities
Chandigarh, Delhi, Mumbai, Bengaluru, Jaipur, Shimla.
