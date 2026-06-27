from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from pulseguard.config import get_settings
from pulseguard.db.connection import get_session
from pulseguard.db.logger import log_sla_evaluation
from pulseguard.sla.config import DATASET_TABLES, EXPECTED_RECORDS, SLA_CONFIG


def _minutes_since(ts: datetime | None) -> float:
    if ts is None:
        return float("inf")
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - ts
    return delta.total_seconds() / 60.0


def evaluate_freshness(dataset: str) -> dict[str, Any]:
    config = SLA_CONFIG[dataset]

    if dataset in ("events", "weather"):
        with get_session() as session:
            result = session.execute(
                text("""
                    SELECT finished_at AS latest FROM ingestion_logs
                    WHERE source = :source AND success = true
                    ORDER BY finished_at DESC LIMIT 1
                """),
                {"source": dataset},
            ).mappings().first()
        latest = result["latest"] if result else None
    else:
        table, ts_col = DATASET_TABLES[dataset]
        with get_session() as session:
            result = session.execute(
                text(f"SELECT MAX({ts_col}) AS latest FROM {table}")
            ).mappings().first()
        latest = result["latest"] if result else None

    observed = _minutes_since(latest)
    passed = observed <= config.freshness_minutes

    eval_id = log_sla_evaluation(
        dataset=dataset,
        sla_type="freshness",
        threshold=config.freshness_minutes,
        observed_value=observed if observed != float("inf") else -1,
        passed=passed,
        metadata={"latest_timestamp": latest.isoformat() if latest else None},
    )
    return {"id": eval_id, "passed": passed, "observed": observed}


def evaluate_completeness(dataset: str) -> dict[str, Any]:
    config = SLA_CONFIG[dataset]
    settings = get_settings()
    expected_attr = EXPECTED_RECORDS[dataset]
    expected = getattr(settings, expected_attr)

    with get_session() as session:
        result = session.execute(
            text("""
                SELECT record_count FROM ingestion_logs
                WHERE source = :source AND success = true
                ORDER BY started_at DESC LIMIT 1
            """),
            {"source": dataset},
        ).mappings().first()

    actual = result["record_count"] if result and result["record_count"] else 0
    observed_pct = (actual / expected * 100) if expected > 0 else 0
    passed = observed_pct >= config.completeness_pct

    eval_id = log_sla_evaluation(
        dataset=dataset,
        sla_type="completeness",
        threshold=config.completeness_pct,
        observed_value=observed_pct,
        passed=passed,
        metadata={"actual_records": actual, "expected_records": expected},
    )
    return {"id": eval_id, "passed": passed, "observed": observed_pct}


def evaluate_schema_stability(dataset: str) -> dict[str, Any]:
    config = SLA_CONFIG[dataset]

    with get_session() as session:
        result = session.execute(
            text("""
                SELECT schema_version, validation_errors, success
                FROM ingestion_logs
                WHERE source = :source
                ORDER BY started_at DESC LIMIT 1
            """),
            {"source": dataset},
        ).mappings().first()

    if not result:
        observed = 0.0
        passed = False
        metadata = {"reason": "no_ingestion_logs"}
    else:
        version_match = result["schema_version"] == config.schema_version
        errors = result["validation_errors"]
        has_errors = bool(errors) and errors != "[]" and errors != []
        passed = version_match and result["success"] and not has_errors
        observed = 100.0 if passed else 0.0
        metadata = {
            "schema_version": result["schema_version"],
            "expected_version": config.schema_version,
            "has_validation_errors": has_errors,
        }

    eval_id = log_sla_evaluation(
        dataset=dataset,
        sla_type="schema_stability",
        threshold=100.0,
        observed_value=observed,
        passed=passed,
        metadata=metadata,
    )
    return {"id": eval_id, "passed": passed, "observed": observed}


def _has_ingestion_data(dataset: str) -> bool:
    """Return True if at least one successful ingestion exists for this dataset."""
    with get_session() as session:
        result = session.execute(
            text("SELECT 1 FROM ingestion_logs WHERE source = :source AND success = true LIMIT 1"),
            {"source": dataset},
        ).first()
    return result is not None


def evaluate_all_slas() -> list[dict[str, Any]]:
    results = []
    for dataset in SLA_CONFIG:
        if not _has_ingestion_data(dataset):
            continue
        for evaluator in (evaluate_freshness, evaluate_completeness, evaluate_schema_stability):
            result = evaluator(dataset)
            results.append({"dataset": dataset, "sla_type": evaluator.__name__.replace("evaluate_", ""), **result})
    return results


def get_recent_breaches(since_minutes: int = 10) -> list[dict[str, Any]]:
    with get_session() as session:
        rows = session.execute(
            text("""
                SELECT e.* FROM sla_evaluations e
                WHERE e.passed = false
                  AND e.evaluated_at >= NOW() - INTERVAL '1 minute' * :minutes
                  AND NOT EXISTS (
                      SELECT 1 FROM triage_logs t
                      WHERE t.breach_evaluation_id = e.id
                        AND t.success = true
                  )
                ORDER BY e.evaluated_at DESC
            """),
            {"minutes": since_minutes},
        ).mappings().all()
    return [dict(row) for row in rows]
