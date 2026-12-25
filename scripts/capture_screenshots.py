#!/usr/bin/env python3
"""Drive the RUNNING stack (docker compose) with Playwright (Chromium) and write PNGs to docs/screenshots/.

Steps:
  1. Use the API (synthetic fixtures only) to produce real state: run the primary workflow for the supplier fire
     notice, request approval, approve as a procurement manager, and submit through the approval gate.
  2. Open each screen in the web app as the procurement manager and capture a full-page PNG.

Usage (stack must be healthy first):
  python3 scripts/capture_screenshots.py --web http://localhost:3042 --api http://localhost:8042
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from urllib import error, request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"

SHOTS = [
    ("01-dashboard", "/", "Dashboard"),
    ("02-graph-explorer", "/graph", "Graph Explorer"),
    ("03-risk-workflow", "/risk", "Risk Events & Workflow"),
    ("04-impact-scenarios", "/impact", "Impact & Scenarios"),
    ("05-approval-gate", "/approvals", "Approvals & Gate"),
    ("06-mitigations", "/mitigations", "Mitigations"),
    ("07-audit", "/audit", "Audit"),
    ("08-ingestion-search", "/ingestion", "Ingestion & Search"),
    ("09-kb-term-glossary", "/kb/glossary", "Term glossary"),
    ("10-kb-about-project", "/kb/about", "About this Project"),
    ("11-kb-tools-frameworks", "/kb/tools", "Tools & Frameworks"),
    ("12-kb-explain-code", "/kb/code", "Explain the Code"),
    ("13-kb-api-reference", "/kb/api", "API Reference"),
    ("14-kb-check-understanding", "/kb/check", "Check My Understanding"),
]


def call(method: str, url: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(url, data=data, method=method, headers={"content-type": "application/json", **(headers or {})})
    try:
        with request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def token(api: str, role: str, subject: str) -> str:
    status, body = call("POST", f"{api}/v1/auth/dev-token",
                        {"subject": subject, "tenant": "acme-manufacturing", "role": role})
    assert status == 200, body
    return body["access_token"]


def prepare_state(api: str) -> None:
    analyst = token(api, "analyst", "analyst@acme.example")
    manager = token(api, "procurement_manager", "manager@acme.example")
    auth_a = {"authorization": f"Bearer {analyst}"}
    auth_m = {"authorization": f"Bearer {manager}"}
    _, risks = call("GET", f"{api}/v1/risk-events?limit=100", headers=auth_a)
    fire = next(r for r in risks["items"] if "Fire notice" in r["title"])
    _, run = call("POST", f"{api}/v1/workflows/runs", {"risk_event_id": fire["id"]}, auth_a)
    print(f"workflow run {run['status']} with {len(run['state'].get('proposal_ids', []))} proposal(s)")
    for pid in run["state"].get("proposal_ids", [])[:1]:
        _, appr = call("POST", f"{api}/v1/approvals", {"proposal_id": pid, "reason": "Screenshot demo approval"}, auth_a)
        _, decided = call("POST", f"{api}/v1/approvals/{appr['id']}/decision",
                          {"decision": "approve", "reason": "Reviewed against supplier notice"}, auth_m)
        status, sub = call("POST", f"{api}/v1/mitigations/{pid}/submit", None, {
            **auth_m, "Idempotency-Key": f"shot-{uuid.uuid4().hex[:12]}",
            "X-Approval-Id": appr["id"], "X-Approval-Token": decided["approval_token"]})
        print(f"submit through approval gate -> HTTP {status} {sub.get('status')}")


def capture(web: str, out_dir: Path) -> list[str]:
    written: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1)
        page.goto(f"{web}/", wait_until="networkidle")
        page.select_option("#role-select", "procurement_manager")
        page.wait_for_function("() => document.querySelector('[role=status]')?.textContent?.includes('Demo token ready')",
                               timeout=15000)
        for slug, path, heading in SHOTS:
            page.goto(f"{web}{path}", wait_until="networkidle")
            page.wait_for_timeout(1200)  # let CSS entrance animations settle
            target = out_dir / f"{slug}.png"
            page.screenshot(path=str(target), full_page=True)
            written.append(target.name)
            print(f"captured {target.name} ({heading})")
        page.goto(f"{web}/api/docs", wait_until="networkidle")
        page.wait_for_timeout(1500)
        target = out_dir / "15-swagger-ui.png"
        page.screenshot(path=str(target), full_page=False)
        written.append(target.name)
        print(f"captured {target.name} (Swagger UI)")
        browser.close()
    return written


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", default="http://localhost:3042")
    parser.add_argument("--api", default="http://localhost:8042")
    parser.add_argument("--skip-state", action="store_true", help="do not create workflow/approval demo state")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.skip_state:
        prepare_state(args.api)
    files = capture(args.web, OUT)
    print(f"{len(files)} screenshots written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
