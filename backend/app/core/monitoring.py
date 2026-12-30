"""Lightweight in-memory production monitoring & API usage tracker (no mock stats)."""

import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Dict, List


class MonitoringCollector:
    """Collects real request metrics, sanitized errors, and external API usage counters."""

    def __init__(self, max_latency_samples: int = 500, max_errors: int = 100) -> None:
        self.started_at = time.time()
        self.total_requests = 0
        self.total_errors = 0
        self.latencies_ms: deque[float] = deque(maxlen=max_latency_samples)
        self.status_counts: Dict[int, int] = defaultdict(int)
        self.endpoint_counts: Dict[str, int] = defaultdict(int)
        self.recent_errors: deque[dict] = deque(maxlen=max_errors)

        # Real AI / Search API usage counters
        self.api_usage: Dict[str, int] = defaultdict(int)

    @property
    def uptime_seconds(self) -> float:
        return round(max(0.0, time.time() - self.started_at), 2)

    def record_request(self, path: str, status_code: int, latency_ms: float, request_id: str) -> None:
        self.total_requests += 1
        self.status_counts[status_code] += 1
        self.endpoint_counts[path] += 1
        self.latencies_ms.append(round(latency_ms, 2))
        if status_code >= 400:
            self.total_errors += 1
            self.record_error(
                category="http_error",
                detail=f"HTTP {status_code} on {path}",
                request_id=request_id,
                status_code=status_code,
            )

    def record_error(
        self,
        *,
        category: str,
        detail: str,
        request_id: str = "",
        status_code: int = 500,
    ) -> None:
        self.recent_errors.appendleft(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "category": category,
                "status_code": status_code,
                "detail": detail[:240],
                "request_id": request_id,
            }
        )

    def increment_usage(self, metric: str, amount: int = 1) -> None:
        self.api_usage[metric] += amount

    def latency_summary(self) -> Dict[str, float]:
        if not self.latencies_ms:
            return {"avg_ms": 0.0, "p95_ms": 0.0}
        samples = sorted(self.latencies_ms)
        avg = sum(samples) / len(samples)
        p95_idx = min(len(samples) - 1, int(len(samples) * 0.95))
        return {"avg_ms": round(avg, 2), "p95_ms": round(samples[p95_idx], 2)}

    def snapshot(self) -> Dict[str, Any]:
        return {
            "uptime_seconds": self.uptime_seconds,
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "error_rate": round(self.total_errors / self.total_requests, 4) if self.total_requests else 0.0,
            "latency": self.latency_summary(),
            "status_counts": dict(self.status_counts),
            "api_usage": dict(self.api_usage),
        }

    def list_errors(self, limit: int = 25) -> List[dict]:
        return list(self.recent_errors)[:limit]


_monitor = MonitoringCollector()


def get_monitor() -> MonitoringCollector:
    return _monitor
