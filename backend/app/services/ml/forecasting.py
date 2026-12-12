"""Sales forecasting with damped-trend exponential smoothing.

Method
------
The history is the order value (or order count) of non-cancelled orders per
complete UTC day, week or month, from the first bucket with an order up to the
last *complete* bucket: the current, partly elapsed bucket is left out because
it would look like a drop in sales.

The model is Holt's linear method with a damped trend (Gardner & McKenzie):

    level_t = a * y_t + (1 - a) * (level_{t-1} + phi * trend_{t-1})
    trend_t = b * (level_t - level_{t-1}) + (1 - b) * phi * trend_{t-1}
    forecast_{t+h} = level_t + (phi + phi^2 + ... + phi^h) * trend_t

a, b and phi are chosen by grid search to minimise the squared one-step-ahead
errors. The prediction interval uses the standard deviation of those errors,
widened with the horizon as the model implies (Hyndman et al., *Forecasting
with Exponential Smoothing*, class 1 variance). Forecasts and lower bounds are
never below zero.

A backtest refits the model without the most recent buckets, forecasts them,
and compares its mean absolute error with a naive forecast (the last value
repeated), so users can judge whether the model beats the obvious guess.

No seasonality is modelled: that needs several complete years of history.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import sqrt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.sales import Order
from app.services.analytics import _bucket_start, _next_bucket, today_utc

METRICS = ("order_value", "orders")
GRANULARITIES = ("day", "week", "month")
MIN_HISTORY = 8
MAX_HISTORY = 400
MAX_HORIZON = {"day": 90, "week": 26, "month": 12}
DEFAULT_HORIZON = {"day": 30, "week": 8, "month": 6}
INTERVAL = 80
Z_80 = 1.2816

ALPHAS = tuple(round(0.1 * i, 1) for i in range(1, 10))
BETAS = (0.0, 0.05, 0.1, 0.2, 0.3)
PHIS = (0.8, 0.9, 0.95, 0.98, 1.0)

METHOD = "Damped-trend exponential smoothing (Holt)"
UNITS = {"day": "days", "week": "weeks", "month": "months"}


@dataclass
class Fit:
    alpha: float
    beta: float
    phi: float
    level: float
    trend: float
    sse: float
    errors: list[float]

    def forecast(self, horizon: int) -> list[float]:
        values, damp = [], 0.0
        for h in range(1, horizon + 1):
            damp += self.phi**h
            values.append(self.level + damp * self.trend)
        return values

    def sigma(self) -> float:
        n = len(self.errors)
        return sqrt(sum(e * e for e in self.errors) / n) if n else 0.0

    def spread(self, h: int) -> float:
        """Standard deviation of the h-step forecast error."""
        total, damp = 1.0, 0.0
        for j in range(1, h):
            damp += self.phi**j
            total += (self.alpha * (1 + self.beta * damp)) ** 2
        return self.sigma() * sqrt(total)


def _run(series: list[float], alpha: float, beta: float, phi: float) -> Fit:
    # Start from the second value with the first difference as trend; score from the third.
    level = series[1]
    trend = series[1] - series[0]
    errors = []
    for y in series[2:]:
        predicted = level + phi * trend
        errors.append(y - predicted)
        new_level = alpha * y + (1 - alpha) * predicted
        trend = beta * (new_level - level) + (1 - beta) * phi * trend
        level = new_level
    return Fit(alpha, beta, phi, level, trend, sum(e * e for e in errors), errors)


def fit(series: list[float]) -> Fit:
    """Grid-search the smoothing parameters; ties prefer the simpler (earlier) model."""
    best = None
    for phi in PHIS:
        for beta in BETAS:
            for alpha in ALPHAS:
                candidate = _run(series, alpha, beta, phi)
                if best is None or candidate.sse < best.sse - 1e-9:
                    best = candidate
    return best


def _mean_abs(errors: list[float]) -> float:
    return sum(abs(e) for e in errors) / len(errors)


def backtest(series: list[float], horizon: int) -> dict | None:
    hold = min(horizon, len(series) // 4)
    if hold < 1 or len(series) - hold < MIN_HISTORY:
        return None
    train, actual = series[:-hold], series[-hold:]
    predicted = [max(0.0, v) for v in fit(train).forecast(hold)]
    model_mae = _mean_abs([a - p for a, p in zip(actual, predicted)])
    naive_mae = _mean_abs([a - train[-1] for a in actual])
    nonzero = [(a, p) for a, p in zip(actual, predicted) if a]
    return {
        "periods": hold,
        "mae": round(model_mae, 2),
        "naive_mae": round(naive_mae, 2),
        "mape_percent": round(100 * sum(abs(a - p) / abs(a) for a, p in nonzero) / len(nonzero), 1) if nonzero else None,
        "beats_naive": model_mae < naive_mae,
    }


def history(db: Session, granularity: str, metric: str, today: date) -> list[tuple[date, float]]:
    """Complete buckets from the first one with an order up to the one before today's."""
    utc_day = func.timezone("UTC", Order.order_date)
    bucket = func.date_trunc(granularity, utc_day)
    value = func.coalesce(func.sum(Order.total_amount), 0) if metric == "order_value" else func.count(Order.id)
    current = _bucket_start(today, granularity)
    rows = db.execute(
        select(bucket, value).where(Order.order_status != "CANCELLED").group_by(bucket).order_by(bucket)
    ).all()
    found = {r[0].date(): float(Decimal(r[1])) for r in rows if r[0].date() < current}
    if not found:
        return []
    buckets, cursor = [], min(found)
    while cursor < current:
        buckets.append(cursor)
        cursor = _next_bucket(cursor, granularity)
    buckets = buckets[-MAX_HISTORY:]
    return [(b, found.get(b, 0.0)) for b in buckets]


def _round(value: float, metric: str) -> float:
    return round(value, 2) if metric == "order_value" else round(value, 1)


def forecast(db: Session, granularity: str, metric: str, horizon: int, today: date | None = None) -> dict:
    today = today or today_utc()
    points = history(db, granularity, metric, today)
    result = {
        "granularity": granularity,
        "metric": metric,
        "horizon": horizon,
        "method": METHOD,
        "interval_percent": INTERVAL,
        "history": [{"period_start": b.isoformat(), "value": _round(v, metric)} for b, v in points],
    }
    if len(points) < MIN_HISTORY:
        return {
            **result,
            "available": False,
            "reason": f"A forecast needs at least {MIN_HISTORY} complete {UNITS[granularity]} of order history; "
            f"{len(points)} {'is' if len(points) == 1 else 'are'} recorded.",
            "model": None,
            "forecast": [],
            "backtest": None,
        }

    series = [v for _, v in points]
    model = fit(series)
    cursor = _next_bucket(points[-1][0], granularity)
    future = []
    for h, value in enumerate(model.forecast(horizon), start=1):
        spread = Z_80 * model.spread(h)
        future.append(
            {
                "period_start": cursor.isoformat(),
                "value": _round(max(0.0, value), metric),
                "lower": _round(max(0.0, value - spread), metric),
                "upper": _round(max(0.0, value + spread), metric),
            }
        )
        cursor = _next_bucket(cursor, granularity)
    return {
        **result,
        "available": True,
        "reason": None,
        "model": {"alpha": model.alpha, "beta": model.beta, "phi": model.phi, "residual_sd": _round(model.sigma(), metric)},
        "forecast": future,
        "backtest": backtest(series, horizon),
    }
