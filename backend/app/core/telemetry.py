"""OpenTelemetry spans and Prometheus metrics. Exporters are optional (OTLP env var)."""
from __future__ import annotations

import os
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from prometheus_client import Counter, Gauge, Histogram

_provider_installed = False


def build_provider(service_name: str = "scgip", *, exporters=()) -> TracerProvider:
    """Build a TracerProvider with the given span exporters. Pure function: tests pass an in-memory exporter."""
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    for exporter in exporters:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def _exporters_from_env() -> list:
    """Exporters selected by configuration. Console is the pre-existing dev option; OTLP needs FEATURE_OTEL_EXPORTER."""
    from app.core.features import get_features

    exporters: list = []
    if os.getenv("OTEL_TRACES_EXPORTER", "none") == "console":
        exporters.append(ConsoleSpanExporter())
    features = get_features()
    if features.otel_exporter:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
        if not endpoint:
            raise RuntimeError("FEATURE_OTEL_EXPORTER is on but OTEL_EXPORTER_OTLP_ENDPOINT is not set")
        exporters.append(OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces"))
    return exporters


def configure_tracing(service_name: str = "scgip") -> None:
    global _provider_installed
    if _provider_installed:
        return
    trace.set_tracer_provider(build_provider(service_name, exporters=_exporters_from_env()))
    _provider_installed = True


def tracer(name: str = "scgip"):
    return trace.get_tracer(name)


@contextmanager
def span(name: str, **attributes):
    with tracer().start_as_current_span(name) as s:
        for k, v in attributes.items():
            if v is not None:
                s.set_attribute(k, str(v))
        yield s


WORKFLOW_DURATION = Histogram("scgip_workflow_duration_seconds", "Workflow run duration", ["status"])
AGENT_TRANSITIONS = Counter("scgip_agent_transitions_total", "Workflow node transitions", ["node", "outcome"])
TOOL_FAILURES = Counter("scgip_tool_failures_total", "Tool invocation failures", ["tool", "reason"])
POLICY_DENIALS = Counter("scgip_policy_denials_total", "Policy denials", ["action"])
APPROVALS = Counter("scgip_approvals_total", "Approval decisions", ["decision"])
UNKNOWN_OUTCOMES = Counter("scgip_unknown_outcomes_total", "Mutations with unknown outcome", ["action"])
RETRIES = Counter("scgip_retries_total", "Retries", ["operation"])
HTTP_REQUESTS = Counter("scgip_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("scgip_http_request_seconds", "HTTP latency", ["route"])
GRAPH_NODES = Gauge("scgip_graph_nodes_last_import", "Nodes in last graph import")
