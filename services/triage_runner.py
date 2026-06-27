import time

from prefect import flow, task

from pulseguard.triage.agent import triage_pending_breaches


@task(name="triage-breaches")
def task_triage_breaches():
    return triage_pending_breaches()


@flow(name="pulseguard-triage")
def triage_flow():
    return task_triage_breaches()


def run_scheduler(interval_seconds: int = 60):
    while True:
        try:
            triage_pending_breaches()
        except Exception:
            pass
        time.sleep(interval_seconds)


if __name__ == "__main__":
    try:
        triage_pending_breaches()
    except Exception:
        pass
    run_scheduler()
