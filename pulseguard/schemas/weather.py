from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0.0"


class WeatherObservation(BaseModel):
    location: str = Field(..., min_length=1)
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    conditions: Optional[str] = None
    observed_at: datetime


class WeatherBatch(BaseModel):
    schema_version: str = SCHEMA_VERSION
    observations: list[WeatherObservation]
