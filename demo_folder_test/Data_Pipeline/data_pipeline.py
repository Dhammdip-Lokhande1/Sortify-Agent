"""
data_pipeline.py — IngestBot ETL Pipeline
Project: DataFlow v2 (internal data engineering project)

Reads raw event logs from /data/raw/, normalizes them,
and writes clean Parquet files to /data/processed/.
"""

import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
SCHEMA_VERSION = "2.1.0"


def read_raw_events(source_path: Path) -> Iterator[dict]:
    """Stream raw NDJSON event log line by line."""
    with open(source_path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                print(f"[WARN] Skipping malformed line {line_no}: {e}")


def normalize_event(raw: dict) -> dict:
    """Normalize a raw event dict to the IngestBot v2 schema."""
    ts_raw = raw.get("timestamp") or raw.get("ts") or raw.get("created_at")
    if isinstance(ts_raw, (int, float)):
        ts = datetime.fromtimestamp(ts_raw, tz=timezone.utc).isoformat()
    else:
        ts = str(ts_raw)

    event_id = raw.get("id") or hashlib.sha256(
        json.dumps(raw, sort_keys=True).encode()
    ).hexdigest()[:16]

    return {
        "schema_version": SCHEMA_VERSION,
        "event_id": event_id,
        "event_type": raw.get("event") or raw.get("type") or "unknown",
        "user_id": raw.get("user_id") or raw.get("uid"),
        "session_id": raw.get("session_id") or raw.get("sid"),
        "timestamp": ts,
        "properties": {
            k: v for k, v in raw.items()
            if k not in ("timestamp", "ts", "created_at", "id", "event", "type", "user_id", "uid", "session_id", "sid")
        },
    }


def run_pipeline(source_file: str):
    """Run the full ETL for a single source file."""
    src = RAW_DIR / source_file
    dest = PROCESSED_DIR / source_file.replace(".ndjson", ".parquet")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    events = []
    for raw in read_raw_events(src):
        events.append(normalize_event(raw))

    # Write as JSON (swap for pyarrow.parquet.write_table in production)
    dest_json = dest.with_suffix(".json")
    with open(dest_json, "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2)

    print(f"[INFO] Processed {len(events)} events → {dest_json}")
    return events


if __name__ == "__main__":
    for ndjson_file in RAW_DIR.glob("*.ndjson"):
        run_pipeline(ndjson_file.name)
