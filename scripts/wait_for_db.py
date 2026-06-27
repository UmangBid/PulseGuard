"""Wait for PostgreSQL to be ready before starting dependent services."""

import sys
import time

import psycopg2

from pulseguard.config import get_settings


def main() -> int:
    settings = get_settings()
    max_attempts = 30
    for attempt in range(1, max_attempts + 1):
        try:
            conn = psycopg2.connect(
                host=settings.postgres_host,
                port=settings.postgres_port,
                user=settings.postgres_user,
                password=settings.postgres_password,
                dbname=settings.postgres_db,
            )
            conn.close()
            return 0
        except psycopg2.OperationalError:
            time.sleep(2)
    return 1


if __name__ == "__main__":
    sys.exit(main())
