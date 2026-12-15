"""Sales analytics and RFM segmentation endpoints (Day 20).

All read-only and open to every role: they report on the business as a whole
and expose no personal data beyond customer names and codes that every role
can already list. Periods are whole UTC days; see app/services/analytics.py
for the exact definitions.
"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.listing import PageParams, page_list, page_params
from app.core.permissions import require_role
from app.db.session import get_db
from app.schemas.common import APIResponse
from app.services import analytics, clusters, cohorts, regions, rfm, turnover

router = APIRouter(prefix="/analytics", tags=["Analytics"])

ALL_ROLES = ("ADMIN", "MANAGER", "SALES", "ANALYST")
readers = require_role(*ALL_ROLES)

DateFrom = Query(default=None, description="First day of the period (UTC). Default: 29 days before date_to")
DateTo = Query(default=None, description="Last day of the period (UTC), inclusive. Default: today")
Limit = Query(default=10, ge=1, le=100, description="Number of rows to return")


@router.get("/summary", response_model=APIResponse)
def get_summary(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Sales summary generated", data=analytics.summary(db, start, end))


@router.get("/trend", response_model=APIResponse)
def get_trend(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    granularity: Literal[analytics.GRANULARITIES] = Query(default="day"),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Sales trend generated", data=analytics.trend(db, start, end, granularity))


@router.get("/status", response_model=APIResponse)
def get_status_breakdown(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Order status breakdown generated", data=analytics.status_breakdown(db, start, end))


@router.get("/top-products", response_model=APIResponse)
def get_top_products(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    limit: int = Limit,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Top products generated", data=analytics.top_products(db, start, end, limit))


@router.get("/top-customers", response_model=APIResponse)
def get_top_customers(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    limit: int = Limit,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Top customers generated", data=analytics.top_customers(db, start, end, limit))


@router.get("/categories", response_model=APIResponse)
def get_categories(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Category breakdown generated", data=analytics.by_category(db, start, end))


@router.get("/salespeople", response_model=APIResponse)
def get_salespeople(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Salesperson breakdown generated", data=analytics.by_salesperson(db, start, end))


@router.get("/regions", response_model=APIResponse)
def get_regions(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    level: Literal[regions.LEVELS] = Query(default="country", description="Group by country, state or city"),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    """Order value by the customer's region (added Day 31); see app/services/regions.py."""
    start, end = analytics.resolve_period(date_from, date_to)
    return APIResponse(message="Regional breakdown generated", data=regions.by_region(db, start, end, level))


@router.get("/cohorts", response_model=APIResponse)
def get_cohorts(
    months: int = Query(default=cohorts.DEFAULT_MONTHS, ge=1, le=cohorts.MAX_MONTHS, description="Number of monthly cohorts"),
    month_to: str | None = Query(
        default=None, pattern=r"^\d{4}-\d{2}$", description="Last month of the report (YYYY-MM, UTC). Default: this month"
    ),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    """Monthly customer cohorts and their retention (added Day 31); see app/services/cohorts.py."""
    return APIResponse(message="Cohort retention generated", data=cohorts.retention(db, months, month_to))


@router.get("/inventory-turnover", response_model=APIResponse)
def get_inventory_turnover(
    date_from: date | None = Query(default=None, description="First day of the period (UTC). Default: 89 days before date_to"),
    date_to: date | None = DateTo,
    sort: Literal[turnover.SORTS] = Query(default="fastest", description="fastest or slowest moving first"),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    """Stock turnover per product from the inventory ledger (added Day 31); see app/services/turnover.py."""
    start, end = turnover.resolve(date_from, date_to)
    return APIResponse(message="Inventory turnover generated", data=turnover.inventory_turnover(db, start, end, sort))


@router.get("/rfm/segments", response_model=APIResponse)
def get_rfm_segments(
    as_of: date | None = Query(default=None, description="Reference day (UTC). Default: today"),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    reference = as_of or analytics.today_utc()
    customers = rfm.score_customers(db, reference)
    return APIResponse(
        message="Customer segments generated",
        data={"as_of": reference.isoformat(), "customers": len(customers), "segments": rfm.segment_summary(customers)},
    )


@router.get("/rfm", response_model=APIResponse)
def get_rfm_customers(
    as_of: date | None = Query(default=None, description="Reference day (UTC). Default: today"),
    segment: Literal[rfm.SEGMENTS] | None = Query(default=None, description="Only customers in this segment"),
    paging: PageParams = Depends(page_params),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    reference = as_of or analytics.today_utc()
    customers = rfm.score_customers(db, reference)
    if segment:
        customers = [c for c in customers if c["segment"] == segment]
    customers.sort(key=lambda c: (-c["monetary"], c["customer_code"]))
    return APIResponse(message="Customer RFM scores retrieved", data=page_list(rfm.customers_out(customers), paging))


ClusterK = Query(
    default=None,
    ge=clusters.MIN_K,
    le=clusters.MAX_K,
    description=f"Number of clusters. Default: chosen by silhouette score ({clusters.MIN_K}-{clusters.MAX_AUTO_K})",
)


def _clusters(db: Session, as_of: date | None, k: int | None) -> tuple[dict, list[dict]]:
    try:
        return clusters.clusters_for(db, as_of or analytics.today_utc(), k)
    except clusters.ClusteringError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/clusters", response_model=APIResponse)
def get_customer_clusters(
    as_of: date | None = Query(default=None, description="Reference day (UTC). Default: today"),
    k: int | None = ClusterK,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    """K-means clusters of customers on recency, frequency and spend (added Day 32); see app/services/clusters.py."""
    summary, _ = _clusters(db, as_of, k)
    return APIResponse(message="Customer clusters generated", data=summary)


@router.get("/clusters/customers", response_model=APIResponse)
def get_cluster_customers(
    as_of: date | None = Query(default=None, description="Reference day (UTC). Default: today"),
    k: int | None = ClusterK,
    cluster: int | None = Query(default=None, ge=1, description="Only customers in this cluster (numbered as in /analytics/clusters)"),
    paging: PageParams = Depends(page_params),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    """Customers with their cluster, highest spend first; the same as_of and k give the same clusters."""
    _, customers = _clusters(db, as_of, k)
    customers = [c for c in customers if "cluster" in c and (cluster is None or c["cluster"] == cluster)]
    customers.sort(key=lambda c: (-c["monetary"], c["customer_code"]))
    return APIResponse(message="Clustered customers retrieved", data=page_list(rfm.customers_out(customers), paging))
