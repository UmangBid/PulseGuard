import json
from datetime import datetime
from typing import Any

from sqlalchemy import text

from pulseguard.db.connection import get_session


def log_ingestion(
    source: str,
    started_at: datetime,
    finished_at: datetime | None,
    record_count: int,
    success: bool,
    validation_errors: list[dict[str, Any]] | None = None,
    schema_version: str | None = None,
    error_message: str | None = None,
) -> int:
    with get_session() as session:
        result = session.execute(
            text("""
                INSERT INTO ingestion_logs
                    (source, started_at, finished_at, record_count, success,
                     validation_errors, schema_version, error_message)
                VALUES
                    (:source, :started_at, :finished_at, :record_count, :success,
                     CAST(:validation_errors AS jsonb), :schema_version, :error_message)
                RETURNING id
            """),
            {
                "source": source,
                "started_at": started_at,
                "finished_at": finished_at,
                "record_count": record_count,
                "success": success,
                "validation_errors": json.dumps(validation_errors or []),
                "schema_version": schema_version,
                "error_message": error_message,
            },
        )
        return result.scalar_one()


def log_sla_evaluation(
    dataset: str,
    sla_type: str,
    threshold: float,
    observed_value: float,
    passed: bool,
    metadata: dict[str, Any] | None = None,
    evaluated_at: datetime | None = None,
) -> int:
    with get_session() as session:
        result = session.execute(
            text("""
                INSERT INTO sla_evaluations
                    (dataset, sla_type, threshold, observed_value, passed, evaluated_at, metadata)
                VALUES
                    (:dataset, :sla_type, :threshold, :observed_value, :passed,
                     COALESCE(:evaluated_at, NOW()), CAST(:metadata AS jsonb))
                RETURNING id
            """),
            {
                "dataset": dataset,
                "sla_type": sla_type,
                "threshold": threshold,
                "observed_value": observed_value,
                "passed": passed,
                "evaluated_at": evaluated_at,
                "metadata": json.dumps(metadata or {}),
            },
        )
        return result.scalar_one()


def log_triage(
    breach_evaluation_id: int,
    dataset: str,
    prompt_context: str,
    raw_model_output: str,
    parsed_incident: dict[str, Any] | None,
    success: bool,
    error_message: str | None = None,
) -> int:
    with get_session() as session:
        result = session.execute(
            text("""
                INSERT INTO triage_logs
                    (breach_evaluation_id, dataset, prompt_context, raw_model_output,
                     parsed_incident, success, error_message)
                VALUES
                    (:breach_evaluation_id, :dataset, :prompt_context, :raw_model_output,
                     CAST(:parsed_incident AS jsonb), :success, :error_message)
                RETURNING id
            """),
            {
                "breach_evaluation_id": breach_evaluation_id,
                "dataset": dataset,
                "prompt_context": prompt_context,
                "raw_model_output": raw_model_output,
                "parsed_incident": json.dumps(parsed_incident) if parsed_incident else None,
                "success": success,
                "error_message": error_message,
            },
        )
        triage_id = result.scalar_one()

        if success and parsed_incident:
            session.execute(
                text("""
                    INSERT INTO incidents
                        (breach_evaluation_id, dataset, category, summary,
                         suggested_action, confidence, prompt_context, raw_model_output)
                    VALUES
                        (:breach_evaluation_id, :dataset, :category, :summary,
                         :suggested_action, :confidence, :prompt_context, :raw_model_output)
                """),
                {
                    "breach_evaluation_id": breach_evaluation_id,
                    "dataset": dataset,
                    "category": parsed_incident.get("category", "unknown"),
                    "summary": parsed_incident.get("summary", ""),
                    "suggested_action": parsed_incident.get("suggested_action", ""),
                    "confidence": parsed_incident.get("confidence"),
                    "prompt_context": prompt_context,
                    "raw_model_output": raw_model_output,
                },
            )
        return triage_id
