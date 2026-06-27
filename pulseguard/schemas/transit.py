from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


SCHEMA_VERSION = "1.0.0"


class TransitPosition(BaseModel):
    vehicle_id: str = Field(..., min_length=1)
    route_id: Optional[str] = None
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    position_timestamp: datetime

    @field_validator("position_timestamp", mode="before")
    @classmethod
    def parse_timestamp(cls, v):
        if isinstance(v, (int, float)):
            return datetime.utcfromtimestamp(v)
        return v


class TransitBatch(BaseModel):
    schema_version: str = SCHEMA_VERSION
    positions: list[TransitPosition]
