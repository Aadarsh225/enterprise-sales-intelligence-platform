
from fastapi import APIRouter, HTTPException, status

from app.schemas.customer import CustomerCreate
from app.schemas.common import APIResponse

router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
)

# Temporary in-memory storage
customers: dict[int, dict] = {}
next_customer_id = 1


@router.post("", response_model=APIResponse, status_code=201)
def create_customer(customer: CustomerCreate):
    global next_customer_id

    if any(
        item["customer_code"] == customer.customer_code
        for item in customers.values()
    ):
        raise HTTPException(
            status_code=409,
            detail="Customer code already exists",
        )

    new_customer = {
        "id": next_customer_id,
        **customer.model_dump(),
        "is_active": True,
    }

    customers[next_customer_id] = new_customer
    next_customer_id += 1

    return APIResponse(
        message="Customer created successfully",
        data=new_customer,
    )


@router.get("", response_model=APIResponse)
def get_customers():
    return APIResponse(
        message="Customers retrieved successfully",
        data=list(customers.values()),
    )


@router.get("/{customer_id}", response_model=APIResponse)
def get_customer(customer_id: int):
    customer = customers.get(customer_id)

    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    return APIResponse(
        message="Customer retrieved successfully",
        data=customer,
    )


@router.put("/{customer_id}", response_model=APIResponse)
def update_customer(customer_id: int, customer: CustomerCreate):
    if customer_id not in customers:
        raise HTTPException(status_code=404, detail="Customer not found")

    updated_data = customer.model_dump()

    for existing_id, existing in customers.items():
        if (
            existing_id != customer_id
            and existing["customer_code"] == updated_data["customer_code"]
        ):
            raise HTTPException(
                status_code=409,
                detail="Customer code already exists",
            )

    updated_customer = {
        "id": customer_id,
        **updated_data,
        "is_active": customers[customer_id]["is_active"],
    }

    customers[customer_id] = updated_customer

    return APIResponse(
        message="Customer updated successfully",
        data=updated_customer,
    )


@router.delete("/{customer_id}", response_model=APIResponse)
def delete_customer(customer_id: int):
    if customer_id not in customers:
        raise HTTPException(status_code=404, detail="Customer not found")

    deleted_customer = customers.pop(customer_id)

    return APIResponse(
        message="Customer deleted successfully",
        data=deleted_customer,
    )
