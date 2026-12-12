from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints
from pymongo.errors import PyMongoError

from auth import _current_user
from database import carts_collection


router = APIRouter()

CartText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ImageId = Annotated[str, StringConstraints(max_length=1000)]


class CartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: CartText
    restaurantId: CartText
    restaurantName: CartText
    name: CartText
    price: float = Field(ge=0, allow_inf_nan=False)
    imageId: ImageId = ""
    quantity: StrictInt = Field(gt=0)


class CartUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CartItem] = Field(max_length=500)


class CartResponse(BaseModel):
    items: list[CartItem]


async def _authenticated_user(user=Depends(_current_user)):
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        )
    return user


async def _ensure_cart_index():
    try:
        await carts_collection.create_index("user_id", unique=True)
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; cart storage is temporarily unavailable.",
        ) from err


def _items_from_document(cart):
    if not cart:
        return []
    return cart.get("items", [])


@router.get("", response_model=CartResponse)
async def get_cart(user=Depends(_authenticated_user)):
    await _ensure_cart_index()
    try:
        cart = await carts_collection.find_one({"user_id": user["_id"]})
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": _items_from_document(cart)}


@router.put("", response_model=CartResponse)
async def replace_cart(request: CartUpdate, user=Depends(_authenticated_user)):
    await _ensure_cart_index()
    items = [item.model_dump() for item in request.items]
    try:
        await carts_collection.update_one(
            {"user_id": user["_id"]},
            {
                "$set": {"items": items},
                "$setOnInsert": {"user_id": user["_id"]},
            },
            upsert=True,
        )
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": items}


@router.delete("", response_model=CartResponse)
async def clear_cart(user=Depends(_authenticated_user)):
    await _ensure_cart_index()
    try:
        await carts_collection.update_one(
            {"user_id": user["_id"]},
            {"$set": {"items": []}},
        )
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": []}


@router.delete(
    "/items/{restaurant_id}/{item_id}",
    response_model=CartResponse,
)
async def remove_cart_item(
    restaurant_id: str,
    item_id: str,
    user=Depends(_authenticated_user),
):
    await _ensure_cart_index()
    try:
        await carts_collection.update_one(
            {"user_id": user["_id"]},
            {
                "$pull": {
                    "items": {
                        "restaurantId": restaurant_id,
                        "id": item_id,
                    }
                }
            },
        )
        cart = await carts_collection.find_one({"user_id": user["_id"]})
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": _items_from_document(cart)}
