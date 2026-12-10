"""Synthetic laboratory telemetry dataset generator with strict run-level split.

Rules enforced from docs/m2/m2-architektura.md:
- 100% synthetic data (zero PII, zero production secrets).
- Features: p95_ms (ms), error_rate_5xx (ratio 0..1), request_count (per 60s window).
- Release context (run_id, release_id, deploy_timestamp) kept outside ML features.
- Split strictly by entire release runs (no data leakage across train/test).
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

BASELINE_P95_MS_THRESHOLD = 500.0
BASELINE_ERROR_RATE_5XX_THRESHOLD = 0.05


@dataclass(frozen=True)
class TelemetryWindow:
    run_id: str
    split: str
    scenario: str
    release_id: str
    role: str
    timestamp_utc: str
    p95_ms: float
    error_rate_5xx: float
    request_count: int
    is_anomaly: int

    def feature_vector(self) -> tuple[float, float, float]:
        return (self.p95_ms, self.error_rate_5xx, float(self.request_count))


def baseline_predict(p95_ms: float, error_rate_5xx: float) -> int:
    """Frozen baseline rule: p95 > 500 ms OR 5xx > 5%."""
    return 1 if (p95_ms > BASELINE_P95_MS_THRESHOLD or error_rate_5xx > BASELINE_ERROR_RATE_5XX_THRESHOLD) else 0


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _generate_normal_window(
    rng: random.Random,
    base_rps: float,
    role: str,
) -> tuple[float, float, int]:
    req_count = max(12, int(round(rng.gauss(base_rps, base_rps * 0.16))))
    # Normal latency correlates gently with load; edge adds small WireGuard overhead.
    edge_overhead = 18.0 if role == "edge" else 0.0
    p95_ms = _clamp(
        52.0 + edge_overhead + 1.45 * req_count + rng.gauss(0.0, 14.0),
        35.0,
        290.0,
    )
    # Occasional transient 5xx in lab (< 1.5%), mostly 0.0.
    err_rate = 0.0 if rng.random() < 0.72 else _clamp(rng.uniform(0.001, 0.013), 0.0, 0.015)
    return round(p95_ms, 2), round(err_rate, 4), req_count


def generate_synthetic_runs(seed: int = 20261212) -> list[TelemetryWindow]:
    """Generate labeled laboratory release runs with zero overlap between train and test."""
    rng = random.Random(seed)  # nosec B311 - synthetic laboratory data generation
    start_time = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    windows: list[TelemetryWindow] = []

    # 1. TRAINING RUNS — exclusively normal runs across typical cinema traffic levels
    train_specs = [
        ("run-train-01", "rel-101-1", "cloud", "normal_morning", 26.0, 45),
        ("run-train-02", "rel-102-1", "edge", "normal_morning", 22.0, 45),
        ("run-train-03", "rel-103-1", "cloud", "normal_afternoon", 48.0, 45),
        ("run-train-04", "rel-104-1", "edge", "normal_afternoon", 42.0, 45),
        ("run-train-05", "rel-105-1", "cloud", "normal_evening_peak", 74.0, 45),
        ("run-train-06", "rel-106-1", "edge", "normal_evening_peak", 64.0, 45),
    ]

    run_offset_hours = 0
    for run_id, release_id, role, scenario, base_rps, count in train_specs:
        run_start = start_time + timedelta(hours=run_offset_hours)
        run_offset_hours += 2
        for idx in range(count):
            p95_ms, err_rate, req_count = _generate_normal_window(rng, base_rps, role)
            windows.append(
                TelemetryWindow(
                    run_id=run_id,
                    split="train",
                    scenario=scenario,
                    release_id=release_id,
                    role=role,
                    timestamp_utc=(run_start + timedelta(minutes=idx)).isoformat(),
                    p95_ms=p95_ms,
                    error_rate_5xx=err_rate,
                    request_count=req_count,
                    is_anomaly=0,
                )
            )

    # 2. TEST RUNS — unseen releases: 4 normal runs + 4 distinct post-release anomaly runs
    test_normal_specs = [
        ("run-test-norm-01", "rel-201-1", "cloud", "normal_control", 38.0, 40),
        ("run-test-norm-02", "rel-202-1", "edge", "normal_control", 34.0, 40),
        ("run-test-norm-03", "rel-203-1", "cloud", "normal_premiere_load", 78.0, 40),
        ("run-test-norm-04", "rel-204-1", "edge", "normal_premiere_load", 66.0, 40),
    ]

    for run_id, release_id, role, scenario, base_rps, count in test_normal_specs:
        run_start = start_time + timedelta(hours=run_offset_hours)
        run_offset_hours += 2
        for idx in range(count):
            p95_ms, err_rate, req_count = _generate_normal_window(rng, base_rps, role)
            windows.append(
                TelemetryWindow(
                    run_id=run_id,
                    split="test",
                    scenario=scenario,
                    release_id=release_id,
                    role=role,
                    timestamp_utc=(run_start + timedelta(minutes=idx)).isoformat(),
                    p95_ms=p95_ms,
                    error_rate_5xx=err_rate,
                    request_count=req_count,
                    is_anomaly=0,
                )
            )

    # Anomalous test runs: first 10 minutes normal (pre-deploy), next 30 minutes degraded (post-deploy)
    anomaly_specs = [
        ("run-test-anom-01", "rel-205-1", "cloud", "anomaly_severe_latency"),
        ("run-test-anom-02", "rel-206-1", "cloud", "anomaly_severe_5xx"),
        ("run-test-anom-03", "rel-207-1", "edge", "anomaly_subtle_combined_regression"),
        ("run-test-anom-04", "rel-208-1", "edge", "anomaly_partial_outage_drop"),
    ]

    for run_id, release_id, role, scenario in anomaly_specs:
        run_start = start_time + timedelta(hours=run_offset_hours)
        run_offset_hours += 2
        for idx in range(40):
            ts = (run_start + timedelta(minutes=idx)).isoformat()
            if idx < 10:
                p95_ms, err_rate, req_count = _generate_normal_window(rng, 45.0, role)
                label = 0
            else:
                label = 1
                if scenario == "anomaly_severe_latency":
                    req_count = max(18, int(round(rng.gauss(46.0, 8.0))))
                    p95_ms = round(_clamp(rng.gauss(760.0, 120.0), 540.0, 1300.0), 2)
                    err_rate = round(_clamp(rng.uniform(0.008, 0.038), 0.0, 0.045), 4)
                elif scenario == "anomaly_severe_5xx":
                    req_count = max(18, int(round(rng.gauss(50.0, 9.0))))
                    p95_ms = round(_clamp(rng.gauss(220.0, 45.0), 120.0, 390.0), 2)
                    err_rate = round(_clamp(rng.gauss(0.14, 0.04), 0.065, 0.30), 4)
                elif scenario == "anomaly_subtle_combined_regression":
                    # Sub-threshold degradation: latency elevated (~350-470ms < 500ms)
                    # AND 5xx elevated (~2.4%-4.6% < 5%), escaping rigid static rules.
                    req_count = max(20, int(round(rng.gauss(44.0, 7.0))))
                    p95_ms = round(_clamp(rng.gauss(410.0, 32.0), 340.0, 485.0), 2)
                    err_rate = round(_clamp(rng.gauss(0.034, 0.006), 0.022, 0.047), 4)
                else:
                    # Partial outage: traffic collapses on kiosk while tail latency and 5xx creep up.
                    req_count = max(2, int(round(rng.gauss(5.0, 1.8))))
                    p95_ms = round(_clamp(rng.gauss(390.0, 45.0), 310.0, 485.0), 2)
                    err_rate = round(_clamp(rng.gauss(0.032, 0.007), 0.020, 0.048), 4)

            windows.append(
                TelemetryWindow(
                    run_id=run_id,
                    split="test",
                    scenario=scenario,
                    release_id=release_id,
                    role=role,
                    timestamp_utc=ts,
                    p95_ms=p95_ms,
                    error_rate_5xx=err_rate,
                    request_count=req_count,
                    is_anomaly=label,
                )
            )

    return windows


def save_windows_csv(windows: Iterable[TelemetryWindow], path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "run_id",
        "split",
        "scenario",
        "release_id",
        "role",
        "timestamp_utc",
        "p95_ms",
        "error_rate_5xx",
        "request_count",
        "is_anomaly",
    ]
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in windows:
            writer.writerow(row.__dict__)
