"""Load test: fixed concurrency against primary read endpoints and one write path. Local single-host measurements.

Usage (stack running on the default ports):
  python3 scripts/load_test.py --base-url http://localhost:8042 --requests 400 --concurrency 10

Each worker uses its own dev token because the rate limiter keys on the bearer token; a single token would
measure the limiter, not the application. Prints p50/p95/p99 latency per endpoint and the error rate.
Requires httpx (pip install httpx). Never run this against a production system.
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import time
import uuid

import httpx

READ_PATHS = ["/v1/risk-events?limit=20", "/v1/graph/snapshots?limit=5", "/v1/dashboard/summary", "/v1/audit-events?limit=20"]


async def _token(client: httpx.AsyncClient, base: str, tenant: str, role: str, subject: str) -> str:
    resp = await client.post(f"{base}/v1/auth/dev-token", json={"subject": subject, "tenant": tenant, "role": role})
    resp.raise_for_status()
    return resp.json()["access_token"]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]


async def run(base: str, requests: int, concurrency: int, tenant: str) -> dict:
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=base, timeout=30.0, limits=limits) as client:
        tokens = [await _token(client, base, tenant, "analyst", f"load-{i}-{uuid.uuid4().hex[:6]}@test.example")
                  for i in range(concurrency)]
        risk = (await client.get("/v1/risk-events?limit=100", headers={"authorization": f"Bearer {tokens[0]}"})).json()
        risk_ids = [i["id"] for i in risk.get("items", []) if "Fire notice" in i["title"]] or [risk["items"][0]["id"]]
        jobs = []
        for n in range(requests):
            worker = n % concurrency
            if n % 10 == 9:  # 1 in 10 requests is the write path (workflow run), the rest are reads
                jobs.append(("POST /v1/workflows/runs", worker, "write", risk_ids[n % len(risk_ids)]))
            else:
                jobs.append(("GET " + READ_PATHS[n % len(READ_PATHS)], worker, "read", READ_PATHS[n % len(READ_PATHS)]))
        samples: dict[str, list[float]] = {}
        codes: dict[str, dict[int, int]] = {}
        errors = 0
        semaphore = asyncio.Semaphore(concurrency)

        async def one(label, worker, kind, arg):
            nonlocal errors
            headers = {"authorization": f"Bearer {tokens[worker]}"}
            async with semaphore:
                started = time.perf_counter()
                try:
                    if kind == "read":
                        resp = await client.get(arg, headers=headers)
                    else:
                        resp = await client.post("/v1/workflows/runs", headers=headers, json={"risk_event_id": arg})
                    status = resp.status_code
                except httpx.HTTPError:
                    status = 0
                elapsed = (time.perf_counter() - started) * 1000
            samples.setdefault(label, []).append(elapsed)
            codes.setdefault(label, {})
            codes[label][status] = codes[label].get(status, 0) + 1
            if status == 0 or status >= 500:
                errors += 1

        started = time.perf_counter()
        await asyncio.gather(*(one(*j) for j in jobs))
        wall = time.perf_counter() - started

    all_ms = [ms for v in samples.values() for ms in v]
    return {
        "requests": requests, "concurrency": concurrency, "wall_seconds": round(wall, 2),
        "throughput_rps": round(requests / wall, 1),
        "overall": {"p50_ms": round(_percentile(all_ms, 50), 1), "p95_ms": round(_percentile(all_ms, 95), 1),
                    "p99_ms": round(_percentile(all_ms, 99), 1), "mean_ms": round(statistics.mean(all_ms), 1)},
        "error_rate": round(errors / requests, 4),
        "per_endpoint": {k: {"count": len(v), "p50_ms": round(_percentile(v, 50), 1),
                             "p95_ms": round(_percentile(v, 95), 1), "status_counts": codes[k]}
                         for k, v in samples.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8042")
    parser.add_argument("--requests", type=int, default=400)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--tenant", default="acme-manufacturing")
    args = parser.parse_args()
    result = asyncio.run(run(args.base_url, args.requests, args.concurrency, args.tenant))
    import json
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
