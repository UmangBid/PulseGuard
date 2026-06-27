"""Quick smoke test for ingestion parsers (no database required)."""

import sys

import httpx
from google.transit import gtfs_realtime_pb2

from pulseguard.ingestion.transit import _parse_gtfs_rt
from pulseguard.ingestion.weather import _fetch_nws
from pulseguard.ingestion.events import _parse_nyc311_record
from pulseguard.config import get_settings


def main() -> int:
    settings = get_settings()
    errors = []

    try:
        r = httpx.get(settings.gtfs_rt_url, timeout=30)
        r.raise_for_status()
        records = _parse_gtfs_rt(r.content)
        assert len(records) > 0, "No transit records parsed"
        print(f"Transit: OK ({len(records)} records)")
    except Exception as exc:
        errors.append(f"Transit: {exc}")

    try:
        records = _fetch_nws(settings)
        assert len(records) > 0, "No weather records"
        print(f"Weather: OK ({len(records)} records)")
    except Exception as exc:
        errors.append(f"Weather: {exc}")

    try:
        r = httpx.get(
            settings.events_api_url,
            params={"$limit": 10, "$order": "created_date DESC"},
            timeout=60,
        )
        r.raise_for_status()
        parsed = [_parse_nyc311_record(x) for x in r.json()]
        assert len(parsed) > 0, "No events records"
        print(f"Events: OK ({len(parsed)} records)")
    except Exception as exc:
        errors.append(f"Events: {exc}")

    if errors:
        for e in errors:
            print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
