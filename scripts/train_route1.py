"""Train and evaluate the approved timetable-only Route 1 prototype."""

import argparse
from collections import Counter
from datetime import UTC, date, datetime
from hashlib import file_digest
import json
from pathlib import Path
import platform
from statistics import mean, median

import lightgbm as lgb
import mlflow
import numpy as np

from scripts.route1_feasibility import audit_day
from transitpulse.conformal import SplitConformal
from transitpulse.timetable import FEATURES, HORIZON, timetable_features

WINDOWS = {
    "train": tuple(date(2026, 11, day) for day in range(16, 23)),
    "calibration": (date(2026, 11, 23), date(2026, 11, 24)),
    "test": tuple(date(2026, 12, day) for day in range(1, 5)),
}
PARAMS = {
    "objective": "regression_l1",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_data_in_leaf": 100,
    "deterministic": True,
    "force_col_wise": True,
    "seed": 42,
    "num_threads": 2,
    "verbosity": -1,
}
ROUNDS = 150


def read_window(data_dir, days):
    rows = []
    counts = Counter()
    for day in days:
        daily, matched, _, _ = audit_day(data_dir, day, horizon_bounds=HORIZON)
        counts.update(daily)
        rows.extend(matched)
    return rows, {
        "days": [day.isoformat() for day in days],
        "matched_rows": len(rows),
        "matched_trips": len({(row["service_date"], row["trip_id"]) for row in rows}),
        "scheduled_targets": counts["eligible"],
        "missing_stop_key": counts["missing_stop_key"],
        "missing_raw_arrival": counts["missing_raw_arrival"],
        "ambiguous_stop_key": counts["ambiguous_stop_key"],
        "raw_trip_id_unverified": counts["raw_trip_id_unverified"],
        "already_arrived": counts["already_arrived"],
        "outside_horizon": counts["outside_scheduled_horizon"],
    }


def features(row):
    return timetable_features(
        datetime.fromisoformat(row["prediction_at_utc"]),
        datetime.fromisoformat(row["scheduled_arrival_utc"]),
        datetime.fromisoformat(row["feed_version"].split(", ")[1]),
        int(row["target_stop_sequence"]),
        int(row["direction_id"]),
    )


def arrays(rows):
    inputs = np.array([features(row) for row in rows], dtype=np.float64)
    targets = np.array([row["observed_eta_s"] for row in rows], dtype=np.float64)
    return inputs, targets


def check_order(earlier, later):
    last_label = max(datetime.fromisoformat(row["observed_arrival_utc"]) for row in earlier)
    first_prediction = min(datetime.fromisoformat(row["prediction_at_utc"]) for row in later)
    if last_label >= first_prediction:
        raise ValueError("Label event times overlap the next decision window")


