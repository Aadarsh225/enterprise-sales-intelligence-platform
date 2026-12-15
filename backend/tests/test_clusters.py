"""Customer clustering (Day 32): the k-means maths and /analytics/clusters."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models import Order
from app.services import clusters

API = settings.API_V1_PREFIX
client = TestClient(app)
AS_OF = "2026-06-30"


def customer(code: str, recency: int, frequency: int, monetary: str) -> dict:
    return {"customer_code": code, "recency_days": recency, "frequency": frequency, "monetary": Decimal(monetary)}


# Two obvious groups: recent big spenders and long-gone small buyers.
GROUPS = [customer(f"A{i}", 3 + i, 12 + i, f"{9000 + 100 * i}.00") for i in range(5)] + [
    customer(f"B{i}", 300 + 5 * i, 1, f"{40 + i}.00") for i in range(6)
]


# --------------------------------------------------------------------------- #
# Maths
# --------------------------------------------------------------------------- #

def test_kmeans_separates_obvious_groups_and_is_deterministic():
    points = [(0.0, 0.1), (0.2, 0.0), (0.1, 0.2), (5.0, 5.1), (5.2, 4.9), (4.9, 5.0)]
    labels = clusters.kmeans(points, 2)
    assert len(set(labels[:3])) == 1 and len(set(labels[3:])) == 1 and labels[0] != labels[3]
    assert clusters.kmeans(points, 2) == labels


def test_silhouette_is_high_for_separated_and_low_for_mixed_clusters():
    points = [(0.0,), (0.1,), (10.0,), (10.1,)]
    assert clusters.silhouette(points, [0, 0, 1, 1]) > 0.9
    assert clusters.silhouette(points, [0, 1, 0, 1]) < 0


def test_auto_k_finds_the_two_groups_numbered_by_value():
    customers = [dict(c) for c in GROUPS]
    result = clusters.cluster_customers(customers)

    assert (result["k"], result["k_selection"], result["customers"]) == (2, "auto", 11)
    assert [c["k"] for c in result["candidates"]] == [2, 3, 4, 5, 6]
    assert result["silhouette"] == max(c["silhouette"] for c in result["candidates"])
    first, second = result["clusters"]
    assert (first["cluster"], first["customers"], first["profile"]) == (1, 5, "Recent, frequent, high-spending customers")
    assert (second["cluster"], second["customers"], second["profile"]) == (2, 6, "Lapsed, infrequent, low-spending customers")
    assert first["monetary"] == 46000.0
    assert (first["average_recency_days"], first["average_frequency"], first["average_monetary"]) == (5.0, 14.0, 9200.0)
    assert first["share_percent"] + second["share_percent"] == 100.0
    assert {c["customer_code"][0] for c in customers if c["cluster"] == 1} == {"A"}


def test_a_fixed_k_is_used_as_given():
    result = clusters.cluster_customers([dict(c) for c in GROUPS], k=3)
    assert (result["k"], result["k_selection"], len(result["clusters"])) == (3, "fixed", 3)
    assert sum(c["customers"] for c in result["clusters"]) == 11


@pytest.mark.parametrize(
    "centre, profile",
    [
        ((0.1, -0.2, 0.2), "Typical customers"),
        ((-1.0, 0.0, 0.0), "Recent customers"),
        ((0.9, 0.0, -0.6), "Lapsed, low-spending customers"),
        ((0.0, 0.5, 0.0), "Frequent customers"),
    ],
)
def test_profiles_name_only_clear_differences(centre, profile):
    assert clusters._profile(centre) == profile


def test_too_few_distinct_customers():
    same = [customer("S1", 5, 2, "10.00"), customer("S2", 5, 2, "10.00")]
    result = clusters.cluster_customers(same)
    assert result["clusters"] == [] and result["k"] is None and "At least two customers" in result["note"]
    assert clusters.cluster_customers([])["clusters"] == []

    with pytest.raises(clusters.ClusteringError, match="at most 2"):
        clusters.cluster_customers([customer("X", 1, 1, "1.00"), customer("Y", 9, 3, "90.00")], k=3)


def test_a_constant_feature_does_not_break_scaling():
    customers = [customer(f"C{i}", 10, 1, f"{v}.00") for i, v in enumerate([10, 11, 12, 900, 950, 1000])]
    result = clusters.cluster_customers(customers, k=2)
    assert sorted(c["customers"] for c in result["clusters"]) == [3, 3]


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

@pytest.fixture
def add_order(db):
    def _add(owner, when: str, total: str, status: str = "DELIVERED") -> None:
        db.add(
            Order(
                order_number=f"T-{uuid.uuid4().hex[:10]}",
                customer_id=owner.id,
                order_status=status,
                order_date=datetime.fromisoformat(when).replace(tzinfo=timezone.utc),
                subtotal=Decimal(total),
                total_amount=Decimal(total),
            )
        )
        db.commit()

    return _add


@pytest.fixture
def two_groups(make_customer, add_order):
    for i in range(4):
        big = make_customer(f"CL-BIG-{i}")
        for n in range(8 + i):
            add_order(big, f"2026-06-{10 + n:02}T12:00:00", "1500.00")
    for i in range(5):
        small = make_customer(f"CL-SMALL-{i}")
        add_order(small, f"2025-0{1 + i}-15T09:00:00", "20.00")
        add_order(small, "2026-06-01T00:00:00", "5000.00", status="CANCELLED")  # ignored
    add_order(make_customer("CL-LATER"), "2026-07-15T09:00:00", "999.00")  # after as_of


def get(path: str, headers, status: int = 200, **params):
    response = client.get(f"{API}/analytics/{path}", params=params, headers=headers)
    assert response.status_code == status, response.text
    return response.json()["data"] if status == 200 else response.json()


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "SALES", "ANALYST"])
def test_every_role_can_read_clusters(headers_for_role, role):
    data = get("clusters", headers_for_role(role), as_of=AS_OF)
    assert data["clusters"] == [] and data["customers"] == 0


def test_clusters_require_a_role(no_role_headers):
    get("clusters", no_role_headers, 403)
    get("clusters/customers", no_role_headers, 403)


def test_clusters_endpoint(admin_headers, two_groups):
    data = get("clusters", admin_headers, as_of=AS_OF)
    assert (data["as_of"], data["customers"], data["k"], data["features"]) == (AS_OF, 9, 2, ["recency_days", "frequency", "monetary"])
    big, small = data["clusters"]
    assert (big["customers"], big["monetary"], big["profile"]) == (4, 57000.0, "Recent, frequent, high-spending customers")
    assert (small["customers"], small["monetary"], small["average_frequency"]) == (5, 100.0, 1.0)


def test_cluster_members_are_paged_and_filtered(admin_headers, two_groups):
    members = get("clusters/customers", admin_headers, as_of=AS_OF, cluster=2, limit=2, offset=0)
    assert (members["total"], len(members["items"])) == (5, 2)
    assert {m["cluster"] for m in members["items"]} == {2}
    assert members["items"][0]["monetary"] == 20.0

    everyone = get("clusters/customers", admin_headers, as_of=AS_OF)
    assert [m["customer_code"] for m in everyone][:2] == ["CL-BIG-3", "CL-BIG-2"]
    assert len(everyone) == 9


def test_fixed_k_and_invalid_requests(admin_headers, two_groups):
    assert get("clusters", admin_headers, as_of=AS_OF, k=3)["k"] == 3
    get("clusters", admin_headers, 422, k=1)
    get("clusters", admin_headers, 422, k=9)
    get("clusters/customers", admin_headers, 422, cluster=0)
    get("clusters", admin_headers, 422, as_of="2026-13-01")


def test_k_larger_than_the_distinct_customers_is_422(admin_headers, make_customer, add_order):
    add_order(make_customer("CL-ONE"), "2026-06-01T00:00:00", "10.00")
    add_order(make_customer("CL-TWO"), "2026-05-01T00:00:00", "99.00")
    detail = get("clusters", admin_headers, 422, as_of=AS_OF, k=4)["detail"]
    assert "choose k of at most 2" in detail

