"""Predictive insights (Day 21): sales forecast, churn risk and anomalies.

Read-only and open to every role, like /analytics. Each model reports
``available: false`` with a reason when the recorded history is too short;
see app/services/ml/ for the methods.
"""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.listing import PageParams, page_list, page_params
from app.core.permissions import require_role
from app.db.session import get_db
from app.schemas.common import APIResponse
from app.services import analytics
from app.services.ml import anomalies, churn, forecasting

router = APIRouter(prefix="/insights", tags=["Insights"])

readers = require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
ANOMALY_DEFAULT_DAYS = 90

AsOf = Query(default=None, description="Reference day (UTC). Default: today")
DateFrom = Query(default=None, description="First day (UTC). Default: 89 days before date_to")
DateTo = Query(default=None, description="Last day (UTC), inclusive. Default: today")


def _anomaly_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    if date_from is None:
        end = date_to or analytics.today_utc()
        date_from = end - timedelta(days=ANOMALY_DEFAULT_DAYS - 1)
    return analytics.resolve_period(date_from, date_to)


@router.get("/forecast", response_model=APIResponse)
def get_forecast(
    granularity: Literal[forecasting.GRANULARITIES] = Query(default="week"),
    metric: Literal[forecasting.METRICS] = Query(default="order_value"),
    horizon: int | None = Query(default=None, ge=1, description="Buckets to forecast. Default and maximum depend on granularity"),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    horizon = horizon or forecasting.DEFAULT_HORIZON[granularity]
    if horizon > forecasting.MAX_HORIZON[granularity]:
        raise HTTPException(status_code=422, detail=f"horizon can be at most {forecasting.MAX_HORIZON[granularity]} for {granularity}")
    return APIResponse(message="Sales forecast generated", data=forecasting.forecast(db, granularity, metric, horizon))


@router.get("/churn/summary", response_model=APIResponse)
def get_churn_summary(
    as_of: date | None = AsOf,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    result = churn.score(db, as_of or analytics.today_utc())
    return APIResponse(message="Churn risk summary generated", data=churn.summary(result))


@router.get("/churn", response_model=APIResponse)
def get_churn_customers(
    as_of: date | None = AsOf,
    risk_level: Literal[churn.LEVELS] | None = Query(default=None, description="Only customers at this risk level"),
    paging: PageParams = Depends(page_params),
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    customers = churn.score(db, as_of or analytics.today_utc())["customers"]
    if risk_level:
        customers = [c for c in customers if c["risk_level"] == risk_level]
    return APIResponse(message="Churn risk scores retrieved", data=page_list(churn.customers_out(customers), paging))


@router.get("/anomalies/days", response_model=APIResponse)
def get_unusual_days(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = _anomaly_period(date_from, date_to)
    return APIResponse(message="Unusual sales days checked", data=anomalies.unusual_days(db, start, end))


@router.get("/anomalies/orders", response_model=APIResponse)
def get_unusual_orders(
    date_from: date | None = DateFrom,
    date_to: date | None = DateTo,
    current_user: dict = Depends(readers),
    db: Session = Depends(get_db),
):
    start, end = _anomaly_period(date_from, date_to)
    return APIResponse(message="Unusual orders checked", data=anomalies.unusual_orders(db, start, end))
