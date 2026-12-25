"""Rate-limit stores (in-process default, Redis for FEATURE_SHARED_RATE_LIMIT) and the OTLP tracing flag."""
import pytest
from app.core.ratelimit import InProcessLimiter, RedisLimiter
from app.core.telemetry import _exporters_from_env, build_provider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


class FakeClock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


async def test_in_process_limiter_allows_up_to_the_limit_then_refuses():
    clock = FakeClock()
    limiter = InProcessLimiter(clock=clock)
    results = [await limiter.allow("bearer-a", 3) for _ in range(4)]
    assert results == [True, True, True, False]
    assert await limiter.allow("bearer-b", 3) is True  # keys are independent
    clock.now += 61
    assert await limiter.allow("bearer-a", 3) is True  # window slid


class FakeRedis:
    def __init__(self, fail=False):
        self.counts, self.expires, self.fail = {}, {}, fail

    async def incr(self, key):
        if self.fail:
            raise ConnectionError("redis down")
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key, seconds):
        self.expires[key] = seconds


async def test_redis_limiter_fixed_window_and_hashed_keys():
    client = FakeRedis()
    limiter = RedisLimiter(client, clock=lambda: 1000.0)
    results = [await limiter.allow("Bearer eyJhbGciOi.SECRET-TOKEN", 2) for _ in range(3)]
    assert results == [True, True, False]
    assert all("SECRET-TOKEN" not in k and "Bearer" not in k for k in client.counts)
    assert all(ttl >= 60 for ttl in client.expires.values())  # expiry set on the first hit of the window


async def test_redis_limiter_fails_open_when_store_is_down():
    limiter = RedisLimiter(FakeRedis(fail=True), clock=lambda: 1000.0)
    assert await limiter.allow("bearer-x", 1) is True


async def test_redis_limiter_window_rolls_over_per_minute():
    client = FakeRedis()
    now = [1000.0]
    limiter = RedisLimiter(client, clock=lambda: now[0])
    assert await limiter.allow("k", 1) is True
    assert await limiter.allow("k", 1) is False
    now[0] = 1061.0
    assert await limiter.allow("k", 1) is True


def test_build_provider_exports_spans_to_in_memory_exporter():
    exporter = InMemorySpanExporter()
    provider = build_provider("scgip-test", exporters=[exporter])
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: F401  (batch export flushed below)
    with provider.get_tracer("test").start_as_current_span("node.validate_request"):
        pass
    provider.force_flush()
    names = [s.name for s in exporter.get_finished_spans()]
    assert "node.validate_request" in names


def test_otlp_exporter_off_by_default(monkeypatch):
    import os
    for key in [k for k in os.environ if k.startswith("FEATURE_")]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("OTEL_TRACES_EXPORTER", raising=False)
    assert _exporters_from_env() == []


def test_otlp_exporter_on_uses_endpoint(monkeypatch):
    monkeypatch.setenv("FEATURE_OTEL_EXPORTER", "on")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318")
    exporters = _exporters_from_env()
    assert len(exporters) == 1
    assert exporters[0]._endpoint == "http://otel-collector:4318/v1/traces"


def test_otlp_exporter_on_without_endpoint_refuses(monkeypatch):
    monkeypatch.setenv("FEATURE_OTEL_EXPORTER", "on")
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    with pytest.raises(RuntimeError, match="OTEL_EXPORTER_OTLP_ENDPOINT"):
        _exporters_from_env()
