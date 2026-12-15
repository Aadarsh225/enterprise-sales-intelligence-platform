"""Customer clustering with k-means on RFM measures (Day 32).

RFM segments (app/services/rfm.py) put customers into fixed, rule-based
boxes. Clustering instead lets the data decide which groups exist.

Features
--------
For every customer scored by RFM (at least one non-cancelled order on or
before the reference day):
- **recency**: days since the last order;
- **frequency**: log(1 + number of orders);
- **monetary**: log(1 + total order value).

The logarithms stop a few very large customers from dominating. Each feature
is then standardised (z-score), so the three count equally. A feature that is
the same for everybody carries no information and is left at 0.

Algorithm
---------
Plain k-means (Lloyd's algorithm), with no randomness, so the same data
always gives the same clusters:
- initialisation: farthest-point seeding, starting from the customer nearest
  the overall mean;
- then the usual assign-and-update iterations until nothing changes (at most
  MAX_ITERATIONS);
- ties go to the lower-numbered centre or customer.

The number of clusters is the caller's ``k`` or, by default, the k from 2 to
MAX_AUTO_K with the best mean silhouette score. Silhouette compares each
customer's distance to its own cluster with its distance to the nearest other
cluster: 1 is perfectly separated, around 0 means overlapping clusters. With
many customers the score is computed on an evenly spread sample of at most
SILHOUETTE_SAMPLE customers.

Clusters are numbered by total order value, largest first. Each has a
profile, a plain description of how its averages compare with all customers.
Members are listed with the same fields as the RFM customer list.
"""
import math
from decimal import Decimal

from app.db.errors import money_out
from app.services import rfm

MIN_K = 2
MAX_K = 8
MAX_AUTO_K = 6
MAX_ITERATIONS = 100
SILHOUETTE_SAMPLE = 600
FEATURES = ("recency_days", "frequency", "monetary")


class ClusteringError(ValueError):
    """The requested k cannot be used with this data."""


# --------------------------------------------------------------------------- #
# Maths
# --------------------------------------------------------------------------- #

