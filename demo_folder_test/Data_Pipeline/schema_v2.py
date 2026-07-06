"""
schema_v2.py — IngestBot event schema definitions
Part of the DataFlow v2 internal ETL infrastructure.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class EventType(str, Enum):
    PAGE_VIEW    = "page_view"
    CLICK        = "click"
    FORM_SUBMIT  = "form_submit"
    API_CALL     = "api_call"
    ERROR        = "error"
    CONVERSION   = "conversion"
    SIGN_UP      = "sign_up"
    LOGIN        = "login"
    LOGOUT       = "logout"
    UNKNOWN      = "unknown"


@dataclass
class NormalizedEvent:
    schema_version: str
    event_id: str
    event_type: str
    timestamp: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    properties: dict[str, Any] = field(default_factory=dict)

    def is_conversion(self) -> bool:
        return self.event_type in (EventType.CONVERSION, EventType.SIGN_UP)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "properties": self.properties,
        }


@dataclass
class PipelineConfig:
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    schema_version: str = "2.1.0"
    batch_size: int = 1000
    skip_malformed: bool = True
    output_format: str = "parquet"  # "parquet" | "json"
