"""All SQLAlchemy models. Importing this package registers every table on
Base.metadata, which Alembic uses to compare models with the database."""
from app.models.audit import AuditLog
from app.models.customers import Customer, CustomerAddress
from app.models.imports import ImportBatch
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.organization import Department, Employee, SalesTarget
from app.models.products import Category, Product, Supplier
from app.models.sales import Order, OrderItem, Payment, order_number_seq
from app.models.sessions import RefreshToken

__all__ = [
    "AuditLog",
    "Category",
    "Customer",
    "CustomerAddress",
    "DEFAULT_LOCATION_CODE",
    "Department",
    "Employee",
    "ImportBatch",
    "Inventory",
    "InventoryTransaction",
    "Order",
    "OrderItem",
    "Payment",
    "Permission",
    "Product",
    "RefreshToken",
    "Role",
    "RolePermission",
    "SalesTarget",
    "Supplier",
    "User",
    "UserRole",
    "order_number_seq",
]
