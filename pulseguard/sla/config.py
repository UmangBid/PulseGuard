from dataclasses import dataclass


@dataclass(frozen=True)
class SLAThreshold:
    freshness_minutes: float
    completeness_pct: float
    schema_version: str


SLA_CONFIG: dict[str, SLAThreshold] = {
    "transit": SLAThreshold(
        freshness_minutes=5.0,
        completeness_pct=80.0,
        schema_version="1.0.0",
    ),
    "weather": SLAThreshold(
        freshness_minutes=90.0,
        completeness_pct=80.0,
        schema_version="1.0.0",
    ),
    "events": SLAThreshold(
        freshness_minutes=36 * 60.0,  # 36 hours
        completeness_pct=80.0,
        schema_version="1.0.0",
    ),
}

DATASET_TABLES = {
    "transit": ("transit_positions", "position_timestamp"),
    "weather": ("weather_observations", "observed_at"),
    "events": ("city_events", "created_date"),
}

EXPECTED_RECORDS = {
    "transit": "transit_expected_min_records",
    "weather": "weather_expected_min_records",
    "events": "events_expected_min_records",
}
