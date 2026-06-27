# PulseGuard - Self-Healing Data SLA Monitor

PulseGuard is an SLA-driven observability layer for a multi-source data pipeline. It ingests from three unreliable public data sources, enforces freshness/completeness/schema-stability SLAs, and when breaches occur an automated triage system diagnoses root causes and writes incident reports.

## Architecture

```
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  GTFS-RT Transit│  │   NWS Weather   │  │   NYC 311 Feed  │
│  (45s schedule) │  │ (hourly schedule)│  │ (daily schedule)│
└────────┬────────┘  └────────┬────────┘  └────────┬────────┘
         │                    │                    │
         └────────────────────┼────────────────────┘
                              ▼
                    ┌──────────────────┐
                    │ Ingestion Service│
                    │ Pydantic validate│
                    └────────┬─────────┘
                             ▼
                    ┌──────────────────┐
                    │   PostgreSQL     │
                    │ (all logs/data)  │
                    └────────┬─────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
     ┌────────────┐  ┌────────────┐  ┌────────────┐
     │ SLA Engine │  │Triage Agent│  │ Streamlit  │
     │ (5 min)    │  │ (on breach)│  │ Dashboard  │
     └────────────┘  └────────────┘  └────────────┘
```

### Data Sources

| Source | Feed | Schedule | Freshness SLA |
|--------|------|----------|---------------|
| Transit | MBTA GTFS-RT vehicle positions | ~45 sec | 5 min |
| Weather | NWS gridpoint forecast (Portland) | hourly | 90 min |
| Events | NYC 311 open data (Socrata) | daily | 36 hrs |

### SLA Types (per dataset)

- **Freshness** - max age of latest record vs threshold
- **Completeness** - % of expected records in last successful ingestion
- **Schema stability** - Pydantic schema version match + zero validation errors

### Logging (all in PostgreSQL)

- `ingestion_logs` - source, timing, record count, success/failure, validation errors
- `sla_evaluations` - dataset, SLA type, threshold, observed value, pass/fail
- `triage_logs` + `incidents` - breach context, system output, parsed incident

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Configuration for automated triage system

### Setup

```bash
# 1. Clone / enter project directory
cd Pulseguard

# 2. Create environment file
cp .env.example .env

# 3. Edit .env - set at minimum:
#    GOOGLE_API_KEY=... with LLM_PROVIDER=gemini   (default)
#    or OPENAI_API_KEY=sk-... / ANTHROPIC_API_KEY with LLM_PROVIDER=openai|anthropic

# 4. Start everything
docker compose up --build
```

### Access

- **Dashboard:** http://localhost:8501
- **PostgreSQL:** localhost:5432 (user/pass/db: `pulseguard`)

Services start automatically:
1. Postgres initializes schema
2. Ingestion runs transit (45s), weather (1hr), events (24hr) on independent schedules
3. SLA evaluator runs every 5 minutes
4. Triage agent polls for new breaches every 60 seconds
5. Streamlit dashboard serves live status

## Project Structure

```
Pulseguard/
├── docker-compose.yml      # All services
├── Dockerfile
├── requirements.txt
├── .env.example
├── sql/init.sql            # Postgres schema
├── pulseguard/
│   ├── config.py           # Settings from .env
│   ├── db/                 # Connection + Postgres logging
│   ├── schemas/            # Pydantic models (versioned)
│   ├── ingestion/          # Transit, weather, events ingestors
│   ├── sla/                # SLA engine + thresholds
│   └── triage/             # LLM incident triage agent
├── services/
│   ├── ingest_runner.py    # Scheduled ingestion (Prefect tasks)
│   ├── sla_runner.py       # SLA evaluation scheduler
│   └── triage_runner.py    # Breach triage scheduler
├── dashboard/
│   └── app.py              # Streamlit UI
└── scripts/
    └── wait_for_db.py      # Startup health check
```

## Testing SLA Breaches

Breaches are detected from **real data**, not fabricated metrics:

1. **Stop ingestion** temporarily: `docker compose stop ingestion` - transit freshness will breach within 5 minutes
2. **Rate limiting**: repeated rapid calls to NWS may trigger HTTP errors logged as ingestion failures
3. **Schema drift**: modify a Pydantic schema version in code without updating `schema_versions` table

When a breach is detected, the triage agent automatically pulls recent ingestion/SLA logs and generates an incident report (requires valid configuration).

## Configuration

Key environment variables (see `.env.example`):

| Variable | Description |
|----------|-------------|
| `GOOGLE_API_KEY` | Google AI key for triage (default provider) |
| `GEMINI_MODEL` | Gemini model name (default: `gemini-2.0-flash`) |
| `OPENAI_API_KEY` | OpenAI key for triage |
| `ANTHROPIC_API_KEY` | Anthropic key for triage |
| `LLM_PROVIDER` | `gemini`, `openai`, or `anthropic` |
| `GTFS_RT_URL` | GTFS-RT protobuf feed URL |
| `EVENTS_API_URL` | City 311 / open events JSON endpoint |
| `TRANSIT_EXPECTED_MIN_RECORDS` | Baseline for completeness SLA |

## Local Development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env

# Start Postgres separately, set POSTGRES_HOST=localhost
python services/ingest_runner.py   # terminal 1
python services/sla_runner.py      # terminal 2
python services/triage_runner.py   # terminal 3
streamlit run dashboard/app.py     # terminal 4
```

## Phases Completed

- [x] Phase 1 - Ingestion + Schema Validation
- [x] Phase 2 - SLA Engine
- [x] Phase 3 - Triage Agent
- [x] Phase 4 - Streamlit Dashboard
- [ ] Phase 5 - Query profiler (stretch, not implemented)

## License

MIT
