import json
import re
from typing import Any

from sqlalchemy import text

from pulseguard.config import get_settings
from pulseguard.db.connection import get_session
from pulseguard.db.logger import log_triage

VALID_CATEGORIES = {
    "source_outage",
    "schema_drift",
    "rate_limiting",
    "pipeline_bug",
    "unknown",
}


def _gather_context(dataset: str, breach: dict[str, Any]) -> str:
    with get_session() as session:
        ingestion_logs = session.execute(
            text("""
                SELECT source, started_at, finished_at, record_count, success,
                       validation_errors, schema_version, error_message
                FROM ingestion_logs
                WHERE source = :source
                ORDER BY started_at DESC LIMIT 5
            """),
            {"source": dataset},
        ).mappings().all()

        sla_history = session.execute(
            text("""
                SELECT sla_type, threshold, observed_value, passed, evaluated_at, metadata
                FROM sla_evaluations
                WHERE dataset = :dataset
                ORDER BY evaluated_at DESC LIMIT 10
            """),
            {"dataset": dataset},
        ).mappings().all()

    context = {
        "dataset": dataset,
        "breach": {
            "sla_type": breach.get("sla_type"),
            "threshold": float(breach.get("threshold", 0)),
            "observed_value": float(breach.get("observed_value", 0)),
            "evaluated_at": str(breach.get("evaluated_at")),
            "metadata": breach.get("metadata"),
        },
        "recent_ingestion_logs": [dict(row) for row in ingestion_logs],
        "recent_sla_evaluations": [dict(row) for row in sla_history],
    }

    def _serialize(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        return str(obj)

    return json.dumps(context, default=_serialize, indent=2)


def _call_llm(prompt: str) -> str:
    settings = get_settings()
    system = (
        "You are a data pipeline incident triage agent for PulseGuard. "
        "Analyze SLA breaches and produce a structured JSON response with keys: "
        "category (one of: source_outage, schema_drift, rate_limiting, pipeline_bug, unknown), "
        "summary (2-3 sentences), suggested_action (concrete next step), "
        "confidence (0.0-1.0). Respond with JSON only."
    )

    provider = settings.llm_provider.lower()

    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for triage")
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        message = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    if provider == "gemini":
        if not settings.google_api_key:
            raise ValueError("GOOGLE_API_KEY is required for triage")
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.google_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=f"{system}\n\n{prompt}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )
        return response.text or "{}"

    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is required for triage")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content or "{}"


def _parse_incident(raw: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    payload = json.loads(match.group() if match else raw)
    category = payload.get("category", "unknown")
    if category not in VALID_CATEGORIES:
        category = "unknown"
    return {
        "category": category,
        "summary": payload.get("summary", "No summary provided."),
        "suggested_action": payload.get("suggested_action", "Investigate manually."),
        "confidence": float(payload.get("confidence", 0.5)),
    }


def triage_breach(breach: dict[str, Any]) -> dict[str, Any]:
    dataset = breach["dataset"]
    breach_id = breach["id"]
    prompt_context = _gather_context(dataset, breach)

    prompt = (
        f"An SLA breach was detected for the '{dataset}' dataset.\n\n"
        f"Context:\n{prompt_context}\n\n"
        "Diagnose the root cause and suggest remediation."
    )

    try:
        raw_output = _call_llm(prompt)
        parsed = _parse_incident(raw_output)
        log_triage(
            breach_evaluation_id=breach_id,
            dataset=dataset,
            prompt_context=prompt_context,
            raw_model_output=raw_output,
            parsed_incident=parsed,
            success=True,
        )
        return {"success": True, "incident": parsed}

    except Exception as exc:
        log_triage(
            breach_evaluation_id=breach_id,
            dataset=dataset,
            prompt_context=prompt_context,
            raw_model_output="",
            parsed_incident=None,
            success=False,
            error_message=str(exc),
        )
        return {"success": False, "error": str(exc)}


def triage_pending_breaches() -> list[dict[str, Any]]:
    from pulseguard.sla.engine import get_recent_breaches

    breaches = get_recent_breaches(since_minutes=30)
    results = []
    for breach in breaches:
        results.append(triage_breach(breach))
    return results
