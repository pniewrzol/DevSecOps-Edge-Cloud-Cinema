"""Train Isolation Forest on synthetic normal runs and evaluate vs frozen baseline rule.

Usage:
    python -m ai.evaluate
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from ai.dataset import (
    BASELINE_ERROR_RATE_5XX_THRESHOLD,
    BASELINE_P95_MS_THRESHOLD,
    TelemetryWindow,
    baseline_predict,
    generate_synthetic_runs,
    save_windows_csv,
)
from ai.isolation_forest import IsolationForest


def compute_classification_metrics(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> dict[str, Any]:
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true and y_pred must be non-empty sequences of equal length.")

    tp = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)
    tn = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 0)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 0)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
    }


def run_evaluation(
    output_dir: str | Path | None = None,
    seed: int = 20261212,
) -> dict[str, Any]:
    windows = generate_synthetic_runs(seed=seed)

    train_windows = [w for w in windows if w.split == "train"]
    test_windows = [w for w in windows if w.split == "test"]

    train_runs = {w.run_id for w in train_windows}
    test_runs = {w.run_id for w in test_windows}
    if train_runs.intersection(test_runs):
        raise RuntimeError("Data leakage detected: overlapping run_id between train and test.")
    if any(w.is_anomaly != 0 for w in train_windows):
        raise RuntimeError("Training set must contain only normal windows.")

    model = IsolationForest(
        n_estimators=120,
        max_samples=128,
        quantile_threshold=0.98,
        seed=42,
    )
    model.fit([w.feature_vector() for w in train_windows])

    y_true = [w.is_anomaly for w in test_windows]
    y_pred_iforest = [model.predict_one(w.feature_vector()) for w in test_windows]
    y_pred_baseline = [baseline_predict(w.p95_ms, w.error_rate_5xx) for w in test_windows]

    per_scenario: dict[str, dict[str, Any]] = {}
    scenarios = sorted({w.scenario for w in test_windows})
    for scenario in scenarios:
        idxs = [i for i, w in enumerate(test_windows) if w.scenario == scenario]
        sc_true = [y_true[i] for i in idxs]
        sc_if = [y_pred_iforest[i] for i in idxs]
        sc_bl = [y_pred_baseline[i] for i in idxs]
        per_scenario[scenario] = {
            "windows": len(idxs),
            "anomalies_true": sum(sc_true),
            "isolation_forest_flagged": sum(sc_if),
            "baseline_flagged": sum(sc_bl),
            "isolation_forest": compute_classification_metrics(sc_true, sc_if),
            "baseline": compute_classification_metrics(sc_true, sc_bl),
        }

    report: dict[str, Any] = {
        "dataset": {
            "seed": seed,
            "train_runs": len(train_runs),
            "test_runs": len(test_runs),
            "train_windows": len(train_windows),
            "test_windows": len(test_windows),
            "test_normal_windows": sum(1 for y in y_true if y == 0),
            "test_anomaly_windows": sum(1 for y in y_true if y == 1),
            "run_overlap": 0,
        },
        "model": {
            "algorithm": "IsolationForest",
            "features": list(model.feature_names),
            "n_estimators": model.n_estimators,
            "max_samples": model.max_samples,
            "score_threshold": model.threshold,
        },
        "baseline_rule": {
            "p95_ms_gt": BASELINE_P95_MS_THRESHOLD,
            "error_rate_5xx_gt": BASELINE_ERROR_RATE_5XX_THRESHOLD,
        },
        "results": {
            "isolation_forest": compute_classification_metrics(y_true, y_pred_iforest),
            "baseline": compute_classification_metrics(y_true, y_pred_baseline),
        },
        "per_scenario": per_scenario,
    }

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        save_windows_csv(windows, out / "synthetic_runs.csv")
        model.save_json(out / "isolation_forest_model.json")
        (out / "evaluation_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train Isolation Forest and evaluate against frozen baseline rule."
    )
    parser.add_argument(
        "--output-dir",
        default="ai/artifacts",
        help="Directory for synthetic CSV, JSON model, and evaluation report.",
    )
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args()

    report = run_evaluation(output_dir=args.output_dir, seed=args.seed)
    print(json.dumps(report["results"], indent=2))


if __name__ == "__main__":
    main()
