"""Fixed 80% nominal split-conformal intervals for remaining seconds."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite


def _finite_seconds(value: float, name: str) -> float:
    if isinstance(value, (str, bytes, bool)) or value is None or not isfinite(value):
        raise ValueError(f"{name} must be finite seconds")
    return float(value)


@dataclass(frozen=True)
class SplitConformal:
    radius_seconds: float

    def __post_init__(self) -> None:
        radius = _finite_seconds(self.radius_seconds, "radius")
        if radius < 0:
            raise ValueError("radius must be nonnegative")

    @classmethod
    def fit(cls, calibration_pairs: Iterable[tuple[float, float]]) -> "SplitConformal":
        """Fit from (raw model prediction, observed remaining seconds) pairs."""
        residuals = []
        for prediction, observed in calibration_pairs:
            point = max(0.0, _finite_seconds(prediction, "prediction"))
            actual = _finite_seconds(observed, "observation")
            if actual < 0:
                raise ValueError("observation must be nonnegative")
            residuals.append(abs(point - actual))

        # Exact integer ceiling of four fifths of n + 1, without float rounding.
        rank = (4 * (len(residuals) + 1) + 4) // 5
        if rank > len(residuals):
            raise ValueError("at least four calibration pairs are required for a finite interval")
        return cls(sorted(residuals)[rank - 1])

    def interval(self, prediction: float) -> tuple[float, float, float]:
        """Return the clipped point estimate and ordered lower and upper bounds."""
        point = max(0.0, _finite_seconds(prediction, "prediction"))
        upper = _finite_seconds(point + self.radius_seconds, "upper bound")
        return point, max(0.0, point - self.radius_seconds), upper
