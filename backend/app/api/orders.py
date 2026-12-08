
from fastapi import APIRouter, Depends, HTTPException
from app.schemas.order import OrderCreate
from app.schemas.common import APIResponse
from app.core.permissions import require_role

router = APIRouter(prefix="/orders", tags=["Orders"])

# Temporary in-memory storage
orders: dict[int, dict] = {}
next_order_id = 1


@router.post("", response_model=APIResponse, status_code=201)
def create_order(
    order: OrderCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER", "SALES")),
):
    global next_order_id

    order_items = []
    total_amount = 0.0

    for index, item in enumerate(order.items, start=1):
        subtotal = round(item.quantity * item.unit_price, 2)
        total_amount += subtotal

        order_items.append({
            "id": index,
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": subtotal,
        })

    new_order = {
        "id": next_order_id,
        "customer_id": order.customer_id,
        "order_number": f"ORD-{next_order_id:05d}",
        "status": "PENDING",
        "items": order_items,
        "total_amount": round(total_amount, 2),
        "shipping_address": order.shipping_address,
        "billing_address": order.billing_address,
        "notes": order.notes,
    }

    orders[next_order_id] = new_order
    next_order_id += 1

    return APIResponse(
        message="Order created successfully",
        data=new_order,
    )


@router.get("", response_model=APIResponse)
def get_orders(
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
):
    return APIResponse(
        message="Orders retrieved successfully",
        data=list(orders.values()),
    )


@router.get("/{order_id}", response_model=APIResponse)
def get_order(
    order_id: int,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
):
    order = orders.get(order_id)

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    return APIResponse(
        message="Order retrieved successfully",
        data=order,
    )


@router.put("/{order_id}", response_model=APIResponse)
def update_order(
    order_id: int,
    order: OrderCreate,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES")
    ),
):
    if order_id not in orders:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    order_items = []
    total_amount = 0.0

    for index, item in enumerate(order.items, start=1):
        subtotal = round(item.quantity * item.unit_price, 2)
        total_amount += subtotal

        order_items.append({
            "id": index,
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": subtotal,
        })

    updated_order = {
        "id": order_id,
        "customer_id": order.customer_id,
        "order_number": orders[order_id]["order_number"],
        "status": orders[order_id]["status"],
        "items": order_items,
        "total_amount": round(total_amount, 2),
        "shipping_address": order.shipping_address,
        "billing_address": order.billing_address,
        "notes": order.notes,
    }

    orders[order_id] = updated_order

    return APIResponse(
        message="Order updated successfully",
        data=updated_order,
    )


@router.delete("/{order_id}", response_model=APIResponse)
def delete_order(
    order_id: int,
    current_user: dict = Depends(require_role("ADMIN")),
):
    if order_id not in orders:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    deleted_order = orders.pop(order_id)

    return APIResponse(
        message="Order deleted successfully",
        data=deleted_order,
    )
