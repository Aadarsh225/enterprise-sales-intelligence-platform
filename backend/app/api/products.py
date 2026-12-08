
from fastapi import APIRouter, Depends, HTTPException

from app.schemas.product import ProductCreate
from app.schemas.common import APIResponse
from app.core.permissions import require_role

router = APIRouter(prefix="/products", tags=["Products"])

# Temporary in-memory storage
products: dict[int, dict] = {}
next_product_id = 1


@router.post("", response_model=APIResponse, status_code=201)
def create_product(
    product: ProductCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER")),
):
    global next_product_id

    if any(
        item["product_code"] == product.product_code
        for item in products.values()
    ):
        raise HTTPException(status_code=409, detail="Product code already exists")

    new_product = {
        "id": next_product_id,
        **product.model_dump(),
    }

    products[next_product_id] = new_product
    next_product_id += 1

    return APIResponse(message="Product created successfully", data=new_product)


@router.get("", response_model=APIResponse)
def get_products(
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
):
    return APIResponse(
        message="Products retrieved successfully",
        data=list(products.values()),
    )


@router.get("/{product_id}", response_model=APIResponse)
def get_product(
    product_id: int,
    current_user: dict = Depends(
        require_role("ADMIN", "MANAGER", "SALES", "ANALYST")
    ),
):
    product = products.get(product_id)

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return APIResponse(message="Product retrieved successfully", data=product)


@router.put("/{product_id}", response_model=APIResponse)
def update_product(
    product_id: int,
    product: ProductCreate,
    current_user: dict = Depends(require_role("ADMIN", "MANAGER")),
):
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")

    updated_data = product.model_dump()

    for existing_id, existing in products.items():
        if (
            existing_id != product_id
            and existing["product_code"] == updated_data["product_code"]
        ):
            raise HTTPException(status_code=409, detail="Product code already exists")

    updated_product = {"id": product_id, **updated_data}
    products[product_id] = updated_product

    return APIResponse(message="Product updated successfully", data=updated_product)


@router.delete("/{product_id}", response_model=APIResponse)
def delete_product(
    product_id: int,
    current_user: dict = Depends(require_role("ADMIN")),
):
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")

    deleted_product = products.pop(product_id)

    return APIResponse(message="Product deleted successfully", data=deleted_product)
