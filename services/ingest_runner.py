import time

from prefect import flow, task

from pulseguard.ingestion.events import ingest_events
from pulseguard.ingestion.transit import ingest_transit
from pulseguard.ingestion.weather import ingest_weather


@task(name="ingest-transit", retries=2, retry_delay_seconds=30)
def task_ingest_transit():
    return ingest_transit()


@task(name="ingest-weather", retries=2, retry_delay_seconds=60)
def task_ingest_weather():
    return ingest_weather()


@task(name="ingest-events", retries=2, retry_delay_seconds=120)
def task_ingest_events():
    return ingest_events()


@flow(name="pulseguard-ingestion")
def ingestion_flow():
    task_ingest_transit()
    task_ingest_weather()
    task_ingest_events()


def run_scheduler():
    """Run ingestion on independent schedules using simple interval loops."""
    schedules = {
        "transit": (ingest_transit, 45),
        "weather": (ingest_weather, 3600),
        "events": (ingest_events, 86400),
    }
    last_run = {name: 0.0 for name in schedules}

    # Run all sources immediately on startup
    for name, (fn, _) in schedules.items():
        try:
            fn()
        except Exception:
            pass
        last_run[name] = time.time()

    while True:
        now = time.time()
        for name, (fn, interval) in schedules.items():
            if now - last_run[name] >= interval:
                try:
                    fn()
                except Exception:
                    pass
                last_run[name] = now
        time.sleep(10)


if __name__ == "__main__":
    run_scheduler()
