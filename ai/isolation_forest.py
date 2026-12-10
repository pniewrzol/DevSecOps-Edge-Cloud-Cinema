"""Pure-Python Isolation Forest (Liu, Ting & Zhou, 2008) with safe JSON serialization.

Design choices for DevSecOps:
- Zero third-party dependencies (minimal supply-chain attack surface, zero extra CVEs).
- Safe JSON model persistence instead of pickle (eliminates CWE-502 deserialization risks).
- Deterministic training via explicit seed for full experimental reproducibility.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any, Sequence

EULER_GAMMA = 0.5772156649015329
FEATURE_NAMES = ("p95_ms", "error_rate_5xx", "request_count")


def harmonic_number(n: int) -> float:
    if n <= 0:
        return 0.0
    return math.log(n) + EULER_GAMMA


def average_path_length(n: int) -> float:
    """Normalization factor c(n) from Liu, Ting & Zhou (2008)."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * harmonic_number(n - 1) - (2.0 * (n - 1) / n)


def _validate_vector(vector: Sequence[float], expected_dim: int) -> list[float]:
    if len(vector) != expected_dim:
        raise ValueError(f"Expected {expected_dim} features, got {len(vector)}.")
    values: list[float] = []
    for raw in vector:
        val = float(raw)
        if not math.isfinite(val):
            raise ValueError("Feature values must be finite numbers.")
        values.append(val)
    return values


def _build_tree(
    points: list[list[float]],
    depth: int,
    height_limit: int,
    rng: random.Random,
) -> dict[str, Any]:
    size = len(points)
    if depth >= height_limit or size <= 1:
        return {"t": "l", "s": size}

    dim = len(points[0])
    candidates = list(range(dim))
    rng.shuffle(candidates)

    for feature_idx in candidates:
        col = [row[feature_idx] for row in points]
        lo = min(col)
        hi = max(col)
        if hi > lo:
            split = rng.uniform(lo, hi)
            left = [row for row in points if row[feature_idx] < split]
            right = [row for row in points if row[feature_idx] >= split]
            if left and right:
                return {
                    "t": "n",
                    "f": feature_idx,
                    "v": round(split, 6),
                    "l": _build_tree(left, depth + 1, height_limit, rng),
                    "r": _build_tree(right, depth + 1, height_limit, rng),
                }

    return {"t": "l", "s": size}


def _path_length(node: dict[str, Any], point: list[float], depth: int = 0) -> float:
    if node["t"] == "l":
        return float(depth) + average_path_length(int(node["s"]))
    if point[int(node["f"])] < float(node["v"]):
        return _path_length(node["l"], point, depth + 1)
    return _path_length(node["r"], point, depth + 1)


