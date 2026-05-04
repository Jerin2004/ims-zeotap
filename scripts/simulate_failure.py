#!/usr/bin/env python3
"""
Failure Simulation Script
Simulates: RDBMS outage followed by MCP Host failure.
Sends signals in high volume to trigger Work Item creation via debouncing.

Usage:
    python scripts/simulate_failure.py [--host http://localhost:8000]
"""

import asyncio
import argparse
import json
import time
import sys
from datetime import datetime, timezone

try:
    import httpx
except ImportError:
    print("Install httpx: pip install httpx")
    sys.exit(1)


BASE_URL = "http://localhost:8000"
BULK_ENDPOINT = "/api/v1/signals/bulk"
SINGLE_ENDPOINT = "/api/v1/signals/"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


SCENARIOS = {
    "rdbms_outage": {
        "component_id": "RDBMS_PRIMARY_01",
        "component_type": "RDBMS",
        "error_code": "CONNECTION_REFUSED",
        "message": "PostgreSQL primary node not accepting connections",
        "severity": "CRITICAL",
    },
    "mcp_failure": {
        "component_id": "MCP_HOST_EAST_01",
        "component_type": "MCP",
        "error_code": "HOST_UNREACHABLE",
        "message": "MCP host east-01 not responding to health checks",
        "severity": "ERROR",
    },
    "cache_spike": {
        "component_id": "CACHE_CLUSTER_01",
        "component_type": "CACHE",
        "error_code": "CACHE_MISS_SPIKE",
        "message": "Redis cache hit rate dropped below 20%",
        "severity": "WARNING",
    },
    "api_degradation": {
        "component_id": "API_GATEWAY_PROD",
        "component_type": "API",
        "error_code": "LATENCY_SPIKE",
        "message": "P99 API latency exceeded 5000ms threshold",
        "severity": "ERROR",
    },
    "queue_backlog": {
        "component_id": "QUEUE_ORDERS_ASYNC",
        "component_type": "QUEUE",
        "error_code": "CONSUMER_LAG",
        "message": "Order processing queue lag exceeds 10,000 messages",
        "severity": "ERROR",
    },
}


async def send_bulk(client: httpx.AsyncClient, scenario_key: str, count: int, batch_size: int = 50):
    """Send `count` signals for a scenario in batches."""
    base = SCENARIOS[scenario_key]
    sent = 0
    errors = 0

    while sent < count:
        batch_count = min(batch_size, count - sent)
        signals = []
        for _ in range(batch_count):
            signals.append({**base, "timestamp": now_iso(), "metadata": {"sim": True, "run_id": int(time.time())}})

        try:
            resp = await client.post(
                f"{BASE_URL}{BULK_ENDPOINT}",
                json={"signals": signals},
                timeout=10.0,
            )
            if resp.status_code == 202:
                data = resp.json()
                sent += data.get("accepted", batch_count)
            elif resp.status_code == 429:
                print(f"  Rate limited — sleeping 1s")
                await asyncio.sleep(1)
                continue
            else:
                print(f"  Unexpected response {resp.status_code}: {resp.text[:100]}")
                errors += 1
        except Exception as e:
            print(f"  Request error: {e}")
            errors += 1

        await asyncio.sleep(0.05)

    return sent, errors


async def run_simulation(base_url: str):
    global BASE_URL
    BASE_URL = base_url

    print("=" * 60)
    print("IMS Failure Simulation")
    print("=" * 60)

    async with httpx.AsyncClient() as client:

        # ── Phase 1: RDBMS outage ─────────────────────────────────────
        print("\n[Phase 1] Simulating RDBMS primary outage...")
        print("  Sending 150 signals for RDBMS_PRIMARY_01 (threshold: 100)")
        sent, errs = await send_bulk(client, "rdbms_outage", count=150, batch_size=50)
        print(f"  ✓ {sent} signals sent, {errs} errors")
        print("  → P0 Work Item should be created after 100 signals")

        await asyncio.sleep(2)

        # ── Phase 2: Cache miss spike (cascading) ─────────────────────
        print("\n[Phase 2] Simulating cache miss spike (DB fallback causing load)...")
        sent, errs = await send_bulk(client, "cache_spike", count=120, batch_size=40)
        print(f"  ✓ {sent} signals sent, {errs} errors")

        await asyncio.sleep(1)

        # ── Phase 3: MCP Host failure ─────────────────────────────────
        print("\n[Phase 3] Simulating MCP Host east-01 failure...")
        sent, errs = await send_bulk(client, "mcp_failure", count=110, batch_size=50)
        print(f"  ✓ {sent} signals sent, {errs} errors")

        await asyncio.sleep(1)

        # ── Phase 4: API degradation ──────────────────────────────────
        print("\n[Phase 4] Simulating API Gateway latency spike...")
        sent, errs = await send_bulk(client, "api_degradation", count=100, batch_size=50)
        print(f"  ✓ {sent} signals sent, {errs} errors")

        await asyncio.sleep(1)

        # ── Phase 5: Queue backlog ─────────────────────────────────────
        print("\n[Phase 5] Simulating async queue consumer lag...")
        sent, errs = await send_bulk(client, "queue_backlog", count=100, batch_size=50)
        print(f"  ✓ {sent} signals sent, {errs} errors")

        print("\n" + "=" * 60)
        print("Simulation complete. Check the dashboard at http://localhost:3000")
        print("Work items should be visible with P0 (RDBMS), P1 (API/MCP/Queue), P2 (Cache)")
        print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="IMS Failure Simulation")
    parser.add_argument("--host", default="http://localhost:8000", help="Backend base URL")
    args = parser.parse_args()
    asyncio.run(run_simulation(args.host))
