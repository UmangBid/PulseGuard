import time

from prefect import flow, task

from pulseguard.sla.engine import evaluate_all_slas


@task(name="evaluate-slas")
def task_evaluate_slas():
    return evaluate_all_slas()


@flow(name="pulseguard-sla-evaluation")
def sla_flow():
    return task_evaluate_slas()


def run_scheduler(interval_seconds: int = 300):
    while True:
        try:
            evaluate_all_slas()
        except Exception:
            pass
        time.sleep(interval_seconds)


def _run_once_then_schedule(interval_seconds: int = 300):
    try:
        evaluate_all_slas()
    except Exception:
        pass
    run_scheduler(interval_seconds)


if __name__ == "__main__":
    _run_once_then_schedule()