class IsolationForest:
    """Unsupervised anomaly detector trained solely on normal telemetry windows."""

    def __init__(
        self,
        n_estimators: int = 120,
        max_samples: int = 128,
        quantile_threshold: float = 0.98,
        seed: int = 42,
    ) -> None:
        if n_estimators < 10 or n_estimators > 1000:
            raise ValueError("n_estimators must be between 10 and 1000.")
        if max_samples < 8:
            raise ValueError("max_samples must be at least 8.")
        if not (0.5 < quantile_threshold < 1.0):
            raise ValueError("quantile_threshold must be between 0.5 and 1.0.")

        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.quantile_threshold = quantile_threshold
        self.seed = seed

        self.feature_names: tuple[str, ...] = FEATURE_NAMES
        self.means: list[float] = []
        self.stds: list[float] = []
        self.sample_size: int = 0
        self.threshold: float = 0.6
        self.trees: list[dict[str, Any]] = []

    def _standardize(self, vector: list[float]) -> list[float]:
        return [
            (val - mean) / std
            for val, mean, std in zip(vector, self.means, self.stds)
        ]

    def fit(self, normal_samples: Sequence[Sequence[float]]) -> "IsolationForest":
        """Fit only on normal windows; calibrate score threshold from training distribution."""
        if len(normal_samples) < 16:
            raise ValueError("Need at least 16 normal samples to train IsolationForest.")

        dim = len(self.feature_names)
        raw_matrix = [_validate_vector(row, dim) for row in normal_samples]

        n_rows = len(raw_matrix)
        self.means = [
            sum(row[col] for row in raw_matrix) / n_rows for col in range(dim)
        ]
        self.stds = []
        for col in range(dim):
            var = sum((row[col] - self.means[col]) ** 2 for row in raw_matrix) / n_rows
            std = math.sqrt(var)
            self.stds.append(std if std > 1e-9 else 1.0)

        scaled = [self._standardize(row) for row in raw_matrix]
        self.sample_size = min(self.max_samples, n_rows)
        height_limit = math.ceil(math.log2(self.sample_size))

        rng = random.Random(self.seed)  # nosec B311 - deterministic ML subsampling, not crypto
        self.trees = []
        for _ in range(self.n_estimators):
            if self.sample_size < n_rows:
                subset = rng.sample(scaled, self.sample_size)
            else:
                subset = list(scaled)
            self.trees.append(_build_tree(subset, 0, height_limit, rng))

        train_scores = sorted(self.score_point(row) for row in raw_matrix)
        cutoff_idx = min(len(train_scores) - 1, int(math.floor(self.quantile_threshold * len(train_scores))))
        # Add a tiny margin above the training quantile to avoid boundary jitter on normal traffic.
        self.threshold = round(min(0.95, train_scores[cutoff_idx] + 0.015), 6)
        return self

    def score_point(self, vector: Sequence[float]) -> float:
        """Return anomaly score in (0, 1]; higher values indicate stronger anomaly."""
        if not self.trees or self.sample_size <= 1:
            raise RuntimeError("Model must be fitted before scoring.")
        point = self._standardize(_validate_vector(vector, len(self.feature_names)))
        avg_depth = sum(_path_length(tree, point) for tree in self.trees) / len(self.trees)
        c_n = average_path_length(self.sample_size)
        return round(2.0 ** (-avg_depth / c_n), 6)

    def predict_one(self, vector: Sequence[float]) -> int:
        """Return 1 for anomaly, 0 for normal window."""
        return 1 if self.score_point(vector) >= self.threshold else 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "algorithm": "isolation_forest",
            "feature_names": list(self.feature_names),
            "n_estimators": self.n_estimators,
            "max_samples": self.max_samples,
            "quantile_threshold": self.quantile_threshold,
            "seed": self.seed,
            "sample_size": self.sample_size,
            "threshold": self.threshold,
            "means": [round(x, 6) for x in self.means],
            "stds": [round(x, 6) for x in self.stds],
            "trees": self.trees,
        }

    def save_json(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), separators=(",", ":")), encoding="utf-8")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IsolationForest":
        if not isinstance(data, dict) or data.get("algorithm") != "isolation_forest":
            raise ValueError("Invalid IsolationForest JSON payload.")
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported model schema_version.")
        if tuple(data.get("feature_names", ())) != FEATURE_NAMES:
            raise ValueError("Unexpected feature_names in model file.")

        model = cls(
            n_estimators=int(data["n_estimators"]),
            max_samples=int(data["max_samples"]),
            quantile_threshold=float(data["quantile_threshold"]),
            seed=int(data["seed"]),
        )
        model.sample_size = int(data["sample_size"])
        model.threshold = float(data["threshold"])
        model.means = [float(x) for x in data["means"]]
        model.stds = [float(x) for x in data["stds"]]
        if len(model.means) != len(FEATURE_NAMES) or len(model.stds) != len(FEATURE_NAMES):
            raise ValueError("Invalid scaler dimensions in model file.")
        if any(s <= 0 or not math.isfinite(s) for s in model.stds):
            raise ValueError("Invalid standard deviations in model file.")
        trees = data.get("trees")
        if not isinstance(trees, list) or not trees:
            raise ValueError("Model contains no isolation trees.")
        model.trees = trees
        return model

    @classmethod
    def load_json(cls, path: str | Path) -> "IsolationForest":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)