def score(rows, predictions, calibrator, schedule_offset):
    if not rows:
        return {"n": 0}
    triples = [calibrator.interval(value) for value in predictions]
    observed = [row["observed_eta_s"] for row in rows]
    return {
        "n": len(rows),
        "trips": len({(row["service_date"], row["trip_id"]) for row in rows}),
        "schedule_mae_s": mean(abs(row["scheduled_eta_s"] - row["observed_eta_s"]) for row in rows),
        "offset_schedule_mae_s": mean(
            abs(max(0, row["scheduled_eta_s"] + schedule_offset) - row["observed_eta_s"]) for row in rows
        ),
        "lightgbm_mae_s": mean(abs(point - actual) for (point, _, _), actual in zip(triples, observed)),
        "coverage": mean(lower <= actual <= upper for (_, lower, upper), actual in zip(triples, observed)),
        "mean_width_s": mean(upper - lower for _, lower, upper in triples),
    }


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def run(data_dir, output):
    output.mkdir(parents=True, exist_ok=False)
    train_rows, train_summary = read_window(data_dir, WINDOWS["train"])
    train_x, train_y = arrays(train_rows)
    trained_at = datetime.now(UTC).isoformat()
    booster = lgb.train(
        PARAMS, lgb.Dataset(train_x, label=train_y, feature_name=list(FEATURES)),
        num_boost_round=ROUNDS,
    )
    model_path = output / "model.txt"
    booster.save_model(model_path)
    model_version = digest(model_path)
    frozen_model = lgb.Booster(model_file=str(model_path))
    schedule_offset = median(row["observed_eta_s"] - row["scheduled_eta_s"] for row in train_rows)

    cal_rows, cal_summary = read_window(data_dir, WINDOWS["calibration"])
    check_order(train_rows, cal_rows)
    cal_x, cal_y = arrays(cal_rows)
    calibrated_at = datetime.now(UTC).isoformat()
    calibrator = SplitConformal.fit(zip(frozen_model.predict(cal_x, num_threads=2), cal_y, strict=True))
    calibration_path = output / "calibrator.json"
    write_json(calibration_path, {
        "model_sha256": model_version,
        "nominal_coverage": 0.8,
        "radius_seconds": calibrator.radius_seconds,
        "service_days": cal_summary["days"],
    })

    test_rows, test_summary = read_window(data_dir, WINDOWS["test"])
    check_order(cal_rows, test_rows)
    test_x, _ = arrays(test_rows)
    predicted = frozen_model.predict(test_x, num_threads=2)
    by_horizon = {}
    for low, high in ((60, 179), (180, 360)):
        indexed = [(row, point) for row, point in zip(test_rows, predicted, strict=True)
                   if low <= row["scheduled_eta_s"] <= high]
        by_horizon[f"{low}-{high}"] = score(
            [row for row, _ in indexed], [point for _, point in indexed], calibrator, schedule_offset,
        )
    overall = score(test_rows, predicted, calibrator, schedule_offset)

    root = Path(__file__).resolve().parents[1]
    source_files = ("scripts/train_route1.py", "scripts/route1_feasibility.py",
                    "transitpulse/timetable.py", "transitpulse/conformal.py", "requirements-model.txt")
    input_files = ["feed_info", "calendar", "calendar_dates", "trips", "stop_times"]
    input_files.extend(day.strftime("%Y%m%d") for days in WINDOWS.values() for day in days)
    metrics = {
        "scope": "historical timetable-only replay",
        "features": FEATURES,
        "model_sha256": model_version,
        "calibrator_sha256": digest(calibration_path),
        "train_fit_started_at_utc": trained_at,
        "calibration_fit_started_at_utc": calibrated_at,
        "runtime": {"python": platform.python_version(), "lightgbm": lgb.__version__, "mlflow": mlflow.__version__},
        "train": train_summary,
        "calibration": cal_summary,
        "test": test_summary,
        "schedule_offset_s": schedule_offset,
        "conformal_radius_s": calibrator.radius_seconds,
        "test_overall": overall,
        "test_by_scheduled_horizon_s": by_horizon,
        "code_sha256": {name: digest(root / name) for name in source_files},
        "data_sha256": {name: digest(data_dir / f"{name}.parquet") for name in input_files},
    }
    report_path = output / "metrics.json"
    write_json(report_path, metrics)

    mlflow.set_tracking_uri(f"sqlite:///{output.resolve() / 'mlflow.db'}")
    artifact_location = (output / "artifacts").resolve().as_uri()
    experiment = mlflow.create_experiment("Route 1 timetable", artifact_location=artifact_location)
    with mlflow.start_run(experiment_id=experiment) as active:
        mlflow.log_params({**PARAMS, "rounds": ROUNDS, "nominal_coverage": 0.8})
        mlflow.log_metrics({**overall, "train_rows": len(train_rows), "calibration_rows": len(cal_rows)})
        mlflow.set_tags({"model_sha256": model_version, "calibrator_sha256": metrics["calibrator_sha256"]})
        for path in (model_path, calibration_path, report_path):
            mlflow.log_artifact(str(path))
    print(json.dumps({"mlflow_run_id": active.info.run_id, "test": overall, "output": str(output)}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="Directory with archived GTFS and dated LAMP Parquet files")
    parser.add_argument("output", type=Path, help="New directory for the frozen artifacts and local MLflow run")
    args = parser.parse_args()
    run(args.data_dir, args.output)
