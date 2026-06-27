from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import text

from pulseguard.config import get_settings
from pulseguard.db.connection import get_session
from pulseguard.db.logger import log_ingestion
from pulseguard.schemas.weather import SCHEMA_VERSION, WeatherBatch, WeatherObservation


def _fetch_nws(settings) -> list[dict[str, Any]]:
    headers = {"User-Agent": settings.nws_user_agent, "Accept": "application/geo+json"}
    with httpx.Client(timeout=30.0, headers=headers) as client:
        response = client.get(settings.nws_gridpoint_url)
        response.raise_for_status()
        data = response.json()

    records = []
    for period in data.get("properties", {}).get("periods", [])[:24]:
        start_time = period.get("startTime")
        records.append(
            {
                "location": "Portland, OR (NWS Gridpoint)",
                "temperature": period.get("temperature"),
                "humidity": None,
                "conditions": period.get("shortForecast"),
                "observed_at": start_time,
            }
        )
    return records


def _fetch_openweathermap(settings) -> list[dict[str, Any]]:
    if not settings.openweathermap_api_key:
        raise ValueError("OPENWEATHERMAP_API_KEY is required when WEATHER_PROVIDER=openweathermap")

    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "lat": settings.openweathermap_lat,
        "lon": settings.openweathermap_lon,
        "appid": settings.openweathermap_api_key,
        "units": "metric",
    }
    with httpx.Client(timeout=30.0) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

    return [
        {
            "location": data.get("name", "Unknown"),
            "temperature": data.get("main", {}).get("temp"),
            "humidity": data.get("main", {}).get("humidity"),
            "conditions": (data.get("weather") or [{}])[0].get("description"),
            "observed_at": datetime.fromtimestamp(data.get("dt", 0), tz=timezone.utc),
        }
    ]


def ingest_weather() -> dict[str, Any]:
    settings = get_settings()
    started_at = datetime.now(timezone.utc)
    validation_errors: list[dict[str, Any]] = []

    try:
        if settings.weather_provider.lower() == "openweathermap":
            raw_records = _fetch_openweathermap(settings)
        else:
            raw_records = _fetch_nws(settings)

        validated: list[WeatherObservation] = []
        for idx, record in enumerate(raw_records):
            try:
                validated.append(WeatherObservation.model_validate(record))
            except ValidationError as exc:
                validation_errors.append({"index": idx, "errors": exc.errors()})

        batch = WeatherBatch(observations=validated)
        _store_weather(batch.observations)

        finished_at = datetime.now(timezone.utc)
        log_id = log_ingestion(
            source="weather",
            started_at=started_at,
            finished_at=finished_at,
            record_count=len(validated),
            success=len(validation_errors) == 0,
            validation_errors=validation_errors,
            schema_version=SCHEMA_VERSION,
        )
        return {"log_id": log_id, "record_count": len(validated), "validation_errors": validation_errors}

    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        log_id = log_ingestion(
            source="weather",
            started_at=started_at,
            finished_at=finished_at,
            record_count=0,
            success=False,
            validation_errors=validation_errors,
            schema_version=SCHEMA_VERSION,
            error_message=str(exc),
        )
        return {"log_id": log_id, "record_count": 0, "error": str(exc)}


def _store_weather(observations: list[WeatherObservation]) -> None:
    with get_session() as session:
        for obs in observations:
            session.execute(
                text("""
                    INSERT INTO weather_observations
                        (location, temperature, humidity, conditions, observed_at)
                    VALUES
                        (:location, :temperature, :humidity, :conditions, :observed_at)
                    ON CONFLICT (location, observed_at) DO UPDATE SET
                        temperature = EXCLUDED.temperature,
                        humidity = EXCLUDED.humidity,
                        conditions = EXCLUDED.conditions,
                        ingested_at = NOW()
                """),
                {
                    "location": obs.location,
                    "temperature": obs.temperature,
                    "humidity": obs.humidity,
                    "conditions": obs.conditions,
                    "observed_at": obs.observed_at,
                },
            )
