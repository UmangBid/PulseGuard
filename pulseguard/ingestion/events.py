from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import text

from pulseguard.config import get_settings
from pulseguard.db.connection import get_session
from pulseguard.db.logger import log_ingestion
from pulseguard.schemas.events import SCHEMA_VERSION, CityEvent, EventsBatch


def _parse_nyc311_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_id": str(record.get("unique_key") or record.get("incident_address") or record.get("created_date")),
        "category": record.get("complaint_type") or record.get("descriptor"),
        "description": record.get("descriptor") or record.get("complaint_type"),
        "status": record.get("status"),
        "created_date": record.get("created_date"),
    }


def ingest_events() -> dict[str, Any]:
    settings = get_settings()
    started_at = datetime.now(timezone.utc)
    validation_errors: list[dict[str, Any]] = []

    try:
        params = {"$limit": 1000, "$order": "created_date DESC", "$where": "created_date > '2024-01-01T00:00:00'"}
        with httpx.Client(timeout=60.0) as client:
            response = client.get(settings.events_api_url, params=params)
            response.raise_for_status()
            raw_data = response.json()

        validated: list[CityEvent] = []
        for idx, record in enumerate(raw_data):
            parsed = _parse_nyc311_record(record)
            try:
                validated.append(CityEvent.model_validate(parsed))
            except ValidationError as exc:
                validation_errors.append({"index": idx, "errors": exc.errors()})

        batch = EventsBatch(events=validated)
        _store_events(batch.events)

        finished_at = datetime.now(timezone.utc)
        log_id = log_ingestion(
            source="events",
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
            source="events",
            started_at=started_at,
            finished_at=finished_at,
            record_count=0,
            success=False,
            validation_errors=validation_errors,
            schema_version=SCHEMA_VERSION,
            error_message=str(exc),
        )
        return {"log_id": log_id, "record_count": 0, "error": str(exc)}


def _store_events(events: list[CityEvent]) -> None:
    with get_session() as session:
        for event in events:
            session.execute(
                text("""
                    INSERT INTO city_events (event_id, category, description, status, created_date)
                    VALUES (:event_id, :category, :description, :status, :created_date)
                    ON CONFLICT (event_id) DO UPDATE SET
                        category = EXCLUDED.category,
                        description = EXCLUDED.description,
                        status = EXCLUDED.status,
                        created_date = EXCLUDED.created_date,
                        ingested_at = NOW()
                """),
                {
                    "event_id": event.event_id,
                    "category": event.category,
                    "description": event.description,
                    "status": event.status,
                    "created_date": event.created_date,
                },
            )
