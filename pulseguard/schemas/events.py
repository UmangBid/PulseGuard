from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0.0"


class CityEvent(BaseModel):
    event_id: str = Field(..., min_length=1)
    category: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    created_date: Optional[datetime] = None


class EventsBatch(BaseModel):
    schema_version: str = SCHEMA_VERSION
    events: list[CityEvent]
