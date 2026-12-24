"""Exercise the weekly release decision using isolated synthetic Route 1 examples."""
import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

import lightgbm as lgb
import numpy as np

from transitpulse.conformal import SplitConformal
from transitpulse.timetable import FEATURES, timetable_features

START = datetime(2026, 1, 5, 13, tzinfo=UTC)


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fixture(day, pattern):
    rows = []
    for i in range(64):
        decision = START + timedelta(days=day, minutes=i)
        horizon = 120 + 120 * (i % 2)
        seconds = horizon if pattern == "variable" else 180
        arrival = decision + timedelta(seconds=seconds)
        receipt = arrival + timedelta(seconds=15)
        if i == 63:  # Late label must be excluded by that window's cutoff.
            receipt += timedelta(days=10)
        rows.append(dict(trip=f"synthetic-{day}-{i}", decision=decision, arrival=arrival,
                         receipt=receipt, features=timetable_features(
                             decision, decision + timedelta(seconds=horizon), START - timedelta(days=1),
                             2, i % 2)))
    return rows


def eligible(rows, cutoff):
    return [r for r in rows if r["decision"] < r["arrival"] <= r["receipt"] <= cutoff]


def target(row):
    return (row["arrival"] - row["decision"]).total_seconds()


def predict(model, rows):
    return model.predict(np.asarray([r["features"] for r in rows]), num_threads=1)


def fit(root, name, day, pattern):
    folder = root / name
    folder.mkdir()
    train = eligible(fixture(day, pattern), START + timedelta(days=day + 1))
    calibration = eligible(fixture(day + 1, pattern), START + timedelta(days=day + 2))
    data = lgb.Dataset(np.asarray([r["features"] for r in train]), label=[target(r) for r in train],
                       feature_name=list(FEATURES))
    model = lgb.train(dict(objective="regression_l1", min_data_in_leaf=4, num_threads=1,
                           deterministic=True, force_col_wise=True, verbosity=-1), data, num_boost_round=60)
    model.save_model(folder / "model.txt")
    radius = SplitConformal.fit(zip(predict(model, calibration), map(target, calibration), strict=True))
    model_hash = digest(folder / "model.txt")
    dump(folder / "calibrator.json", dict(model_sha256=model_hash, radius_seconds=radius.radius_seconds))
    pair = dict(directory=name, model_sha256=model_hash, calibrator_sha256=digest(folder / "calibrator.json"))
    dump(folder / "manifest.json", dict(pair=pair, train_day=day, calibration_day=day+1,
         train_rows=len(train), calibration_rows=len(calibration), features=FEATURES,
         train_cutoff=(START+timedelta(days=day+1)).isoformat(),
         calibration_cutoff=(START+timedelta(days=day+2)).isoformat()))
    return pair


def load_pair(root, pair):
    folder = root / pair["directory"]
    model, calibration = folder / "model.txt", folder / "calibrator.json"
    if digest(model) != pair["model_sha256"] or digest(calibration) != pair["calibrator_sha256"]:
        raise ValueError("Artifact hash mismatch")
    meta = json.loads(calibration.read_text())
    if meta["model_sha256"] != pair["model_sha256"]:
        raise ValueError("Calibrator belongs to another model")
    return lgb.Booster(model_file=str(model)), SplitConformal(meta["radius_seconds"])


def pin(root, pair):
    load_pair(root, pair)
    pending = root / "pin.tmp"
    dump(pending, pair)
    pending.replace(root / "simulation-pin.json")


def score(root, pair, rows):
    model, cal = load_pair(root, pair)
    intervals = [cal.interval(x) for x in predict(model, rows)]
    errors, covered, widths = [], [], []
    for (point, lower, upper), row in zip(intervals, rows, strict=True):
        actual = target(row)
        errors.append(abs(point-actual))
        covered.append(lower <= actual <= upper)
        widths.append(upper-lower)
    return dict(mae=mean(errors), coverage=mean(covered), width=mean(widths))


def evaluate(root, incumbent, challenger, rows):
    trips = len({r["trip"] for r in rows})
    report = dict(rows=len(rows), trips=trips,
                  cohort_sha256=sha256(json.dumps(rows, default=str, sort_keys=True).encode()).hexdigest())
    if trips < 10:
        return dict(report, decision="insufficient_data")
    old = score(root, incumbent, rows)
    new = score(root, challenger, rows)
    passed = new["mae"] < old["mae"] and new["coverage"] >= .8 and new["width"] <= 120
    return dict(report, incumbent=old, challenger=new, decision="accepted" if passed else "rejected")


def run(root):
    root.mkdir(parents=True, exist_ok=False)
    old = fit(root, "reference", 0, "constant")
    new = fit(root, "challenger", 7, "variable")
    pin(root, old)
    cutoff = START + timedelta(days=15)
    cases = {}
    for expected, pattern in (("rejected","constant"), ("insufficient_data","variable"), ("accepted","variable")):
        rows = eligible(fixture(14, pattern), cutoff)
        if expected == "insufficient_data":
            rows = rows[:3]
        card = evaluate(root, old, new, rows)
        if card["decision"] == "accepted":
            pin(root, new)
        current = json.loads((root / "simulation-pin.json").read_text())
        if card["decision"] != expected or current != (new if expected == "accepted" else old):
            raise RuntimeError(f"Unexpected simulated outcome for {expected}")
        cases[expected] = card
    pin(root, old)
    try:
        pin(root, dict(new, calibrator_sha256="invalid"))
    except ValueError:
        pass
    else:
        raise RuntimeError("Invalid artifacts passed verification")
    if json.loads((root / "simulation-pin.json").read_text()) != old:
        raise RuntimeError("Rollback or failure retention failed")
    report = dict(scope="synthetic local rehearsal", cutoff=cutoff.isoformat(), reference=old,
                  challenger=new, cases=cases, rollback_verified=True, failure_retention_verified=True)
    dump(root / "scorecard.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New isolated rehearsal directory")
    print(json.dumps(run(parser.parse_args().output), indent=2))
