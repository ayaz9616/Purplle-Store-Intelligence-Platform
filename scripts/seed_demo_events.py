"""
Demo data seeding utility.

Triggers deterministic demo data generation through the running API
to populate the dashboard with representative analytics data.
"""
from __future__ import annotations

import os

import httpx


def main() -> int:
    api_base = os.environ.get("API_BASE_URL", "http://localhost:8000")
    response = httpx.post(f"{api_base}/admin/seed-demo", timeout=30)
    response.raise_for_status()
    print(response.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
