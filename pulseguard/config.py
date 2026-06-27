from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "pulseguard"
    postgres_password: str = "pulseguard"
    postgres_db: str = "pulseguard"

    gtfs_rt_url: str = "https://cdn.mbta.com/realtime/VehiclePositions.pb"
    weather_provider: str = "nws"
    nws_user_agent: str = "PulseGuard/1.0 (contact@example.com)"
    nws_gridpoint_url: str = "https://api.weather.gov/gridpoints/PQR/112,73/forecast"
    openweathermap_api_key: str = ""
    openweathermap_lat: float = 45.5152
    openweathermap_lon: float = -122.6784
    events_api_url: str = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"

    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-20241022"
    google_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    transit_expected_min_records: int = 50
    weather_expected_min_records: int = 1
    events_expected_min_records: int = 100

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
