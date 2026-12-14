
from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.customers import router as customers_router
from app.api.products import router as products_router
from app.api.orders import router as orders_router
from app.api.auth import router as auth_router
from app.api.categories import router as categories_router
from app.api.suppliers import router as suppliers_router
from app.api.payments import router as payments_router
from app.api.inventory import router as inventory_router
from app.api.departments import router as departments_router
from app.api.employees import router as employees_router
from app.api.sales_targets import router as sales_targets_router
from app.api.audit_logs import router as audit_logs_router
from app.api.customer_addresses import router as customer_addresses_router
from app.api.customer_history import router as customer_history_router
from app.api.imports import router as imports_router
from app.api.data_quality import router as data_quality_router
from app.api.analytics import router as analytics_router
from app.api.insights import router as insights_router
from app.api.monitoring import router as monitoring_router
from app.api.users import router as users_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(customers_router)
api_router.include_router(customer_addresses_router)
api_router.include_router(customer_history_router)
api_router.include_router(products_router)
api_router.include_router(categories_router)
api_router.include_router(suppliers_router)
api_router.include_router(orders_router)
api_router.include_router(payments_router)
api_router.include_router(inventory_router)
api_router.include_router(departments_router)
api_router.include_router(employees_router)
api_router.include_router(sales_targets_router)
api_router.include_router(audit_logs_router)
api_router.include_router(imports_router)
api_router.include_router(data_quality_router)
api_router.include_router(analytics_router)
api_router.include_router(insights_router)
api_router.include_router(monitoring_router)
api_router.include_router(users_router)
api_router.include_router(auth_router)
