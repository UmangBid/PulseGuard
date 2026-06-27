from datetime import datetime, timezone
from typing import Any

import httpx
from google.transit import gtfs_realtime_pb2
from pydantic import ValidationError
from sqlalchemy import text

from pulseguard.config import get_settings
from pulseguard.db.connection import get_session
from pulseguard.db.logger import log_ingestion
from pulseguard.schemas.transit import SCHEMA_VERSION, TransitBatch, TransitPosition


def _parse_gtfs_rt(content: bytes) -> list[dict[str, Any]]:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(content)
    records = []
    for entity in feed.entity:
        if not entity.HasField("vehicle"):
            continue
        vehicle = entity.vehicle
        if not vehicle.HasField("position"):
            continue
        pos = vehicle.position
        ts = None
        if vehicle.HasField("timestamp"):
            ts = vehicle.timestamp
        elif entity.HasField("timestamp"):
            ts = entity.timestamp
        vid = entity.id
        if vehicle.HasField("vehicle") and vehicle.vehicle.id:
            vid = vehicle.vehicle.id
        records.append(
            {
                "vehicle_id": str(vid),
                "route_id": vehicle.trip.route_id if vehicle.HasField("trip") else None,
                "latitude": pos.latitude,
                "longitude": pos.longitude,
                "position_timestamp": ts,
            }
        )
    return records


def ingest_transit() -> dict[str, Any]:
    settings = get_settings()
    started_at = datetime.now(timezone.utc)
    validation_errors: list[dict[str, Any]] = []

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(settings.gtfs_rt_url)
            response.raise_for_status()

        raw_records = _parse_gtfs_rt(response.content)
        validated: list[TransitPosition] = []

        for idx, record in enumerate(raw_records):
            try:
                validated.append(TransitPosition.model_validate(record))
            except ValidationError as exc:
                validation_errors.append({"index": idx, "errors": exc.errors()})

        batch = TransitBatch(positions=validated)
        _store_transit(batch.positions)

        finished_at = datetime.now(timezone.utc)
        log_id = log_ingestion(
            source="transit",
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
            source="transit",
            started_at=started_at,
            finished_at=finished_at,
            record_count=0,
            success=False,
            validation_errors=validation_errors,
            schema_version=SCHEMA_VERSION,
            error_message=str(exc),
        )
        return {"log_id": log_id, "record_count": 0, "error": str(exc)}


def _store_transit(positions: list[TransitPosition]) -> None:
    with get_session() as session:
        for pos in positions:
            session.execute(
                text("""
                    INSERT INTO transit_positions
                        (vehicle_id, route_id, latitude, longitude, position_timestamp)
                    VALUES
                        (:vehicle_id, :route_id, :latitude, :longitude, :position_timestamp)
                    ON CONFLICT (vehicle_id, position_timestamp) DO NOTHING
                """),
                {
                    "vehicle_id": pos.vehicle_id,
                    "route_id": pos.route_id,
                    "latitude": pos.latitude,
                    "longitude": pos.longitude,
                    "position_timestamp": pos.position_timestamp,
                },
            )
