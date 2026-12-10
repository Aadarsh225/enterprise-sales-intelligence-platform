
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

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(customers_router)
api_router.include_router(products_router)
api_router.include_router(categories_router)
api_router.include_router(suppliers_router)
api_router.include_router(orders_router)
api_router.include_router(payments_router)
api_router.include_router(inventory_router)
api_router.include_router(auth_router)