def _distance(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def _standardise(rows: list[tuple[float, ...]]) -> list[tuple[float, ...]]:
    n = len(rows)
    columns = list(zip(*rows))
    scaled = []
    for column in columns:
        mean = sum(column) / n
        sd = math.sqrt(sum((v - mean) ** 2 for v in column) / n)
        scaled.append([(v - mean) / sd if sd > 1e-12 else 0.0 for v in column])
    return list(zip(*scaled))


def _nearest(point: tuple[float, ...], centres: list[tuple[float, ...]]) -> int:
    best, best_distance = 0, math.inf
    if len(point) == 3:  # the customer features: unrolled, this is the hot loop
        x, y, z = point
        for index, (a, b, c) in enumerate(centres):
            distance = (x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2
            if distance < best_distance:
                best, best_distance = index, distance
        return best
    for index, centre in enumerate(centres):
        distance = _distance(point, centre)
        if distance < best_distance:
            best, best_distance = index, distance
    return best


def kmeans(points: list[tuple[float, ...]], k: int) -> list[int]:
    """Cluster index (0..k-1) for every point; deterministic."""
    dims = len(points[0])
    mean = tuple(sum(p[d] for p in points) / len(points) for d in range(dims))
    first = min(range(len(points)), key=lambda i: (_distance(points[i], mean), i))
    centres = [points[first]]
    closest = [_distance(p, centres[0]) for p in points]
    while len(centres) < k:
        far = max(range(len(points)), key=lambda i: (closest[i], -i))
        centres.append(points[far])
        closest = [min(c, _distance(p, points[far])) for c, p in zip(closest, points)]

    labels = [-1] * len(points)
    for _ in range(MAX_ITERATIONS):
        updated = [_nearest(p, centres) for p in points]
        if updated == labels:
            break
        labels = updated
        for index in range(k):
            members = [p for p, label in zip(points, labels) if label == index]
            if members:  # an emptied cluster keeps its old centre
                centres[index] = tuple(sum(m[d] for m in members) / len(members) for d in range(dims))
    return labels


class _Sample:
    """An evenly spread sample of the points and its pairwise distances, shared by every k tried."""

    def __init__(self, points: list[tuple[float, ...]]):
        step = max(1, math.ceil(len(points) / SILHOUETTE_SAMPLE))
        self.indexes = list(range(0, len(points), step))
        chosen = [points[i] for i in self.indexes]
        self.distances = [[math.sqrt(_distance(p, q)) for q in chosen] for p in chosen]


def silhouette(points: list[tuple[float, ...]], labels: list[int], sample: _Sample | None = None) -> float:
    """Mean silhouette over an evenly spread sample of the points."""
    sample = sample or _Sample(points)
    labels = [labels[i] for i in sample.indexes]
    groups = sorted(set(labels))
    if len(groups) < 2:
        return 0.0
    total = 0.0
    for i, row in enumerate(sample.distances):
        sums = dict.fromkeys(groups, 0.0)
        counts = dict.fromkeys(groups, 0)
        for j, distance in enumerate(row):
            if i != j:
                sums[labels[j]] += distance
                counts[labels[j]] += 1
        own = labels[i]
        if counts[own] == 0:
            continue  # a singleton scores 0
        a = sums[own] / counts[own]
        b = min(sums[g] / counts[g] for g in groups if g != own and counts[g])
        total += (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return total / len(labels)


# --------------------------------------------------------------------------- #
# Clusters of customers
# --------------------------------------------------------------------------- #

def _features(customer: dict) -> tuple[float, float, float]:
    return (
        float(customer["recency_days"]),
        math.log1p(customer["frequency"]),
        math.log1p(float(customer["monetary"])),
    )


PROFILE_BAND = 0.25  # standard deviations from the average that still count as typical


def _profile(centre: tuple[float, ...]) -> str:
    """Describe a cluster by its standardised centre (0 = the average customer).

    Only clear differences are named; a cluster near the average on every
    measure is "Typical customers".
    """
    recency, frequency, monetary = centre
    words = []
    if recency < -PROFILE_BAND:
        words.append("recent")
    elif recency > PROFILE_BAND:
        words.append("lapsed")
    if frequency > PROFILE_BAND:
        words.append("frequent")
    elif frequency < -PROFILE_BAND:
        words.append("infrequent")
    if monetary > PROFILE_BAND:
        words.append("high-spending")
    elif monetary < -PROFILE_BAND:
        words.append("low-spending")
    if not words:
        return "Typical customers"
    return ", ".join(words).capitalize() + " customers"


def cluster_customers(customers: list[dict], k: int | None = None) -> dict:
    """Clusters for RFM-scored customers (rfm.score_customers); adds "cluster" to each customer."""
    if k is not None and not MIN_K <= k <= MAX_K:
        raise ClusteringError(f"k must be between {MIN_K} and {MAX_K}")
    result = {"customers": len(customers), "k": None, "k_selection": "fixed" if k else "auto", "silhouette": None, "candidates": [], "clusters": []}
    raw = [_features(c) for c in customers]
    distinct = len(set(raw))
    if distinct < MIN_K:
        result["note"] = "At least two customers with different order histories are needed to form clusters."
        return result
    if k is not None and k > distinct:
        raise ClusteringError(f"Only {distinct} customers have distinct order histories; choose k of at most {distinct}")

    points = _standardise(raw)
    sample = _Sample(points)
    if k is not None:
        labels = kmeans(points, k)
        score = silhouette(points, labels, sample)
        result["candidates"] = [{"k": k, "silhouette": round(score, 3)}]
    else:
        best = None
        for candidate in range(MIN_K, min(MAX_AUTO_K, distinct) + 1):
            candidate_labels = kmeans(points, candidate)
            candidate_score = silhouette(points, candidate_labels, sample)
            result["candidates"].append({"k": candidate, "silhouette": round(candidate_score, 3)})
            if best is None or candidate_score > best[0] + 1e-9:
                best = (candidate_score, candidate, candidate_labels)
        score, k, labels = best

    total_value = sum((c["monetary"] for c in customers), Decimal("0"))
    groups = []
    for index in sorted(set(labels)):
        members = [i for i, label in enumerate(labels) if label == index]
        value = sum((customers[i]["monetary"] for i in members), Decimal("0"))
        centre = tuple(sum(points[i][d] for i in members) / len(members) for d in range(3))
        groups.append((value, index, members, centre))
    groups.sort(key=lambda g: (-g[0], g[1]))

    for number, (value, _, members, centre) in enumerate(groups, start=1):
        count = len(members)
        for i in members:
            customers[i]["cluster"] = number
        result["clusters"].append(
            {
                "cluster": number,
                "profile": _profile(centre),
                "customers": count,
                "share_percent": round(count * 100 / len(customers), 1),
                "monetary": money_out(value),
                "monetary_share_percent": round(float(value * 100 / total_value), 1) if total_value else 0.0,
                "average_recency_days": round(sum(customers[i]["recency_days"] for i in members) / count, 1),
                "average_frequency": round(sum(customers[i]["frequency"] for i in members) / count, 2),
                "average_monetary": money_out(value / count),
            }
        )
    result["k"] = len(groups)
    result["silhouette"] = round(score, 3)
    return result


def clusters_for(db, as_of, k: int | None = None) -> tuple[dict, list[dict]]:
    """(summary, customers with their cluster) as of a UTC day."""
    customers = rfm.score_customers(db, as_of)
    summary = cluster_customers(customers, k)
    summary = {"as_of": as_of.isoformat(), **summary, "features": list(FEATURES)}
    return summary, customers
