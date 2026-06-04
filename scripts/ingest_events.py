"""
Event ingestion utility.

Reads structured events from a JSONL file and submits them to the
API ingestion endpoint in batches, enabling bulk loading of pipeline
outputs into the analytics platform.
"""
import argparse
import asyncio
import json
from pathlib import Path

import httpx


API_BASE_URL = "http://localhost:8000"
INGEST_URL = f"{API_BASE_URL}/events/ingest"
BATCH_SIZE = 500


async def ingest_file(file_path: Path):
    if not file_path.exists():
        print(f"Error: File not found at {file_path}")
        return

    async with httpx.AsyncClient(timeout=30.0) as client:
        batch = []
        line_num = 0
        with file_path.open("r") as f:
            for line in f:
                line_num += 1
                try:
                    event_data = json.loads(line)
                    batch.append(event_data)
                except json.JSONDecodeError:
                    print(f"Warning: Skipping malformed JSON on line {line_num}")
                    continue

                if len(batch) >= BATCH_SIZE:
                    await post_batch(client, batch)
                    batch = []

            if batch:
                await post_batch(client, batch)


async def post_batch(client: httpx.AsyncClient, batch: list[dict]):
    try:
        response = await client.post(INGEST_URL, json={"events": batch})
        response.raise_for_status()
        print(f"Successfully ingested batch of {len(batch)} events. Response: {response.json()}")
    except httpx.RequestError as e:
        print(f"Error sending batch to API: {e}")
    except httpx.HTTPStatusError as e:
        print(f"API returned an error: {e.response.status_code} {e.response.text}")


async def main():
    parser = argparse.ArgumentParser(description="Ingest events from a JSONL file.")
    parser.add_argument("--file", default="data/events.jsonl", help="Path to events JSONL file")
    args = parser.parse_args()

    events_file = Path(args.file)
    await ingest_file(events_file)


if __name__ == "__main__":
    asyncio.run(main())
