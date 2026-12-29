import json
import logging
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("weather_pipeline")

CITIES = {
    "Chandigarh": {"latitude": 30.7333, "longitude": 76.7794},
    "Delhi": {"latitude": 28.6139, "longitude": 77.2090},
    "Mumbai": {"latitude": 19.0760, "longitude": 72.8777},
    "Bengaluru": {"latitude": 12.9716, "longitude": 77.5946},
    "Jaipur": {"latitude": 26.9124, "longitude": 75.7873},
    "Shimla": {"latitude": 31.1048, "longitude": 77.1734},
}
API_URL = "https://api.open-meteo.com/v1/forecast"
REQUIRED_HOURLY_FIELDS = [
    "time",
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
]


def build_session() -> requests.Session:
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    session.mount("https://", HTTPAdapter(max_retries=retry_strategy))
    return session


def fetch_city_weather(
    session: requests.Session,
    city: str,
    coordinates: dict,
    forecast_days: int = 3,
) -> dict:
    params = {
        **coordinates,
        "hourly": ",".join(REQUIRED_HOURLY_FIELDS[1:]),
        "forecast_days": forecast_days,
        "timezone": "Asia/Kolkata",
    }
    response = session.get(API_URL, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    payload["_pipeline_metadata"] = {
        "city": city,
        "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Open-Meteo",
    }
    return payload


def flatten_weather(city: str, payload: dict) -> pd.DataFrame:
    hourly = payload.get("hourly", {})
    missing_fields = [f for f in REQUIRED_HOURLY_FIELDS if f not in hourly]
    if missing_fields:
        raise ValueError(f"{city}: missing API fields: {missing_fields}")

    df = pd.DataFrame(
        {
            "city": city,
            "timestamp": hourly["time"],
            "temperature_c": hourly["temperature_2m"],
            "humidity_pct": hourly["relative_humidity_2m"],
            "precipitation_mm": hourly["precipitation"],
            "wind_speed_kmh": hourly["wind_speed_10m"],
        }
    )
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    for col in ["temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["timestamp"]).drop_duplicates(["city", "timestamp"])
    df.loc[~df["humidity_pct"].between(0, 100), "humidity_pct"] = pd.NA
    df.loc[df["precipitation_mm"] < 0, "precipitation_mm"] = pd.NA
    df.loc[df["wind_speed_kmh"] < 0, "wind_speed_kmh"] = pd.NA
    df["ingested_at_utc"] = payload.get("_pipeline_metadata", {}).get("ingested_at_utc")
    return df


def build_quality_report(weather_df: pd.DataFrame) -> pd.DataFrame:
    has_rows = len(weather_df) > 0
    return pd.DataFrame(
        {
            "check": [
                "Rows loaded",
                "Duplicate city-timestamp keys",
                "Missing timestamps",
                "Missing temperature",
                "Humidity outside 0-100",
                "Negative precipitation",
                "Negative wind speed",
            ],
            "result": [
                len(weather_df),
                int(weather_df.duplicated(["city", "timestamp"]).sum()) if has_rows else 0,
                int(weather_df["timestamp"].isna().sum()) if has_rows else 0,
                int(weather_df["temperature_c"].isna().sum()) if has_rows else 0,
                int((~weather_df["humidity_pct"].dropna().between(0, 100)).sum()) if has_rows else 0,
                int((weather_df["precipitation_mm"].dropna() < 0).sum()) if has_rows else 0,
                int((weather_df["wind_speed_kmh"].dropna() < 0).sum()) if has_rows else 0,
            ],
        }
    )


def run_pipeline(base_dir: Path | None = None, forecast_days: int = 3) -> dict:
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    raw_dir = root / "data" / "raw"
    processed_dir = root / "data" / "processed"
    db_path = root / "weather_analytics.db"
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    session = build_session()
    raw_responses = {}
    for city, coordinates in CITIES.items():
        try:
            raw_responses[city] = fetch_city_weather(
                session, city, coordinates, forecast_days=forecast_days
            )
            logger.info("Fetched %s successfully", city)
            time.sleep(0.2)
        except requests.RequestException as exc:
            logger.exception("Failed to fetch %s: %s", city, exc)

    if not raw_responses:
        raise RuntimeError("Failed to fetch weather data for all cities.")

    run_timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for city, payload in raw_responses.items():
        filename = f"{city.lower().replace(' ', '_')}_{run_timestamp}.json"
        path = raw_dir / filename
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        logger.info("Saved %s", path)

    frames = [flatten_weather(city, payload) for city, payload in raw_responses.items()]
    weather_df = pd.concat(frames, ignore_index=True)
    quality_report = build_quality_report(weather_df)

    city_dim = pd.DataFrame(
        [
            {
                "city": city,
                "latitude": coords["latitude"],
                "longitude": coords["longitude"],
                "country": "India",
            }
            for city, coords in CITIES.items()
        ]
    )
    dim_city = city_dim.copy()
    dim_city.insert(0, "city_key", range(1, len(dim_city) + 1))

    dim_date = pd.DataFrame(
        {"date": sorted(weather_df["timestamp"].dt.date.astype(str).unique())}
    )
    date_series = pd.to_datetime(dim_date["date"])
    dim_date["date_key"] = date_series.dt.strftime("%Y%m%d").astype(int)
    dim_date["year"] = date_series.dt.year
    dim_date["month"] = date_series.dt.month
    dim_date["day"] = date_series.dt.day
    dim_date["month_name"] = date_series.dt.month_name()

    fact_weather = weather_df.merge(dim_city[["city", "city_key"]], on="city", how="left")
    fact_weather["date_key"] = pd.to_datetime(fact_weather["timestamp"]).dt.strftime("%Y%m%d").astype(int)
    fact_weather = fact_weather[
        [
            "city_key",
            "date_key",
            "timestamp",
            "temperature_c",
            "humidity_pct",
            "precipitation_mm",
            "wind_speed_kmh",
            "ingested_at_utc",
        ]
    ]

    conn = sqlite3.connect(db_path)
    try:
        city_dim.to_sql("cities", conn, if_exists="replace", index=False)
        weather_df.to_sql("weather_measurements", conn, if_exists="replace", index=False)
        dim_city.to_sql("dim_city", conn, if_exists="replace", index=False)
        dim_date.to_sql("dim_date", conn, if_exists="replace", index=False)
        fact_weather.to_sql("fact_weather", conn, if_exists="replace", index=False)
        conn.commit()

        city_summary = pd.read_sql_query(
            """
            SELECT c.city AS city_name,
                   ROUND(AVG(f.temperature_c), 2) AS avg_temp_c,
                   ROUND(MIN(f.temperature_c), 2) AS min_temp_c,
                   ROUND(MAX(f.temperature_c), 2) AS max_temp_c,
                   ROUND(AVG(f.humidity_pct), 2) AS avg_humidity_pct,
                   ROUND(SUM(f.precipitation_mm), 2) AS total_precipitation_mm
            FROM fact_weather f
            JOIN dim_city c ON f.city_key = c.city_key
            GROUP BY c.city
            ORDER BY avg_temp_c DESC
            """,
            conn,
        )
        hourly_trend = pd.read_sql_query(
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
    finally:
        conn.close()

    city_summary.to_csv(processed_dir / "city_summary.csv", index=False)
    hourly_trend.to_csv(processed_dir / "hourly_trend.csv", index=False)
    weather_df.to_csv(processed_dir / "weather_clean.csv", index=False)
    quality_report.to_csv(processed_dir / "quality_report.csv", index=False)

    logger.info(
        "Pipeline completed: %d/%d cities, %d rows, db=%s",
        len(raw_responses),
        len(CITIES),
        len(weather_df),
        db_path,
    )
    return {
        "cities_fetched": len(raw_responses),
        "total_cities": len(CITIES),
        "rows_loaded": len(weather_df),
        "db_path": str(db_path),
        "processed_dir": str(processed_dir),
        "run_timestamp": run_timestamp,
        "quality_report": quality_report,
    }


if __name__ == "__main__":
    result = run_pipeline()
    print(f"Successful cities: {result['cities_fetched']}/{result['total_cities']}")
    print(f"Clean measurement rows: {result['rows_loaded']}")
    print(f"Database: {result['db_path']}")
    print(result["quality_report"].to_string(index=False))
