# Predictive Insights: Forecasting, Churn Risk and Anomalies

Added on Day 21. Three models estimate what the recorded orders suggest about
the future and flag what stands out. They are small statistical methods
written in plain Python (`backend/app/services/ml/`), so:

- every number can be traced back to the orders behind it;
- no numerical library (NumPy, pandas, scikit-learn) is needed;
- no model guesses. When the history is too short, the response has
  `available: false` and a `reason`, and the page shows that reason.

A trained classifier was not used for churn: it needs labelled history
(customers known to have left), which a new system does not have. The models
below learn from whatever history exists and become more reliable as it grows.

All endpoints are `GET`, read-only and open to ADMIN, MANAGER, SALES and
ANALYST. Days are UTC days, and cancelled orders are ignored throughout.

## Sales forecast – `GET /insights/forecast`

| Parameter | Values | Default |
|---|---|---|
| `granularity` | `day`, `week`, `month` | `week` |
| `metric` | `order_value`, `orders` | `order_value` |
| `horizon` | 1 to 90 days, 26 weeks or 12 months | 30 days, 8 weeks or 6 months |

**History.** Order value (or count) per bucket, from the first bucket with an
order to the last *complete* one. The current bucket is left out because it
is only partly over and would look like a drop. Empty buckets count as zero.
At least 8 buckets are needed; at most the latest 400 are used.

**Model.** Holt's linear exponential smoothing with a damped trend:

```
level_t = a·y_t + (1 − a)·(level_{t−1} + φ·trend_{t−1})
trend_t = b·(level_t − level_{t−1}) + (1 − b)·φ·trend_{t−1}
forecast_{t+h} = level_t + (φ + φ² + … + φ^h)·trend_t
```

`a` (0.1–0.9), `b` (0–0.3) and `φ` (0.8–1) are picked by grid search to
minimise squared one-step-ahead errors. Damping (`φ` < 1) stops a recent trend
from being extrapolated forever. Seasonality is not modelled: that needs
several complete years of history.

**Range.** An 80% prediction interval from the standard deviation of the
one-step errors, widened for each step ahead as the model implies. Forecasts
and lower bounds never go below zero.

**Backtest.** The model is refitted without the latest buckets (up to a
quarter of the history, at most the horizon), forecasts them, and reports its
mean absolute error next to that of a naive forecast (repeating the last
value). `beats_naive: false` is shown as a warning on the page.

## Churn risk – `GET /insights/churn`, `GET /insights/churn/summary`

| Parameter | Meaning |
|---|---|
| `as_of` | Reference day; default today |
| `risk_level` | `low`, `medium` or `high` (list only) |
| `limit`, `offset` | Paging, as on the other lists (list only) |

For each customer with an order on or before `as_of`:

1. **Usual gap.** The average number of days between the distinct days they
   ordered on, blended with the typical gap of all repeat customers (the median
   of their average gaps) as if the customer had two extra gaps of that length:
   `expected_gap = (sum of own gaps + 2 × typical gap) / (own gaps + 2)`.
   One-time buyers get the typical gap; long-standing customers mostly their own.
2. **Risk.** If an active customer's next order arrives at random with that
   average gap, the chance they would have ordered again by now is
   `risk = 1 − exp(−days since last order / expected_gap)`.

| Level | Risk | Roughly |
|---|---|---|
| Low | below 0.5 | within 0.7 usual gaps of the last order |
| Medium | 0.5 to 0.8 | 0.7 to 1.6 usual gaps |
| High | 0.8 and above | more than 1.6 usual gaps: unusually long silence |

Each customer also gets `expected_next_order` and `days_overdue`. Customers
are listed highest risk first. The model needs at least one customer who
ordered on two different days.

## Anomalies – `GET /insights/anomalies/days`, `GET /insights/anomalies/orders`

Both take `date_from` and `date_to` (default: the last 90 days) and use the
modified z-score of Iglewicz and Hoaglin:

```
z = 0.6745 × (value − median) / MAD
```

MAD is the median absolute deviation. Unlike the mean and standard deviation,
median and MAD are not pulled around by the outliers being looked for. A value
is flagged when |z| > 3.5. If MAD is zero, the mean absolute deviation (× 1.2533)
is used; if that is zero too, all values are equal and nothing is flagged.

| Check | Compared with | Needs |
|---|---|---|
| Unusual days | The day's order value against the 28 days before it (days without orders count as zero; days before the first order are ignored) | 14 baseline days |
| Unusual orders | The order's total, on a log scale, against every order in the 365 days up to the end of the period | 20 orders |

Each flagged item says whether it is higher or lower than usual and shows
the typical value it was compared with.

## Using the results

- A forecast is a range, not a promise. Check the backtest before relying on it.
- A high churn risk means "this customer is quiet for them": a prompt to get in
  touch, not proof they have left.
- An anomaly may be good news (a large order) or a data problem (a mistyped
  total). Open the order and check it.

## Tests

- `backend/tests/test_insights.py`: exact results on hand-built histories (a
  straight line is forecast exactly, churn risks computed by hand, seeded spikes
  and drops found) and the "not enough history" cases.
- `e2e/check_insights.mjs`: seeds dated history into the E2E database
  (`e2e/seed_history.py`) and compares every panel on the Insights page with
  the API.
